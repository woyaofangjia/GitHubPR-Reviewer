"""Webhook 事件判定与后台审查编排。

纯逻辑：evaluate_event 无网络、无副作用；process_pull_request 复用既有
run_review 编排并在成功时回写 PR 评论，异常全部捕获、绝不向外抛。
依赖方向：core 可依赖 services 与 schemas。
"""
import json
import logging

from app.config import settings
from app.core.diff_parser import DiffParseError
from app.core.pipeline import run_review
from app.schemas import (
    ErrorKind,
    ReviewRequest,
    WebhookDecision,
    WebhookStatus,
)
from app.services import github
from app.services.comment_renderer import render_comment

logger = logging.getLogger(__name__)

TRIGGER_ACTIONS = {"opened", "synchronize"}


class WebhookError(Exception):
    """Webhook 拒绝错误，携带可分类的 ErrorKind。"""

    def __init__(self, kind: ErrorKind, message: str) -> None:
        super().__init__(message)
        self.kind = kind
        self.message = message


def _repository_full_name(payload: dict) -> str:
    repository = payload.get("repository")
    if not isinstance(repository, dict):
        raise WebhookError(ErrorKind.payload_invalid, "缺少 repository")
    full_name = repository.get("full_name")
    if not isinstance(full_name, str):
        raise WebhookError(ErrorKind.payload_invalid, "缺少 repository.full_name")
    parts = full_name.split("/")
    if len(parts) != 2 or not parts[0] or not parts[1]:
        raise WebhookError(ErrorKind.payload_invalid, "repository.full_name 非法")
    return full_name


def _resolve_pr_url(payload: dict) -> str:
    pull_request = payload.get("pull_request")
    if not isinstance(pull_request, dict):
        raise WebhookError(ErrorKind.payload_invalid, "缺少 pull_request")
    html_url = pull_request.get("html_url")
    if not isinstance(html_url, str):
        raise WebhookError(
            ErrorKind.payload_invalid, "缺少 pull_request.html_url"
        )
    number = pull_request.get("number")
    if not isinstance(number, int) or number <= 0:
        raise WebhookError(ErrorKind.payload_invalid, "pull_request.number 非法")
    full_name = _repository_full_name(payload)
    try:
        ref = github.parse_pr_reference(html_url)
    except github.GitHubFetchError as exc:
        raise WebhookError(ErrorKind.payload_invalid, exc.message) from exc
    if f"{ref.owner}/{ref.repo}" != full_name or ref.pull_number != number:
        raise WebhookError(
            ErrorKind.payload_invalid, "PR URL 与 repository/number 不一致"
        )
    return html_url


def evaluate_event(event_type: str | None, raw_body: bytes) -> WebhookDecision:
    """判定事件是否受理；非法负载抛 WebhookError(payload_invalid)。"""
    if not event_type:
        return WebhookDecision(
            status=WebhookStatus.ignored, reason="missing_event_type"
        )
    if event_type != "pull_request":
        return WebhookDecision(
            status=WebhookStatus.ignored, reason="unsupported_event"
        )
    try:
        payload = json.loads(raw_body)
    except (ValueError, TypeError) as exc:
        raise WebhookError(ErrorKind.payload_invalid, "负载非 JSON") from exc
    if not isinstance(payload, dict) or "action" not in payload:
        raise WebhookError(ErrorKind.payload_invalid, "负载缺少 action")
    if payload.get("action") not in TRIGGER_ACTIONS:
        return WebhookDecision(
            status=WebhookStatus.ignored, reason="unsupported_action"
        )
    return WebhookDecision(
        status=WebhookStatus.accepted, pr_url=_resolve_pr_url(payload)
    )


def process_pull_request(pr_url: str, delivery_id: str) -> None:
    """后台任务：复用 run_review 审查，成功则回写一条 PR 评论；异常不外抛。"""
    try:
        result = run_review(
            ReviewRequest(pr_url=pr_url), source="webhook", delivery_id=delivery_id
        )
    except (github.GitHubFetchError, DiffParseError) as exc:
        logger.warning(
            "Webhook 审查失败 delivery=%s pr=%s kind=%s",
            delivery_id,
            pr_url,
            exc.kind.value,
        )
        return
    except Exception:  # 未预期异常：记录堆栈摘要，绝不外抛
        logger.exception(
            "Webhook 审查未预期异常 delivery=%s pr=%s", delivery_id, pr_url
        )
        return

    if result.result_state.value == "no_changes":
        logger.info("Webhook 无改动跳过 delivery=%s pr=%s", delivery_id, pr_url)
        return
    if result.status.value == "failed":
        logger.warning(
            "Webhook 分析失败 delivery=%s pr=%s error=%s",
            delivery_id,
            pr_url,
            result.error,
        )
        return

    body = render_comment(result)
    if not settings.github_token:
        logger.warning(
            "Webhook 评论写入跳过（凭据缺失） delivery=%s pr=%s kind=%s",
            delivery_id,
            pr_url,
            ErrorKind.comment_write_failed.value,
        )
        return
    try:
        ref = github.parse_pr_reference(pr_url)
        github.create_review_comment(ref, body)
    except github.GitHubFetchError as exc:
        logger.warning(
            "Webhook 评论写入失败 delivery=%s pr=%s kind=%s cause=%s",
            delivery_id,
            pr_url,
            ErrorKind.comment_write_failed.value,
            exc.kind.value,
        )
        return
    except Exception:  # 未预期写入异常：记录，不外抛
        logger.exception(
            "Webhook 评论写入未预期异常 delivery=%s pr=%s", delivery_id, pr_url
        )
        return
    logger.info(
        "Webhook 审查完成 delivery=%s pr=%s status=%s",
        delivery_id,
        pr_url,
        result.status.value,
    )