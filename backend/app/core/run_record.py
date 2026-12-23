"""结构化成本/可靠性运行记录（14 项字段，单行 key=value 输出，best-effort）。"""
import logging
from dataclasses import dataclass

logger = logging.getLogger(__name__)

_FIELDS = (
    "source",
    "delivery_id",
    "pr_ref",
    "llm_calls",
    "retries",
    "segments",
    "tokens_estimated",
    "truncated",
    "degraded",
    "duration_ms",
    "status",
    "result_state",
    "error_kind",
    "cost_control_enabled",
)


@dataclass
class ReviewRunRecord:
    source: str
    delivery_id: str
    pr_ref: str
    llm_calls: int
    retries: int
    segments: int
    tokens_estimated: int
    truncated: bool
    degraded: bool
    duration_ms: int
    status: str
    result_state: str
    error_kind: str
    cost_control_enabled: bool


def emit(record: ReviewRunRecord) -> None:
    """以固定字段顺序输出单行；自身异常被忽略，不影响审查主流程。"""
    try:
        parts = [f"{name}={getattr(record, name)}" for name in _FIELDS]
        logger.info("review_run %s", " ".join(parts))
    except Exception:  # best-effort
        pass