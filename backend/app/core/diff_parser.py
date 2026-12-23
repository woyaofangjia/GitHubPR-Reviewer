"""unified diff 结构化解析（纯函数，无网络，可脱离网络独立测试）。

将 unified diff 解析为文件 / 改动块 / 行三级结构，携带精确行号与增删统计。
解析确定性：同一输入恒得同一结果，不依赖随机或时间因素。
"""
import re

from app.schemas import (
    ChangeType,
    DiffFile,
    DiffHunk,
    DiffLine,
    ErrorKind,
    LineChangeType,
    StructuredDiff,
)

_DIFF_GIT_RE = re.compile(r"^diff --git a/(.+?) b/(.+)$")
_HUNK_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


class DiffParseError(Exception):
    """diff 结构无法解析，携带 parse_error 类别。"""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.kind = ErrorKind.parse_error
        self.message = message


def _clean_path(path: str | None) -> str | None:
    if path is None or path == "/dev/null":
        return None
    if path.startswith("a/") or path.startswith("b/"):
        return path[2:]
    return path


def _parse_hunks(
    block: list[str], start: int, label: str
) -> tuple[list[DiffHunk], int, int, list[str]]:
    """解析文件块中从 start 起的全部改动块，返回 hunks、增、删、告警。"""
    hunks: list[DiffHunk] = []
    additions = 0
    deletions = 0
    warnings: list[str] = []
    index = start
    while index < len(block):
        line = block[index]
        if not line.startswith("@@"):
            index += 1
            continue
        header = _HUNK_RE.match(line)
        if not header:
            raise DiffParseError(f"无法解析的改动块头: {line}")
        old_start = int(header.group(1))
        old_count = int(header.group(2)) if header.group(2) is not None else 1
        new_start = int(header.group(3))
        new_count = int(header.group(4)) if header.group(4) is not None else 1
        index += 1
        lines: list[DiffLine] = []
        old_no, new_no = old_start, new_start
        remaining_old, remaining_new = old_count, new_count
        while index < len(block):
            content_line = block[index]
            if content_line.startswith("@@") or content_line.startswith("diff --git "):
                break
            if content_line.startswith("\\"):
                # "\ No newline at end of file" 标记，跳过且不计入行号
                index += 1
                continue
            if content_line.startswith("+"):
                lines.append(
                    DiffLine(
                        change_type=LineChangeType.added,
                        content=content_line[1:],
                        new_line_no=new_no,
                    )
                )
                new_no += 1
                remaining_new -= 1
                additions += 1
            elif content_line.startswith("-"):
                lines.append(
                    DiffLine(
                        change_type=LineChangeType.removed,
                        content=content_line[1:],
                        old_line_no=old_no,
                    )
                )
                old_no += 1
                remaining_old -= 1
                deletions += 1
            elif content_line.startswith(" ") or content_line == "":
                text = content_line[1:] if content_line.startswith(" ") else ""
                lines.append(
                    DiffLine(
                        change_type=LineChangeType.context,
                        content=text,
                        old_line_no=old_no,
                        new_line_no=new_no,
                    )
                )
                old_no += 1
                new_no += 1
                remaining_old -= 1
                remaining_new -= 1
            else:
                raise DiffParseError(f"无法识别的改动行: {content_line}")
            index += 1
        hunks.append(
            DiffHunk(
                old_start=old_start,
                old_count=old_count,
                new_start=new_start,
                new_count=new_count,
                lines=lines,
            )
        )
        if remaining_old != 0 or remaining_new != 0:
            warnings.append(f"文件 {label} 的改动块不完整（可能被截断）")
    return hunks, additions, deletions, warnings


def _parse_file_block(block: list[str]) -> tuple[DiffFile, list[str]]:
    header = _DIFF_GIT_RE.match(block[0])
    a_path = header.group(1) if header else None
    b_path = header.group(2) if header else None
    is_new = is_deleted = is_binary = False
    rename_from = rename_to = None
    old_marker = new_marker = None
    index = 1
    while index < len(block):
        line = block[index]
        if line.startswith("@@"):
            break
        if line.startswith("new file mode"):
            is_new = True
        elif line.startswith("deleted file mode"):
            is_deleted = True
        elif line.startswith("rename from "):
            rename_from = line[len("rename from ") :]
        elif line.startswith("rename to "):
            rename_to = line[len("rename to ") :]
        elif line.startswith("Binary files ") or line.startswith("GIT binary patch"):
            is_binary = True
        elif line.startswith("--- "):
            old_marker = line[4:]
        elif line.startswith("+++ "):
            new_marker = line[4:]
        index += 1

    old_path = None if is_new else (_clean_path(old_marker) or a_path)
    new_path = None if is_deleted else (_clean_path(new_marker) or b_path)

    if is_new:
        change_type = ChangeType.added
    elif is_deleted:
        change_type = ChangeType.deleted
    elif rename_from is not None or rename_to is not None:
        change_type = ChangeType.renamed
    else:
        change_type = ChangeType.modified

    label = new_path or old_path or "unknown"
    if is_binary:
        return (
            DiffFile(
                old_path=old_path,
                new_path=new_path,
                change_type=change_type,
                hunks=[],
                additions=0,
                deletions=0,
                is_binary=True,
            ),
            [],
        )

    hunks, additions, deletions, warnings = _parse_hunks(block, index, label)
    return (
        DiffFile(
            old_path=old_path,
            new_path=new_path,
            change_type=change_type,
            hunks=hunks,
            additions=additions,
            deletions=deletions,
            is_binary=False,
        ),
        warnings,
    )


def parse_unified_diff(diff: str) -> StructuredDiff:
    """将 unified diff 解析为结构化改动；空 diff 返回空结果（非错误）。"""
    if diff is None or not diff.strip():
        return StructuredDiff(files=[], file_count=0, additions=0, deletions=0)

    lines = diff.splitlines()
    file_starts = [
        i for i, line in enumerate(lines) if line.startswith("diff --git ")
    ]
    if not file_starts:
        raise DiffParseError("非可解析的 unified diff：缺少 diff --git 文件头")

    files: list[DiffFile] = []
    warnings: list[str] = []
    for order, start in enumerate(file_starts):
        end = file_starts[order + 1] if order + 1 < len(file_starts) else len(lines)
        parsed_file, file_warnings = _parse_file_block(lines[start:end])
        files.append(parsed_file)
        warnings.extend(file_warnings)

    return StructuredDiff(
        files=files,
        file_count=len(files),
        additions=sum(f.additions for f in files),
        deletions=sum(f.deletions for f in files),
        warnings=warnings,
    )