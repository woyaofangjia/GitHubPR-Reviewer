"""GitHub Webhook 入口：签名校验 → 事件判定 → 幂等占用 → 异步触发审查。"""
import logging

from fastapi import APIRouter, BackgroundTasks, Request

from app.config import settings
from app.core import idempotency
from app.core import webhook as webhook_core
from app.core.webhook_security import MAX_BODY_BYTES, verify_signature
from app.schemas import ErrorKind, WebhookAck, WebhookStatus

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/webhook", tags=["webhook"])


@router.post("/github", response_model=WebhookAck, status_code=202)
async def github_webhook(
    request: Request, background_tasks: BackgroundTasks
) -> WebhookAck:
    """受理 GitHub pull_request 投递：校验签名后异步触发审查。"""
    raw_body = await request.body()
    delivery_id = request.headers.get("X-GitHub-Delivery", "")
    if len(raw_body) > MAX_BODY_BYTES:
        raise webhook_core.WebhookError(ErrorKind.payload_too_large, "请求体超限")
    if not settings.github_webhook_secret:
        raise webhook_core.WebhookError(
            ErrorKind.webhook_not_configured, "Webhook 未启用"
        )
    signature = request.headers.get("X-Hub-Signature-256")
    if not verify_signature(raw_body, signature, settings.github_webhook_secret):
        raise webhook_core.WebhookError(ErrorKind.invalid_signature, "签名校验失败")

    event_type = request.headers.get("X-GitHub-Event")
    decision = webhook_core.evaluate_event(event_type, raw_body)
    logger.info(
        "Webhook 受理 delivery=%s event=%s conclusion=%s reason=%s",
        delivery_id,
        event_type,
        decision.status.value,
        decision.reason,
    )
    if decision.status == WebhookStatus.ignored:
        return WebhookAck(
            status=WebhookStatus.ignored,
            delivery_id=delivery_id,
            reason=decision.reason,
        )
    if delivery_id and not idempotency.claim_delivery(delivery_id):
        return WebhookAck(
            status=WebhookStatus.ignored,
            delivery_id=delivery_id,
            reason="duplicate_delivery",
        )
    background_tasks.add_task(
        webhook_core.process_pull_request, decision.pr_url, delivery_id
    )
    return WebhookAck(
        status=WebhookStatus.accepted, delivery_id=delivery_id, reason=None
    )