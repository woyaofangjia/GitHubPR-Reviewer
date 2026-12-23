from app.config import settings
from app.core import pipeline
from app.schemas import AnalysisErrorKind, Finding, ReviewRequest
from app.services import analyzer

MODIFIED_DIFF = (
    "diff --git a/app.py b/app.py\n"
    "--- a/app.py\n"
    "+++ b/app.py\n"
    "@@ -1,2 +1,3 @@\n"
    " def run():\n"
    "-    old()\n"
    "+    new()\n"
    "+    log()\n"
)


def _run():
    return pipeline.run_review(ReviewRequest(diff=MODIFIED_DIFF))


def _finding() -> Finding:
    return Finding(
        severity="high",
        category="security",
        file="app.py",
        line=2,
        title="t",
        trigger="tr",
        impact="im",
        suggestion="s",
        evidence="e",
    )


def test_empty_diff_skips_analysis(monkeypatch):
    def boom(_structured, _context, **_kwargs):
        raise AssertionError("空改动不应调用分析")

    monkeypatch.setattr(analyzer, "analyze", boom)
    result = pipeline.run_review(ReviewRequest(diff=""))
    assert result.result_state.value == "no_changes"
    assert result.status.value == "empty"
    assert result.findings == []


def test_analysis_has_findings(monkeypatch):
    monkeypatch.setattr(
        analyzer, "analyze", lambda structured, context, **kwargs: [_finding()]
    )
    result = _run()
    assert result.status.value == "has_findings"
    assert result.result_state.value == "fetched"
    assert len(result.findings) == 1


def test_analysis_empty(monkeypatch):
    monkeypatch.setattr(
        analyzer, "analyze", lambda structured, context, **kwargs: []
    )
    result = _run()
    assert result.status.value == "empty"
    assert result.result_state.value == "fetched"
    assert result.findings == []


def test_analysis_failure_returns_failed_but_keeps_fetched(monkeypatch):
    def raise_error(_structured, _context, **_kwargs):
        raise analyzer.AnalysisError(AnalysisErrorKind.timeout, "分析超时")

    monkeypatch.setattr(analyzer, "analyze", raise_error)
    result = _run()
    assert result.status.value == "failed"
    assert result.result_state.value == "fetched"
    assert result.findings == []
    assert result.error == "分析超时"
    assert result.structured_diff is not None


def test_analysis_not_configured(monkeypatch):
    monkeypatch.setattr(settings, "llm_base_url", "")
    monkeypatch.setattr(settings, "llm_api_key", "")
    monkeypatch.setattr(settings, "llm_model", "")
    result = _run()
    assert result.status.value == "failed"
    assert result.result_state.value == "fetched"
    assert result.findings == []
    assert result.error is not None