import httpx

from app.config import settings
from app.schemas import AnalysisErrorKind
from app.services.analyzer import AnalysisError, call_llm_with_retry
from app.services.budget import ReviewBudget
from app.services.retry import RetrySpec


def _setup(monkeypatch):
    monkeypatch.setattr(settings, "llm_base_url", "https://llm.example/v1")
    monkeypatch.setattr(settings, "llm_api_key", "k")
    monkeypatch.setattr(settings, "llm_model", "m")


def _budget() -> ReviewBudget:
    return ReviewBudget(
        max_llm_calls=10,
        max_total_tokens=10**9,
        llm_total_timeout=1000.0,
        review_total_timeout=1000.0,
        clock=lambda: 0.0,
    )


def _retry(max_retries=2, waits=None) -> RetrySpec:
    sink = waits if waits is not None else []
    return RetrySpec(
        max_retries=max_retries,
        base_delay=1.0,
        max_delay=8.0,
        jitter=lambda _n: 0.0,
        clock=lambda: 0.0,
        sleep=lambda s: sink.append(s),
    )


def test_retry_then_success(monkeypatch):
    _setup(monkeypatch)
    statuses = [500, 500, 200]

    def handler(_request):
        code = statuses.pop(0)
        if code == 200:
            return httpx.Response(
                200, json={"choices": [{"message": {"content": "ok"}}]}
            )
        return httpx.Response(code, json={"error": "x"})

    waits = []
    client = httpx.Client(transport=httpx.MockTransport(handler))
    out = call_llm_with_retry(
        [{"role": "user", "content": "hi"}],
        retry=_retry(waits=waits),
        budget=(budget := _budget()),
        client=client,
    )
    assert out == "ok"
    assert budget.llm_calls == 3
    assert budget.retries == 2
    assert waits == [1.0, 2.0]


def test_deterministic_failure_not_retried(monkeypatch):
    _setup(monkeypatch)

    def handler(_request):
        return httpx.Response(401, json={})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    budget = _budget()
    try:
        call_llm_with_retry(
            [{"role": "user", "content": "hi"}],
            retry=_retry(),
            budget=budget,
            client=client,
        )
        raise AssertionError("应抛出确定性失败")
    except AnalysisError as exc:
        assert exc.kind == AnalysisErrorKind.upstream_error
        assert exc.retryable is False
    assert budget.llm_calls == 1


def test_retry_exhausted(monkeypatch):
    _setup(monkeypatch)

    def handler(_request):
        return httpx.Response(500, json={})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    budget = _budget()
    try:
        call_llm_with_retry(
            [{"role": "user", "content": "hi"}],
            retry=_retry(max_retries=1),
            budget=budget,
            client=client,
        )
        raise AssertionError("应抛出重试耗尽")
    except AnalysisError as exc:
        assert exc.kind == AnalysisErrorKind.retry_exhausted
    assert budget.llm_calls == 2