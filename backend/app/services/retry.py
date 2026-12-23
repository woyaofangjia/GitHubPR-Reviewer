"""重试执行器：退避计算、重试上限判定与单请求调用计数（纯逻辑，可注入）。"""
import time
from dataclasses import dataclass, field
from typing import Callable


@dataclass
class RetrySpec:
    """退避与重试上限；时钟/休眠/抖动均可注入以便测试。"""

    max_retries: int
    base_delay: float = 1.0
    max_delay: float = 8.0
    jitter: Callable[[int], float] = field(default=lambda _n: 0.0)
    clock: Callable[[], float] = field(default=time.monotonic)
    sleep: Callable[[float], None] = field(default=time.sleep)

    def delay(self, attempt_no: int) -> float:
        raw = self.base_delay * (2 ** (attempt_no - 1)) + self.jitter(attempt_no)
        return min(raw, self.max_delay)

    def allow_retry(self, used: int) -> bool:
        return used < self.max_retries


@dataclass
class CallCounter:
    """单请求共享的读调用计数，用于把 GitHub 读调用（含重试）约束在上限内。"""

    limit: int
    used: int = 0

    def try_spend(self) -> bool:
        if self.used < self.limit:
            self.used += 1
            return True
        return False

    def remaining(self) -> int:
        return self.limit - self.used