"""Analyzer 核心：审查提示构造、LLM 调用（含重试包裹）、结构化输出解析。

Day 3：提示构造 → LLM 调用 → 结构化解析；build_messages/parse_findings 为纯函数。
Day 8：新增 retryable 标注、有界重试包裹 call_llm_with_retry、prompt token 估算与
上下文裁剪阶梯。依赖方向：services 仅依赖 schemas/config，不反向依赖 core。
"""
import json
import logging
from dataclasses import dataclass

import httpx
from pydantic import ValidationError

from app.config import settings
from app.schemas import (
    AnalysisErrorKind,
    Finding,
    RelatedCodeContext,
    StructuredDiff,
)
from app.services.budget import ReviewBudget, estimate_tokens
from app.services.retry import RetrySpec

logger = logging.getLogger(__name__)

_SYSTEM_PROMPT = (
    "你是一名资深代码审查员。请审查给定的 Pull Request 改动，识别以下四类问题：\n"
    "- functional：功能缺陷，如逻辑错误、边界/空值/异常处理不当；\n"
    "- security：安全漏洞，如注入、越权、敏感信息泄露、不安全反序列化；\n"
    "- regression：回归风险，如破坏既有行为、兼容性或对外契约；\n"
    "- test-coverage：关键改动缺少对应测试。\n"
    "输出要求：\n"
    "1. 只输出 JSON，格式为 {\"findings\": [Finding, ...]}，不要输出任何其他文本。\n"
    "2. 每个 Finding 含且仅含九个字段：severity(high|medium|low)、"
    "category(functional|security|regression|test-coverage)、file、line、"
    "title、trigger、impact、suggestion、evidence。\n"
    "3. file 必须是本次改动文件之一；line 必须取 diff 中标注的新侧行号，"
    "优先指向 `+` 新增行，不要按 hunk 内相对位置估算。\n"
    "4. evidence 必须非空并引用改动或上下文片段；无证据不要下结论，宁可少报。\n"
    "5. 只审查本次改动的文件，不要审查未改动文件；不得虚构上下文。"
)

_LINE_PREFIX = {"added": "+", "removed": "-", "context": " "}

_RETRYABLE_KINDS = {
    AnalysisErrorKind.timeout,
    AnalysisErrorKind.network,
    AnalysisErrorKind.upstream_error,
}


class AnalysisError(Exception):
    """分析失败，携带分类与可读原因（不含密钥）；retryable 标注是否可重试。"""

    def __init__(
        self,
        kind: AnalysisErrorKind,
        message: str,
        retryable: bool | None = None,
    ) -> None:
        super().__init__(message)
        self.kind = kind
        self.message = message
        self.retryable = (
            kind in _RETRYABLE_KINDS if retryable is None else retryable
        )


@dataclass
class ContextTrimResult:
    context: list[RelatedCodeContext]
    fits: bool
    applied: bool


def _normalize_path(path: str | None) -> str:
    if not path:
        return ""
    value = path.strip()
    if value.startswith("a/") or value.startswith("b/"):
        value = value[2:]
    return value


def _render_diff(structured: StructuredDiff) -> str:
    lines: list[str] = []
    for diff_file in structured.files:
        path = diff_file.new_path or diff_file.old_path or "unknown"
        lines.append(
            f"### 文件: {path} (change_type={diff_file.change_type.value}, "
            f"binary={diff_file.is_binary})"
        )
        if diff_file.is_binary:
            lines.append("（二进制文件，无文本改动）")
            continue
        for hunk in diff_file.hunks:
            lines.append(
                f"@@ -{hunk.old_start},{hunk.old_count} "
                f"+{hunk.new_start},{hunk.new_count} @@"
            )
            for change in hunk.lines:
                prefix = _LINE_PREFIX[change.change_type.value]
                # 显式标注新侧行号，避免模型按 hunk 内相对位置估算行号
                line_no = change.new_line_no
                label = str(line_no) if line_no is not None else "-"
                lines.append(f"{prefix}{label:>5} | {change.content}")
    return "\n".join(lines)


def _render_context(context: list[RelatedCodeContext]) -> str:
    parts: list[str] = []
    for item in context:
        if not item.available or item.content is None:
            parts.append(
                f"### 上下文文件: {item.file_path}"
                "（上下文不可用，仅依据 diff 分析，不要虚构上下文）"
            )
            continue
        if item.granularity.value == "function":
            note = "（函数级上下文：改动函数 + 直接调用点"
            note += "，已裁剪）" if item.degraded else "）"
        else:
            note = "（上下文已降级为整文件，仅作背景，不要虚构未提供的上下文）"
        parts.append(f"### 上下文文件: {item.file_path}{note}\n{item.content}")
    return "\n".join(parts)


def build_messages(
    structured: StructuredDiff, context: list[RelatedCodeContext]
) -> list[dict[str, str]]:
    """构造 OpenAI 兼容的 system + user 消息（纯函数、确定性、不含密钥）。"""
    context_text = _render_context(context) or "（无可用上下文）"
    user_content = (
        "以下是一次代码改动的 unified diff 与相关文件上下文，请据此审查。\n\n"
        "## 改动内容\n"
        f"{_render_diff(structured)}\n\n"
        "## 相关上下文\n"
        f"{context_text}"
    )
    return [
        {"role": "system", "content": _SYSTEM_PROMPT},
        {"role": "user", "content": user_content},
    ]


def estimate_prompt_tokens(
    structured: StructuredDiff, context: list[RelatedCodeContext]
) -> int:
    messages = build_messages(structured, context)
    return sum(estimate_tokens(message["content"]) for message in messages)


def trim_context(
    structured: StructuredDiff,
    context: list[RelatedCodeContext],
    max_tokens: int,
) -> ContextTrimResult:
    """按「整文件级置不可用 → 函数级去调用点 → 全部不可用」三级裁剪上下文。"""
    if estimate_prompt_tokens(structured, context) <= max_tokens:
        return ContextTrimResult(context=context, fits=True, applied=False)

    level1 = [
        item.model_copy(
            update={"content": None, "available": False, "degraded": True}
        )
        if item.granularity.value == "file"
        else item
        for item in context
    ]
    if estimate_prompt_tokens(structured, level1) <= max_tokens:
        return ContextTrimResult(context=level1, fits=True, applied=True)

    level2 = [
        item.model_copy(update={"call_sites": [], "degraded": True})
        if item.granularity.value == "function"
        else item
        for item in level1
    ]
    if estimate_prompt_tokens(structured, level2) <= max_tokens:
        return ContextTrimResult(context=level2, fits=True, applied=True)

    level3 = [
        item.model_copy(
            update={"content": None, "available": False, "degraded": True}
        )
        for item in level2
    ]
    fits = estimate_prompt_tokens(structured, level3) <= max_tokens
    return ContextTrimResult(context=level3, fits=fits, applied=True)


def _raise_upstream(response: httpx.Response) -> None:
    lowered = (response.text or "").lower()
    status = response.status_code
    if "context_length_exceeded" in lowered or "maximum context length" in lowered:
        raise AnalysisError(
            AnalysisErrorKind.input_too_large,
            "审查提示超出模型上下文限制",
            retryable=False,
        )
    retryable = status == 429 or status >= 500
    raise AnalysisError(
        AnalysisErrorKind.upstream_error,
        f"LLM 上游错误({status})",
        retryable=retryable,
    )


def call_llm(
    messages: list[dict[str, str]], client: httpx.Client | None = None
) -> str:
    """校验三变量后经 HTTPS 发起单次 OpenAI 兼容调用，返回模型文本。"""
    base_url = settings.llm_base_url
    api_key = settings.llm_api_key
    model = settings.llm_model
    if not base_url or not api_key or not model:
        raise AnalysisError(
            AnalysisErrorKind.not_configured,
            "LLM 未配置：缺少 LLM_BASE_URL/LLM_API_KEY/LLM_MODEL",
        )
    if not base_url.startswith("https://"):
        raise AnalysisError(
            AnalysisErrorKind.not_configured, "LLM_BASE_URL 必须使用 https"
        )
    owns_client = client is None
    client = client or httpx.Client(timeout=settings.llm_timeout)
    headers = {"Authorization": f"Bearer {api_key}"}
    payload = {"model": model, "messages": messages}
    try:
        try:
            response = client.post(
                f"{base_url.rstrip('/')}/chat/completions",
                json=payload,
                headers=headers,
            )
        except httpx.TimeoutException as exc:
            raise AnalysisError(
                AnalysisErrorKind.timeout, "分析超时：LLM 调用超时未返回"
            ) from exc
        except httpx.HTTPError as exc:
            raise AnalysisError(
                AnalysisErrorKind.network, "LLM 网络不可达"
            ) from exc
        if response.status_code >= 400:
            _raise_upstream(response)
        try:
            content = response.json()["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise AnalysisError(
                AnalysisErrorKind.invalid_output, "模型响应结构缺失"
            ) from exc
        return content
    finally:
        if owns_client:
            client.close()


def call_llm_with_retry(
    messages: list[dict[str, str]],
    *,
    retry: RetrySpec,
    budget: ReviewBudget,
    client: httpx.Client | None = None,
) -> str:
    """在单次 call_llm 外层做有界重试；每次尝试前过预算闸门。"""
    prompt_tokens = sum(
        estimate_tokens(message["content"]) for message in messages
    )
    attempt = 1
    while True:
        if not budget.can_start_call(prompt_tokens):
            raise AnalysisError(
                AnalysisErrorKind.budget_exceeded,
                "预算耗尽：超出调用次数或 token 上限",
            )
        started = retry.clock()
        budget.record_attempt()
        try:
            raw = call_llm(messages, client=client)
        except AnalysisError as exc:
            budget.record_llm_elapsed(max(0.0, retry.clock() - started))
            budget.record_tokens(prompt_tokens)
            budget.last_kind = exc.kind
            if exc.retryable and retry.allow_retry(attempt - 1):
                budget.record_retry()
                retry.sleep(retry.delay(attempt))
                attempt += 1
                continue
            if exc.retryable:
                raise AnalysisError(
                    AnalysisErrorKind.retry_exhausted,
                    f"重试耗尽：底层类别 {exc.kind.value}",
                ) from exc
            raise
        budget.record_llm_elapsed(max(0.0, retry.clock() - started))
        output_tokens = min(estimate_tokens(raw), settings.max_output_tokens)
        budget.record_tokens(prompt_tokens + output_tokens)
        return raw


def _strip_fence(text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        if "\n" in text:
            text = text.split("\n", 1)[1]
        else:
            text = text[3:]
        text = text.rstrip()
        if text.endswith("```"):
            text = text[:-3]
    return text.strip()


def _valid_line_ranges(structured: StructuredDiff) -> dict[str, list[tuple[int, int]]]:
    ranges: dict[str, list[tuple[int, int]]] = {}
    for diff_file in structured.files:
        path = _normalize_path(diff_file.new_path or diff_file.old_path)
        if not path or diff_file.is_binary:
            continue
        for hunk in diff_file.hunks:
            if hunk.new_count == 0:
                start, count = hunk.old_start, hunk.old_count
            else:
                start, count = hunk.new_start, hunk.new_count
            if count > 0:
                ranges.setdefault(path, []).append((start, start + count - 1))
    return ranges


def _validate_finding(
    item: object, ranges: dict[str, list[tuple[int, int]]]
) -> Finding | None:
    if not isinstance(item, dict):
        return None
    data = dict(item)
    if "file" in data:
        data["file"] = _normalize_path(str(data["file"]))
    try:
        finding = Finding(**data)
    except ValidationError:
        return None
    if not finding.evidence.strip():
        return None
    file_ranges = ranges.get(finding.file)
    if not file_ranges:
        return None
    if not any(start <= finding.line <= end for start, end in file_ranges):
        return None
    return finding


def parse_findings(raw_text: str, structured: StructuredDiff) -> list[Finding]:
    """解析并校验模型输出；不合规条目丢弃，整体不可解析抛 invalid_output。"""
    text = _strip_fence(raw_text)
    try:
        data = json.loads(text)
    except (ValueError, TypeError) as exc:
        raise AnalysisError(
            AnalysisErrorKind.invalid_output, "模型输出不可解析为结构化结果"
        ) from exc
    items = data.get("findings") if isinstance(data, dict) else data
    if not isinstance(items, list):
        raise AnalysisError(
            AnalysisErrorKind.invalid_output, "模型输出不含 findings 列表"
        )
    ranges = _valid_line_ranges(structured)
    findings: list[Finding] = []
    for item in items:
        finding = _validate_finding(item, ranges)
        if finding is not None:
            findings.append(finding)
    return findings


def analyze(
    structured: StructuredDiff,
    context: list[RelatedCodeContext],
    *,
    budget: ReviewBudget | None = None,
    retry: RetrySpec | None = None,
) -> list[Finding]:
    """分析门面：构造提示 → 调用（可带重试）→ 解析。

    budget/retry 为空时保持 Day 3 行为（单次、无预算计量）。
    """
    messages = build_messages(structured, context)
    if budget is None or retry is None:
        raw_text = call_llm(messages)
    else:
        raw_text = call_llm_with_retry(
            messages, retry=retry, budget=budget
        )
    return parse_findings(raw_text, structured)