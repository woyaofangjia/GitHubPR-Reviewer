import logging

from app.config import settings
from app.core import pipeline
from app.schemas import (
    AnalysisErrorKind,
    ChangeType,
    DiffFile,
    DiffHunk,
    DiffLine,
    LineChangeType,
    ResultStatus,
    ReviewRequest,
    StructuredDiff,
)
from app.services import analyzer
from app.services.budget import ReviewBudget
from app.services.retry import RetrySpec

SMALL_DIFF = (
    "diff --git a/a.py b/a.py\n"
    "--- a/a.py\n"
    "+++ b/a.py\n"
    "@@ -1 +1,2 @@\n"
    " x\n"
    "+y\n"
)


def _file(name, lines_per_hunk=4, hunk_count=1):
    hunks = []
    for _ in range(hunk_count):
        lines = [
            DiffLine(
                change_type=LineChangeType.context,
                content="x",
                old_line_no=1,
                new_line_no=1,
            )
            for _ in range(lines_per_hunk)
        ]
        hunks.append(
            DiffHunk(
                old_start=1,
                old_count=lines_per_hunk,
                new_start=1,
                new_count=lines_per_hunk,
                lines=lines,
            )
        )
    return DiffFile(
        old_path=name,
        new_path=name,
        change_type=ChangeType.modified,
        hunks=hunks,
        additions=0,
        deletions=0,
    )


def _structured(files):
    return StructuredDiff(files=files, file_count=len(files))


def _budget():
    return ReviewBudget(
        max_llm_calls=10,
        max_total_tokens=10**9,
        llm_total_timeout=1000.0,
        review_total_timeout=1000.0,
        clock=lambda: 0.0,
    )


def _retry():
    return RetrySpec(
        max_retries=0,
        jitter=lambda _n: 0.0,
        clock=lambda: 0.0,
        sleep=lambda _s: None,
    )


def _param(monkeypatch):
    monkeypatch.setattr(settings, "cost_control_enabled", True)
    monkeypatch.setattr(settings, "max_diff_lines", 10**9)
    monkeypatch.setattr(settings, "max_diff_bytes", 10**9)
    monkeypatch.setattr(settings, "max_prompt_tokens", 10**9)


def test_segments_truncated_warning(monkeypatch):
    _param(monkeypatch)
    monkeypatch.setattr(settings, "max_segment_lines", 8)
    monkeypatch.setattr(settings, "max_diff_segments", 2)
    monkeypatch.setattr(
        analyzer, "analyze", lambda structured, context, **kw: []
    )
    files = [_file(f"f{i}.py") for i in range(6)]
    plan_info = {"segments": 1, "truncated": False, "degraded": False}
    result = pipeline._assemble(
        _structured(files), [], _budget(), _retry(), plan_info
    )
    assert result.status == ResultStatus.empty
    assert any("段数上限" in w for w in result.structured_diff.warnings)
    assert plan_info["truncated"] is True


def test_cost_control_off_over_scale_fails(monkeypatch):
    monkeypatch.setattr(settings, "cost_control_enabled", False)
    monkeypatch.setattr(settings, "max_diff_lines", 1)
    monkeypatch.setattr(settings, "max_diff_bytes", 10**9)
    result = pipeline._assemble(
        _structured([_file("a.py")]), [], _budget(), _retry(),
        {"segments": 1, "truncated": False, "degraded": False},
    )
    assert result.status == ResultStatus.failed
    assert result.error is not None


def test_all_segments_failed(monkeypatch):
    _param(monkeypatch)

    def boom(_structured, _context, **_kw):
        raise analyzer.AnalysisError(AnalysisErrorKind.timeout, "x")

    monkeypatch.setattr(analyzer, "analyze", boom)
    plan_info = {"segments": 1, "truncated": False, "degraded": False, "error_kind": ""}
    result = pipeline._assemble(
        _structured([_file("a.py")]), [], _budget(), _retry(), plan_info
    )
    assert result.status == ResultStatus.failed
    assert plan_info["error_kind"] == "timeout"


def test_partial_failure_marks_degraded(monkeypatch):
    _param(monkeypatch)
    monkeypatch.setattr(settings, "max_segment_lines", 8)
    monkeypatch.setattr(settings, "max_diff_segments", 8)
    calls = {"n": 0}

    def flaky(_structured, _context, **_kw):
        calls["n"] += 1
        if calls["n"] == 1:
            raise analyzer.AnalysisError(AnalysisErrorKind.timeout, "x")
        return []

    monkeypatch.setattr(analyzer, "analyze", flaky)
    files = [_file(f"f{i}.py", lines_per_hunk=8) for i in range(2)]
    plan_info = {"segments": 1, "truncated": False, "degraded": False, "error_kind": ""}
    result = pipeline._assemble(
        _structured(files), [], _budget(), _retry(), plan_info
    )
    assert result.status == ResultStatus.empty
    assert plan_info["degraded"] is True
    assert plan_info["error_kind"] == ""


def test_run_review_emits_record(monkeypatch, caplog):
    _param(monkeypatch)
    monkeypatch.setattr(
        analyzer, "analyze", lambda structured, context, **kw: []
    )
    with caplog.at_level(logging.INFO):
        pipeline.run_review(ReviewRequest(diff=SMALL_DIFF))
    joined = "\n".join(r.getMessage() for r in caplog.records)
    assert "review_run" in joined
    assert "error_kind=" in joined


def test_run_review_records_error_kind(monkeypatch, caplog):
    _param(monkeypatch)

    def boom(_structured, _context, **_kw):
        raise analyzer.AnalysisError(AnalysisErrorKind.timeout, "x")

    monkeypatch.setattr(analyzer, "analyze", boom)
    with caplog.at_level(logging.INFO):
        pipeline.run_review(ReviewRequest(diff=SMALL_DIFF))
    joined = "\n".join(r.getMessage() for r in caplog.records)
    assert "error_kind=timeout" in joined