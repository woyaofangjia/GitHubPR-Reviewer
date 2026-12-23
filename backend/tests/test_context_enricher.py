from app.config import settings
from app.core import context_enricher
from app.schemas import (
    ChangeType,
    ContextGranularity,
    DiffFile,
    DiffHunk,
    DiffLine,
    LineChangeType,
    RelatedCodeContext,
    StructuredDiff,
)


def _source() -> str:
    lines = ["def foo(x):", "    return x + 1", "", "def big():"]
    lines += ["    value = 1"] * 40
    lines += ["    return value", "", "def caller():", "    return foo(2)"]
    return "\n".join(lines) + "\n"


def _modified_diff_file(path="a.py", new_line=2) -> DiffFile:
    return DiffFile(
        old_path=path,
        new_path=path,
        change_type=ChangeType.modified,
        hunks=[
            DiffHunk(
                old_start=1,
                old_count=1,
                new_start=new_line,
                new_count=1,
                lines=[
                    DiffLine(
                        change_type=LineChangeType.added,
                        content="    return x + 1",
                        new_line_no=new_line,
                    )
                ],
            )
        ],
        additions=1,
        deletions=0,
        is_binary=False,
    )


def _structured(*files: DiffFile) -> StructuredDiff:
    return StructuredDiff(files=list(files), file_count=len(files), additions=1)


def _ctx(file_path="a.py", content=None, available=True):
    return RelatedCodeContext(
        file_path=file_path,
        content=_source() if content is None else content,
        available=available,
        source_ref="h",
    )


def test_changed_lines_new_side_for_modified():
    assert context_enricher._changed_lines(_modified_diff_file(new_line=2)) == {2}


def test_changed_lines_old_side_for_deleted():
    diff_file = DiffFile(
        old_path="a.py",
        new_path=None,
        change_type=ChangeType.deleted,
        hunks=[
            DiffHunk(
                old_start=1,
                old_count=1,
                new_start=0,
                new_count=0,
                lines=[
                    DiffLine(
                        change_type=LineChangeType.removed,
                        content="x",
                        old_line_no=3,
                    )
                ],
            )
        ],
        deletions=1,
        is_binary=False,
    )
    assert context_enricher._changed_lines(diff_file) == {3}


def test_changed_lines_binary_empty():
    diff_file = DiffFile(
        old_path="a.png",
        new_path="a.png",
        change_type=ChangeType.modified,
        is_binary=True,
    )
    assert context_enricher._changed_lines(diff_file) == set()


def test_function_boundaries_decorator_class_nested():
    src = (
        "@deco\n"
        "def outer():\n"
        "    def inner():\n"
        "        return 1\n"
        "    return inner()\n"
        "\n"
        "class C:\n"
        "    def method(self):\n"
        "        return 2\n"
    )
    funcs = context_enricher._function_boundaries(src)
    names = {f.name for f in funcs}
    assert {"outer", "inner", "method"} <= names
    outer = next(f for f in funcs if f.name == "outer")
    assert outer.start_line == 1


def test_function_boundaries_syntax_error_returns_empty():
    assert context_enricher._function_boundaries("def bad(:\n") == []


def test_changed_functions_innermost_and_multi():
    src = "def a():\n    return 1\ndef b():\n    return 2\n"
    funcs = context_enricher._function_boundaries(src)
    changed = context_enricher._changed_functions(funcs, {2, 4})
    assert {f.name for f in changed} == {"a", "b"}
    assert all(f.is_changed for f in changed)


def test_changed_functions_module_level_empty():
    funcs = context_enricher._function_boundaries("x = 1\ny = 2\n")
    assert context_enricher._changed_functions(funcs, {1}) == []


def test_call_sites_name_and_attribute():
    src = "def foo():\n    return 1\nfoo()\nobj.foo()\n"
    funcs = context_enricher._function_boundaries(src)
    foo = [f for f in funcs if f.name == "foo"]
    sites = context_enricher._find_call_sites(src, foo, "a.py")
    assert {s.line for s in sites} == {3, 4}
    assert all(s.callee == "foo" for s in sites)


def test_call_sites_empty_when_no_call():
    src = "def foo():\n    return 1\n"
    funcs = context_enricher._function_boundaries(src)
    assert context_enricher._find_call_sites(src, funcs, "a.py") == []


def test_enrich_function_level():
    structured = _structured(_modified_diff_file())
    out = context_enricher.enrich_context(structured, [_ctx()])
    item = out[0]
    assert item.granularity == ContextGranularity.function
    assert item.degraded is False
    assert item.functions and item.functions[0].name == "foo"
    assert item.functions[0].is_changed is True
    assert any(s.callee == "foo" for s in item.call_sites)
    assert "改动函数 foo" in item.content
    assert len(item.content) < len(_source())


def test_enrich_non_python_degrades():
    structured = _structured(_modified_diff_file(path="README.md"))
    out = context_enricher.enrich_context(
        structured, [_ctx(file_path="README.md", content="hello")]
    )
    item = out[0]
    assert item.granularity == ContextGranularity.file
    assert item.degraded is True
    assert item.content == "hello"


def test_enrich_unavailable_kept_unavailable():
    structured = _structured(_modified_diff_file())
    item = RelatedCodeContext(
        file_path="a.py", content=None, available=False, source_ref="h"
    )
    out = context_enricher.enrich_context(structured, [item])
    assert out[0].granularity == ContextGranularity.file
    assert out[0].degraded is False
    assert out[0].content is None


def test_enrich_no_function_attribution_degrades():
    structured = _structured(_modified_diff_file(new_line=1))
    out = context_enricher.enrich_context(
        structured, [_ctx(content="x = 1\ny = 2\n")]
    )
    assert out[0].granularity == ContextGranularity.file
    assert out[0].degraded is True


def test_enrich_switch_off_uses_file(monkeypatch):
    monkeypatch.setattr(settings, "context_enhance_enabled", False)
    structured = _structured(_modified_diff_file())
    out = context_enricher.enrich_context(structured, [_ctx()])
    assert out[0].granularity == ContextGranularity.file
    assert out[0].degraded is False


def test_enrich_char_budget_marks_degraded(monkeypatch):
    monkeypatch.setattr(settings, "context_max_chars", 20)
    structured = _structured(_modified_diff_file())
    out = context_enricher.enrich_context(structured, [_ctx()])
    assert out[0].granularity == ContextGranularity.function
    assert out[0].degraded is True


def test_enrich_exception_isolation(monkeypatch):
    structured = _structured(
        _modified_diff_file(path="a.py"), _modified_diff_file(path="b.py")
    )
    context = [_ctx(file_path="a.py"), _ctx(file_path="b.py")]
    original = context_enricher._enrich_one

    def flaky(diff_file, item):
        if item.file_path == "b.py":
            raise RuntimeError("boom")
        return original(diff_file, item)

    monkeypatch.setattr(context_enricher, "_enrich_one", flaky)
    out = context_enricher.enrich_context(structured, context)
    by_path = {item.file_path: item for item in out}
    assert by_path["a.py"].granularity == ContextGranularity.function
    assert by_path["b.py"].granularity == ContextGranularity.file
    assert by_path["b.py"].degraded is True


def test_enrich_deterministic():
    structured = _structured(_modified_diff_file())
    first = context_enricher.enrich_context(structured, [_ctx()])
    second = context_enricher.enrich_context(structured, [_ctx()])
    assert [i.model_dump() for i in first] == [i.model_dump() for i in second]