"""输入规划：规模判定、按文件边界分段、段数截断与单文件段 hunk 截断（纯函数）。"""
from dataclasses import dataclass
from typing import Callable

from app.schemas import DiffFile, StructuredDiff


@dataclass(frozen=True)
class Segment:
    files: tuple[DiffFile, ...]
    segment_structured: StructuredDiff


@dataclass(frozen=True)
class SegmentPlan:
    segments: tuple[Segment, ...]
    uncovered_files: tuple[str, ...]
    truncated: bool
    over_scale: bool
    diff_lines: int
    diff_bytes: int


@dataclass(frozen=True)
class TrimResult:
    segment: Segment
    dropped_hunks: int
    fits: bool


def _file_lines(diff_file: DiffFile) -> int:
    return 1 + len(diff_file.hunks) + sum(len(h.lines) for h in diff_file.hunks)


def _file_bytes(diff_file: DiffFile) -> int:
    path = diff_file.new_path or diff_file.old_path or ""
    total = len(path.encode("utf-8")) + 1
    for hunk in diff_file.hunks:
        total += 24
        for line in hunk.lines:
            total += len(line.content.encode("utf-8")) + 2
    return total


def _path(diff_file: DiffFile) -> str:
    return diff_file.new_path or diff_file.old_path or ""


def _make_segment(files: list[DiffFile], warnings: list[str]) -> Segment:
    subset = StructuredDiff(
        files=list(files),
        file_count=len(files),
        additions=sum(f.additions for f in files),
        deletions=sum(f.deletions for f in files),
        warnings=list(warnings),
    )
    return Segment(files=tuple(files), segment_structured=subset)


def plan_review_input(
    structured: StructuredDiff,
    *,
    max_diff_lines: int,
    max_diff_bytes: int,
    max_segment_lines: int,
    max_diff_segments: int,
) -> SegmentPlan:
    """按文件边界装填分段、段数截断；deterministic，不含随机/时间。"""
    diff_lines = sum(_file_lines(f) for f in structured.files)
    diff_bytes = sum(_file_bytes(f) for f in structured.files)
    over_scale = diff_lines > max_diff_lines or diff_bytes > max_diff_bytes

    groups: list[list[DiffFile]] = []
    current: list[DiffFile] = []
    current_lines = 0
    for diff_file in structured.files:
        file_lines = _file_lines(diff_file)
        if file_lines > max_segment_lines:
            if current:
                groups.append(current)
                current = []
                current_lines = 0
            groups.append([diff_file])
            continue
        if current and current_lines + file_lines > max_segment_lines:
            groups.append(current)
            current = []
            current_lines = 0
        current.append(diff_file)
        current_lines += file_lines
    if current:
        groups.append(current)

    truncated = False
    uncovered: list[str] = []
    if len(groups) > max_diff_segments:
        for extra in groups[max_diff_segments:]:
            uncovered.extend(_path(f) for f in extra)
        groups = groups[:max_diff_segments]
        truncated = True

    segments = tuple(_make_segment(files, structured.warnings) for files in groups)
    return SegmentPlan(
        segments=segments,
        uncovered_files=tuple(uncovered),
        truncated=truncated,
        over_scale=over_scale,
        diff_lines=diff_lines,
        diff_bytes=diff_bytes,
    )


def trim_segment_hunks(
    segment: Segment,
    max_tokens: int,
    estimator: Callable[[StructuredDiff], int],
) -> TrimResult:
    """单文件段按 hunk 边界从尾部丢弃改动块直至估算落入预算；至少保留首个 hunk。"""
    if len(segment.files) != 1:
        return TrimResult(segment=segment, dropped_hunks=0, fits=False)
    diff_file = segment.files[0]
    hunks = list(diff_file.hunks)
    warnings = list(segment.segment_structured.warnings)
    dropped = 0
    while True:
        candidate_file = diff_file.model_copy(update={"hunks": hunks})
        candidate = _make_segment([candidate_file], warnings)
        if estimator(candidate.segment_structured) <= max_tokens:
            return TrimResult(segment=candidate, dropped_hunks=dropped, fits=True)
        if len(hunks) <= 1:
            return TrimResult(segment=candidate, dropped_hunks=dropped, fits=False)
        hunks = hunks[:-1]
        dropped += 1