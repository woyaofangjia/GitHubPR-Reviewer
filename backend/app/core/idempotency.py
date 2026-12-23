"""进程内 TTL 幂等注册表（仅进程内存，不持久化；重启丢失为已知限制）。"""
import threading
import time
from collections import OrderedDict
from typing import Callable

from app.config import settings


class DeliveryRegistry:
    """以 OrderedDict 记录幂等键 → 过期时刻，锁内原子占用并做 TTL/容量淘汰。"""

    def __init__(
        self,
        ttl_seconds: float,
        capacity: int,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._ttl = ttl_seconds
        self._capacity = capacity
        self._clock = clock
        self._entries: OrderedDict[str, float] = OrderedDict()
        self._lock = threading.Lock()

    def _purge(self, now: float) -> None:
        while self._entries:
            _key, expire_at = next(iter(self._entries.items()))
            if expire_at <= now:
                self._entries.popitem(last=False)
            else:
                break

    def claim(self, key: str) -> bool:
        with self._lock:
            now = self._clock()
            self._purge(now)
            if key in self._entries:
                return False
            self._entries[key] = now + self._ttl
            if len(self._entries) > self._capacity:
                self._entries.popitem(last=False)
            return True

    def size(self) -> int:
        with self._lock:
            return len(self._entries)

    def reset(self) -> None:
        with self._lock:
            self._entries.clear()


_registry: DeliveryRegistry | None = None
_registry_lock = threading.Lock()


def _get_registry() -> DeliveryRegistry:
    global _registry
    with _registry_lock:
        if _registry is None:
            _registry = DeliveryRegistry(
                settings.webhook_idempotency_ttl_seconds,
                settings.idempotency_max_entries,
            )
        return _registry


def claim_delivery(key: str) -> bool:
    """单例门面：首次占用返回 True，重复返回 False；内部异常视为首次放行。"""
    try:
        return _get_registry().claim(key)
    except Exception:  # 宁可重复也不拒合法投递
        return True


def reset() -> None:
    global _registry
    with _registry_lock:
        _registry = None