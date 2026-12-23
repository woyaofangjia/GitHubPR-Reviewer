from app.core.input_plan import plan_review_input, trim_segment_hunks
from app.schemas import (
    ChangeType,
    DiffFile,
    DiffHunk,
    DiffLine,
    LineChangeType,
    StructuredDiff,
)


def _file(name, hunk_count=1, lines_per_hunk=1):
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


def test_plan_small_single_segment():
    plan = plan_review_input(
        _structured([_file("a.py")]),
        max_diff_lines=3000,
        max_diff_bytes=524288,
        max_segment_lines=600,
        max_diff_segments=8,
    )
    assert plan.over_scale is False
    assert len(plan.segments) == 1
    assert plan.truncated is False
    assert plan.segments[0].segment_structured.file_count == 1


def test_plan_over_scale():
    plan = plan_review_input(
        _structured([_file("a.py", hunk_count=5, lines_per_hunk=1000)]),
        max_diff_lines=100,
        max_diff_bytes=10**9,
        max_segment_lines=600,
        max_diff_segments=8,
    )
    assert plan.over_scale is True


def test_plan_segments_and_uncovered():
    files = [_file(f"f{i}.py", hunk_count=1, lines_per_hunk=10) for i in range(12)]
    plan = plan_review_input(
        _structured(files),
        max_diff_lines=10**9,
        max_diff_bytes=10**9,
        max_segment_lines=24,
        max_diff_segments=4,
    )
    assert len(plan.segments) == 4
    assert plan.truncated is True
    assert len(plan.uncovered_files) == 4


def test_plan_deterministic():
    structured = _structured([_file("a.py"), _file("b.py")])
    first = plan_review_input(
        structured,
        max_diff_lines=3000,
        max_diff_bytes=524288,
        max_segment_lines=600,
        max_diff_segments=8,
    )
    second = plan_review_input(
        structured,
        max_diff_lines=3000,
        max_diff_bytes=524288,
        max_segment_lines=600,
        max_diff_segments=8,
    )
    assert first == second


def test_trim_segment_hunks_single_hunk_unfits():
    files = [_file("a.py", hunk_count=3, lines_per_hunk=2)]
    plan = plan_review_input(
        _structured(files),
        max_diff_lines=3000,
        max_diff_bytes=524288,
        max_segment_lines=600,
        max_diff_segments=8,
    )
    result = trim_segment_hunks(
        plan.segments[0], 0, lambda _sd: 999999
    )
    assert result.fits is False
    assert result.dropped_hunks == 2