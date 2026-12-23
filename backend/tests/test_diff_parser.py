import pytest

from app.core.diff_parser import DiffParseError, parse_unified_diff

MODIFIED_DIFF = (
    "diff --git a/app.py b/app.py\n"
    "index 111..222 100644\n"
    "--- a/app.py\n"
    "+++ b/app.py\n"
    "@@ -1,2 +1,3 @@\n"
    " def run():\n"
    "-    old()\n"
    "+    new()\n"
    "+    log()\n"
)

ADDED_DIFF = (
    "diff --git a/new.py b/new.py\n"
    "new file mode 100644\n"
    "--- /dev/null\n"
    "+++ b/new.py\n"
    "@@ -0,0 +1,2 @@\n"
    "+line1\n"
    "+line2\n"
)

DELETED_DIFF = (
    "diff --git a/old.py b/old.py\n"
    "deleted file mode 100644\n"
    "--- a/old.py\n"
    "+++ /dev/null\n"
    "@@ -1,2 +0,0 @@\n"
    "-line1\n"
    "-line2\n"
)

RENAMED_DIFF = (
    "diff --git a/a.py b/b.py\n"
    "similarity index 100%\n"
    "rename from a.py\n"
    "rename to b.py\n"
)

BINARY_DIFF = (
    "diff --git a/logo.png b/logo.png\n"
    "index 555..666 100644\n"
    "Binary files a/logo.png and b/logo.png differ\n"
)


def test_modified_file_structure_and_line_mapping():
    result = parse_unified_diff(MODIFIED_DIFF)
    assert result.file_count == 1
    assert result.additions == 2
    assert result.deletions == 1
    diff_file = result.files[0]
    assert diff_file.change_type.value == "modified"
    assert diff_file.old_path == "app.py"
    assert diff_file.new_path == "app.py"
    hunk = diff_file.hunks[0]
    assert (hunk.old_start, hunk.old_count, hunk.new_start, hunk.new_count) == (
        1,
        2,
        1,
        3,
    )
    context, removed, added_new, added_log = hunk.lines
    assert context.change_type.value == "context"
    assert (context.old_line_no, context.new_line_no) == (1, 1)
    assert (removed.change_type.value, removed.old_line_no, removed.new_line_no) == (
        "removed",
        2,
        None,
    )
    assert (added_new.change_type.value, added_new.new_line_no) == ("added", 2)
    assert (added_log.change_type.value, added_log.new_line_no) == ("added", 3)
    assert added_log.content == "    log()"


def test_added_file():
    result = parse_unified_diff(ADDED_DIFF)
    assert result.file_count == 1
    diff_file = result.files[0]
    assert diff_file.change_type.value == "added"
    assert diff_file.old_path is None
    assert diff_file.new_path == "new.py"
    assert (diff_file.additions, diff_file.deletions) == (2, 0)


def test_deleted_file():
    result = parse_unified_diff(DELETED_DIFF)
    diff_file = result.files[0]
    assert diff_file.change_type.value == "deleted"
    assert diff_file.old_path == "old.py"
    assert diff_file.new_path is None
    assert (diff_file.additions, diff_file.deletions) == (0, 2)


def test_renamed_file_no_hunks():
    result = parse_unified_diff(RENAMED_DIFF)
    diff_file = result.files[0]
    assert diff_file.change_type.value == "renamed"
    assert diff_file.old_path == "a.py"
    assert diff_file.new_path == "b.py"
    assert diff_file.hunks == []
    assert (diff_file.additions, diff_file.deletions) == (0, 0)


def test_binary_file():
    result = parse_unified_diff(BINARY_DIFF)
    diff_file = result.files[0]
    assert diff_file.is_binary is True
    assert diff_file.hunks == []


def test_multi_hunk():
    diff = (
        "diff --git a/m.py b/m.py\n"
        "--- a/m.py\n"
        "+++ b/m.py\n"
        "@@ -1,1 +1,1 @@\n"
        "-a\n"
        "+b\n"
        "@@ -10,1 +10,1 @@\n"
        "-c\n"
        "+d\n"
    )
    result = parse_unified_diff(diff)
    hunks = result.files[0].hunks
    assert len(hunks) == 2
    assert (hunks[1].old_start, hunks[1].new_start) == (10, 10)


def test_empty_diff():
    result = parse_unified_diff("")
    assert result.files == []
    assert result.file_count == 0
    assert (result.additions, result.deletions) == (0, 0)


def test_truncated_diff_warns_not_raises():
    truncated = (
        "diff --git a/x.py b/x.py\n"
        "--- a/x.py\n"
        "+++ b/x.py\n"
        "@@ -1,3 +1,3 @@\n"
        " a\n"
    )
    result = parse_unified_diff(truncated)
    assert result.file_count == 1
    assert len(result.warnings) >= 1


def test_invalid_structure_raises():
    with pytest.raises(DiffParseError):
        parse_unified_diff("not a unified diff")


def test_deterministic():
    first = parse_unified_diff(MODIFIED_DIFF)
    second = parse_unified_diff(MODIFIED_DIFF)
    assert first.model_dump() == second.model_dump()