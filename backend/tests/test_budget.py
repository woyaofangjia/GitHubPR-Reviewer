from app.schemas import AnalysisErrorKind
from app.services.budget import ReviewBudget, estimate_tokens


def _budget(**overrides):
    base = {
        "max_llm_calls": 2,
        "max_total_tokens": 100,
        "llm_total_timeout": 10.0,
        "review_total_timeout": 20.0,
        "clock": lambda: 0.0,
    }
    base.update(overrides)
    return ReviewBudget(**base)


def test_estimate_tokens():
    assert estimate_tokens("abcd") == 2
    assert estimate_tokens("") == 0


def test_call_count_gate():
    budget = _budget(max_llm_calls=1)
    assert budget.can_start_call(10) is True
    budget.record_attempt()
    assert budget.can_start_call(10) is False
    assert budget.stop_reason() == AnalysisErrorKind.budget_exceeded


def test_token_gate():
    budget = _budget(max_total_tokens=10)
    assert budget.can_start_call(11) is False


def test_llm_elapsed_gate():
    budget = _budget(llm_total_timeout=5.0)
    budget.record_llm_elapsed(5.0)
    assert budget.can_start_call(0) is False


def test_review_timeout_gate():
    clock = {"now": 0.0}
    budget = _budget(
        clock=lambda: clock["now"],
        review_total_timeout=20.0,
        started_at=0.0,
    )
    clock["now"] = 25.0
    assert budget.can_start_call(0) is False


def test_record_monotonic():
    budget = _budget()
    budget.record_attempt()
    budget.record_retry()
    budget.record_tokens(5)
    assert (budget.llm_calls, budget.retries, budget.tokens) == (1, 1, 5)