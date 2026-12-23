from app.schemas import (
    ContextGranularity,
    RelatedCodeContext,
    StructuredDiff,
)
from app.services import analyzer


def _ctx(**overrides):
    base = {
        "file_path": "a.py",
        "content": "def foo():\n    return 1",
        "available": True,
        "source_ref": "h",
    }
    base.update(overrides)
    return RelatedCodeContext(**base)


def test_render_function_level():
    ctx = _ctx(granularity=ContextGranularity.function, degraded=False)
    text = analyzer._render_context([ctx])
    assert "函数级" in text
    assert "def foo" in text


def test_render_file_degraded():
    ctx = _ctx(granularity=ContextGranularity.file, degraded=True)
    text = analyzer._render_context([ctx])
    assert "降级" in text


def test_render_unavailable():
    ctx = _ctx(available=False, content=None)
    text = analyzer._render_context([ctx])
    assert "不可用" in text


def test_build_messages_two_messages_no_secret():
    messages = analyzer.build_messages(StructuredDiff(), [_ctx()])
    assert [m["role"] for m in messages] == ["system", "user"]
    assert "追踪" not in messages[0]["content"]