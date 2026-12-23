"""审查编排：来源判定 → 拉取/解析 → 规模规划/降级 → 逐段分析/聚合 → 运行记录。

Day 8：接入预算、重试、分段/裁剪/截断（L0-L5）、聚合去重、warnings 回填与运行记录。
依赖方向：core 可依赖 services 与 schemas；services 不得反向依赖 core。
"""
import logging
import time

from app.config import settings
from app.core.context_enricher import enrich_context
from app.core.diff_parser import parse_unified_diff
from app.core.input_plan import plan_review_input, trim_segment_hunks
from app.core.run_record import ReviewRunRecord, emit
from app.schemas import (
    AnalysisErrorKind,
    ChangeType,
    ErrorKind,
    Finding,
    PrMetadata,
    PRReference,
    RelatedCodeContext,
    ResultState,
    ResultStatus,
    ReviewRequest,
    StructuredChangeResult,
    StructuredDiff,
)
from app.services import analyzer, github
from app.services.budget import ReviewBudget
from app.services.retry import CallCounter, RetrySpec

logger = logging.getLogger(__name__)

_CONTEXT_CALL_LIMIT = 60


def _norm(path: str | None) -> str:
    if not path:
        return ""
    value = path.strip()
    if value.startswith("a/") or value.startswith("b/"):
        return value[2:]
    return value


def _make_budget() -> ReviewBudget:
    return ReviewBudget(
        max_llm_calls=settings.max_llm_calls_per_review,
        max_total_tokens=settings.max_total_tokens_per_review,
        llm_total_timeout=settings.llm_total_timeout,
        review_total_timeout=settings.review_total_timeout,
    )


def _make_retry(max_retries: int) -> RetrySpec:
    return RetrySpec(
        max_retries=max_retries,
        base_delay=settings.retry_base_delay_seconds,
        max_delay=settings.retry_max_delay_seconds,
    )


def run_review(
    request: ReviewRequest,
    *,
    source: str = "reviews",
    delivery_id: str = "",
) -> StructuredChangeResult:
    """手动/后台路径编排；结束时输出一条结构化运行记录。"""
    started = time.monotonic()
    budget = _make_budget()
    llm_retry = _make_retry(settings.llm_max_retries)
    github_retry = _make_retry(settings.github_max_retries)
    counter = CallCounter(limit=_CONTEXT_CALL_LIMIT)
    plan_info = {
        "segments": 1,
        "truncated": False,
        "degraded": False,
        "error_kind": "",
    }
    pr_ref = ""
    status = "failed"
    result_state = "failed"
    error_kind = ""

    try:
        if request.diff is not None:
            structured = parse_unified_diff(request.diff)
            result = _assemble(structured, [], budget, llm_retry, plan_info)
        else:
            ref = github.parse_pr_reference(request.pr_url)
            pr_ref = f"{ref.owner}/{ref.repo}#{ref.pull_number}"
            metadata = github.fetch_pr_metadata(
                ref, retry=github_retry, counter=counter
            )
            diff_text = github.fetch_pr_diff(
                ref, retry=github_retry, counter=counter
            )
            structured = parse_unified_diff(diff_text)
            context = _fetch_context(
                ref, metadata, structured, github_retry, counter
            )
            context = enrich_context(structured, context)
            result = _assemble(structured, context, budget, llm_retry, plan_info)
        status = result.status.value
        result_state = result.result_state.value
        error_kind = plan_info["error_kind"]
        return result
    except (github.GitHubFetchError, Exception) as exc:  # noqa: BLE001
        # 仅记录后原样上抛给 main 映射；分析失败已由 _assemble 收口不会到这里
        kind = getattr(exc, "kind", None)
        error_kind = getattr(kind, "value", "") if kind is not None else ""
        status = "failed"
        result_state = "failed"
        raise
    finally:
        duration_ms = int((time.monotonic() - started) * 1000)
        emit(
            ReviewRunRecord(
                source=source,
                delivery_id=delivery_id,
                pr_ref=pr_ref,
                llm_calls=budget.llm_calls,
                retries=budget.retries,
                segments=plan_info["segments"],
                tokens_estimated=budget.tokens,
                truncated=plan_info["truncated"],
                degraded=plan_info["degraded"],
                duration_ms=duration_ms,
                status=status,
                result_state=result_state,
                error_kind=error_kind,
                cost_control_enabled=settings.cost_control_enabled,
            )
        )


def _fetch_context(
    ref: PRReference,
    metadata: PrMetadata,
    structured: StructuredDiff,
    github_retry: RetrySpec,
    counter: CallCounter,
) -> list[RelatedCodeContext]:
    """逐改动文件取基线原文；单文件失败标不可用，遇限流停止后续。"""
    contexts: list[RelatedCodeContext] = []
    hit_rate_limit = False
    for diff_file in structured.files[: settings.max_context_files]:
        path = diff_file.new_path or diff_file.old_path
        if not path:
            continue
        git_ref = (
            metadata.base_sha
            if diff_file.change_type == ChangeType.deleted
            else metadata.head_sha
        )
        if hit_rate_limit:
            contexts.append(_unavailable(path, git_ref))
            continue
        try:
            content = github.fetch_file_content(
                ref, path, git_ref, retry=github_retry, counter=counter
            )
        except github.GitHubFetchError as exc:
            if exc.kind == ErrorKind.rate_limited:
                hit_rate_limit = True
                contexts.append(_unavailable(path, git_ref))
                continue
            content = None
        if content is None:
            contexts.append(_unavailable(path, git_ref))
        else:
            contexts.append(
                RelatedCodeContext(
                    file_path=path, content=content, available=True, source_ref=git_ref
                )
            )
    return contexts


def _unavailable(path: str, git_ref: str) -> RelatedCodeContext:
    return RelatedCodeContext(
        file_path=path, content=None, available=False, source_ref=git_ref
    )


def _assemble(
    structured: StructuredDiff,
    context: list[RelatedCodeContext],
    budget: ReviewBudget,
    retry: RetrySpec,
    plan_info: dict,
) -> StructuredChangeResult:
    """空改动短路 → 规模规划/降级 → 逐段分析/聚合 → status 映射与 warnings 回填。"""
    if structured.file_count == 0:
        plan_info["segments"] = 0
        return StructuredChangeResult(
            findings=[],
            status=ResultStatus.empty,
            structured_diff=structured,
            context=context,
            result_state=ResultState.no_changes,
            error=None,
        )

    added_warnings: list[str] = []
    work_context = context
    if any(item.degraded for item in context):
        plan_info["degraded"] = True
    plan = plan_review_input(
        structured,
        max_diff_lines=settings.max_diff_lines,
        max_diff_bytes=settings.max_diff_bytes,
        max_segment_lines=settings.max_segment_lines,
        max_diff_segments=settings.max_diff_segments,
    )
    prompt_tokens = analyzer.estimate_prompt_tokens(structured, context)
    over = plan.over_scale or prompt_tokens > settings.max_prompt_tokens

    if not settings.cost_control_enabled:
        plan_info["segments"] = 1
        retry_zero = _make_retry(0)
        if over:
            plan_info["error_kind"] = AnalysisErrorKind.input_too_large.value
            return _failed(
                structured, context, added_warnings,
                "审查输入超出成本控制上限（成本控制已关闭）",
            )
        try:
            findings = analyzer.analyze(
                structured, context, budget=budget, retry=retry_zero
            )
        except analyzer.AnalysisError as exc:
            logger.warning(
                "分析失败 文件数=%s kind=%s",
                structured.file_count,
                exc.kind.value,
            )
            plan_info["error_kind"] = exc.kind.value
            return _failed(structured, context, added_warnings, exc.message)
        return _success(structured, context, findings, added_warnings)

    if over:
        trimmed = analyzer.trim_context(
            structured, context, settings.max_prompt_tokens
        )
        if trimmed.applied:
            work_context = trimmed.context
            plan_info["degraded"] = True
            added_warnings.append(
                "成本上限：上下文因 token 预算被裁剪（已保留 diff 与改动函数）"
            )

    segments = list(plan.segments)
    if plan.truncated and plan.uncovered_files:
        plan_info["truncated"] = True
        added_warnings.append(
            "成本上限：因段数上限未分析文件 "
            f"{', '.join(plan.uncovered_files)}"
            f"（segments={settings.max_diff_segments}）"
        )
    plan_info["segments"] = len(segments) if segments else 1
    if len(segments) > 1:
        plan_info["degraded"] = True

    all_findings: list[Finding] = []
    seen: set[tuple] = set()
    successes = 0
    failures = 0
    first_error: str | None = None
    first_kind: AnalysisErrorKind | None = None

    for index, segment in enumerate(segments):
        seg_paths = {_norm(f.new_path or f.old_path) for f in segment.files}
        seg_context = [
            item for item in work_context if _norm(item.file_path) in seg_paths
        ]
        seg_struct = segment.segment_structured
        seg_est = analyzer.estimate_prompt_tokens(seg_struct, seg_context)
        if seg_est > settings.max_prompt_tokens:
            trim = trim_segment_hunks(
                segment,
                settings.max_prompt_tokens,
                lambda sd, ctx=seg_context: analyzer.estimate_prompt_tokens(sd, ctx),
            )
            if not trim.fits:
                failures += 1
                first_error = first_error or "审查输入超出单次 token 预算"
                first_kind = first_kind or AnalysisErrorKind.input_too_large
                added_warnings.append(
                    f"分析失败：段 {index + 1}"
                    f"（{', '.join(sorted(seg_paths))}）失败（input_too_large）"
                )
                continue
            seg_struct = trim.segment.segment_structured
            if trim.dropped_hunks:
                dropped_file = (
                    trim.segment.files[0].new_path
                    or trim.segment.files[0].old_path
                )
                plan_info["truncated"] = True
                added_warnings.append(
                    f"成本上限：文件 {dropped_file} 的 "
                    f"{trim.dropped_hunks} 个改动块被截断（token 预算）"
                )
        try:
            findings = analyzer.analyze(
                seg_struct, seg_context, budget=budget, retry=retry
            )
        except analyzer.AnalysisError as exc:
            failures += 1
            first_error = first_error or exc.message
            first_kind = first_kind or exc.kind
            added_warnings.append(
                f"分析失败：段 {index + 1}"
                f"（{', '.join(sorted(seg_paths))}）失败（{exc.kind.value}）"
            )
            if exc.kind == AnalysisErrorKind.budget_exceeded:
                if index + 1 < len(segments):
                    added_warnings.append(
                        f"成本上限：因预算终止未分析段 {index + 2}..{len(segments)}"
                    )
                break
            continue
        successes += 1
        for finding in findings:
            key = (
                finding.file,
                finding.line,
                finding.category.value,
                finding.title,
            )
            if key not in seen:
                seen.add(key)
                all_findings.append(finding)

    total = len(segments)
    if successes > 0 and failures > 0:
        plan_info["degraded"] = True
    merged = structured.model_copy(
        update={"warnings": list(structured.warnings) + added_warnings}
    )
    if all_findings:
        return StructuredChangeResult(
            findings=all_findings,
            status=ResultStatus.has_findings,
            structured_diff=merged,
            context=work_context,
            result_state=ResultState.fetched,
            error=None,
        )
    if total > 0 and successes == 0 and failures == total:
        plan_info["error_kind"] = first_kind.value if first_kind else ""
        return StructuredChangeResult(
            findings=[],
            status=ResultStatus.failed,
            structured_diff=merged,
            context=work_context,
            result_state=ResultState.fetched,
            error=first_error or "审查失败",
        )
    return StructuredChangeResult(
        findings=[],
        status=ResultStatus.empty,
        structured_diff=merged,
        context=work_context,
        result_state=ResultState.fetched,
        error=None,
    )


def _success(
    structured: StructuredDiff,
    context: list[RelatedCodeContext],
    findings: list[Finding],
    added_warnings: list[str],
) -> StructuredChangeResult:
    status = ResultStatus.has_findings if findings else ResultStatus.empty
    merged = structured.model_copy(
        update={"warnings": list(structured.warnings) + added_warnings}
    )
    return StructuredChangeResult(
        findings=findings,
        status=status,
        structured_diff=merged,
        context=context,
        result_state=ResultState.fetched,
        error=None,
    )


def _failed(
    structured: StructuredDiff,
    context: list[RelatedCodeContext],
    added_warnings: list[str],
    message: str,
) -> StructuredChangeResult:
    merged = structured.model_copy(
        update={"warnings": list(structured.warnings) + added_warnings}
    )
    return StructuredChangeResult(
        findings=[],
        status=ResultStatus.failed,
        structured_diff=merged,
        context=context,
        result_state=ResultState.fetched,
        error=message,
    )