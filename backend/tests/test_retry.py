from app.services.retry import CallCounter, RetrySpec


def _spec(**overrides):
    base = {
        "max_retries": 2,
        "base_delay": 1.0,
        "max_delay": 8.0,
        "jitter": lambda _n: 0.0,
        "clock": lambda: 0.0,
        "sleep": lambda _s: None,
    }
    base.update(overrides)
    return RetrySpec(**base)


def test_delay_sequence_and_cap():
    spec = _spec()
    assert spec.delay(1) == 1.0
    assert spec.delay(2) == 2.0
    assert spec.delay(4) == 8.0
    assert spec.delay(5) == 8.0


def test_delay_positive_jitter_in_range():
    spec = _spec(jitter=lambda n: 0.5)
    assert spec.delay(1) == 1.5
    assert spec.delay(2) == 2.5


def test_allow_retry_zero_disables():
    assert _spec(max_retries=0).allow_retry(0) is False


def test_allow_retry_bounded():
    spec = _spec(max_retries=2)
    assert spec.allow_retry(0) is True
    assert spec.allow_retry(1) is True
    assert spec.allow_retry(2) is False


def test_call_counter():
    counter = CallCounter(limit=2)
    assert counter.try_spend() is True
    assert counter.try_spend() is True
    assert counter.try_spend() is False
    assert counter.remaining() == 0