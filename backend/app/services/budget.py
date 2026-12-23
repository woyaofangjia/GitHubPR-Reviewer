"""预算与 token 估算：单次审查的调用次数/token/耗时闸门与计量（纯逻辑）。"""
import time
from dataclasses import dataclass, field
from typing import Callable

from app.schemas import AnalysisErrorKind

# token 估算口径：字符数 / 2（偏保守，作为统一估算系数）
CHARS_PER_TOKEN = 2


def estimate_tokens(text: str) -> int:
    return len(text) // CHARS_PER_TOKEN


@dataclass
class ReviewBudget:
    """单次审查的预算与计量；四道闸门在每次 LLM 尝试前按固定顺序判定。"""

    max_llm_calls: int
    max_total_tokens: int
    llm_total_timeout: float
    review_total_timeout: float
    clock: Callable[[], float] = field(default=time.monotonic)
    started_at: float | None = None
    llm_calls: int = 0
    retries: int = 0
    tokens: int = 0
    llm_elapsed: float = 0.0
    last_kind: AnalysisErrorKind | None = None

    def __post_init__(self) -> None:
        if self.started_at is None:
            self.started_at = self.clock()

    def _started(self) -> float:
        assert self.started_at is not None
        return self.started_at

    def can_start_call(self, prompt_tokens: int) -> bool:
        if self.llm_calls >= self.max_llm_calls:
            return False
        if self.tokens + prompt_tokens > self.max_total_tokens:
            return False
        if self.llm_elapsed >= self.llm_total_timeout:
            return False
        if self.clock() - self._started() >= self.review_total_timeout:
            return False
        return True

    def record_attempt(self) -> None:
        self.llm_calls += 1

    def record_retry(self) -> None:
        self.retries += 1

    def record_tokens(self, count: int) -> None:
        self.tokens += count

    def record_llm_elapsed(self, seconds: float) -> None:
        self.llm_elapsed += seconds

    def stop_reason(self) -> AnalysisErrorKind | None:
        hit = (
            self.llm_calls >= self.max_llm_calls
            or self.tokens >= self.max_total_tokens
            or self.llm_elapsed >= self.llm_total_timeout
            or self.clock() - self._started() >= self.review_total_timeout
        )
        return AnalysisErrorKind.budget_exceeded if hit else None