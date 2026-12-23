import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


@pytest.fixture(autouse=True)
def _reset_idempotency():
    """每个用例前后重置进程内幂等注册表，避免投递标识状态串扰。"""
    from app.core import idempotency

    idempotency.reset()
    yield
    idempotency.reset()