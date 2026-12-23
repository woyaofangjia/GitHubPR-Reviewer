import json

import httpx
import pytest

from app.config import settings
from app.schemas import (
    AnalysisErrorKind,
    ChangeType,
    DiffFile,
    DiffHunk,
    DiffLine,
    LineChangeType,
    RelatedCodeContext,
    StructuredDiff,
)
from app.services import analyzer

REF = "h"


def _structured() -> StructuredDiff:
    return StructuredDiff(
        files=[
            DiffFile(
                old_path="a.py",
                new_path="a.py",
                change_type=ChangeType.modified,
                hunks=[
                    DiffHunk(
                        old_start=1,
                        old_count=1,
                        new_start=1,
                        new_count=2,
                        lines=[
                            DiffLine(
                                change_type=LineChangeType.context,
                                content="x",
                                old_line_no=1,
                                new_line_no=1,
                            ),
                            DiffLine(
                                change_type=LineChangeType.added,
                                content="y",
                                new_line_no=2,
                            ),
                        ],
                    )
                ],
                additions=1,
                deletions=0,
                is_binary=False,
            )
        ],
        file_count=1,
        additions=1,
        deletions=0,
    )


def _finding_dict(**overrides) -> dict:
    base = {
        "severity": "high",
        "category": "security",
        "file": "a.py",
        "line": 2,
        "title": "t",
        "trigger": "tr",
        "impact": "im",
        "suggestion": "s",
        "evidence": "e",
    }
    base.update(overrides)
    return base


def _client(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


def _set_cfg(monkeypatch, base="https://llm.example/v1", key="k", model="m"):
    monkeypatch.setattr(settings, "llm_base_url", base)
    monkeypatch.setattr(settings, "llm_api_key", key)
    monkeypatch.setattr(settings, "llm_model", model)


# ---------- build_messages ----------
def test_build_messages_contains_requirements():
    context = [
        RelatedCodeContext(
            file_path="a.py", content="x\ny", available=True, source_ref=REF
        )
    ]
    messages = analyzer.build_messages(_structured(), context)
    assert len(messages) == 2
    assert messages[0]["role"] == "system"
    system = messages[0]["content"]
    user = messages[1]["content"]
    for keyword in ("functional", "security", "regression", "test-coverage"):
        assert keyword in system
    for field in ("severity", "category", "file", "line", "evidence"):
        assert field in system
    assert "findings" in system
    assert "a.py" in user


def test_build_messages_renders_new_line_numbers():
    messages = analyzer.build_messages(_structured(), [])
    user = messages[1]["content"]
    assert "    1 | x" in user
    assert "+    2 | y" in user
    assert "新侧行号" in messages[0]["content"]


def test_build_messages_marks_unavailable_context():
    context = [
        RelatedCodeContext(
            file_path="a.py", content=None, available=False, source_ref=REF
        )
    ]
    messages = analyzer.build_messages(_structured(), context)
    assert "上下文不可用" in messages[1]["content"]


def test_build_messages_has_no_secret(monkeypatch):
    monkeypatch.setattr(settings, "llm_api_key", "SECRETXYZ")
    messages = analyzer.build_messages(_structured(), [])
    assert "SECRETXYZ" not in messages[0]["content"] + messages[1]["content"]


# ---------- parse_findings ----------
def test_parse_four_categories():
    items = [
        _finding_dict(category="functional"),
        _finding_dict(category="security"),
        _finding_dict(category="regression"),
        _finding_dict(category="test-coverage"),
    ]
    findings = analyzer.parse_findings(
        json.dumps({"findings": items}), _structured()
    )
    assert [f.category.value for f in findings] == [
        "functional",
        "security",
        "regression",
        "test-coverage",
    ]
    for finding in findings:
        assert finding.trigger and finding.impact
        assert finding.suggestion and finding.evidence


def test_parse_fenced_and_top_level_array():
    raw = "```json\n" + json.dumps([_finding_dict()]) + "\n```"
    assert len(analyzer.parse_findings(raw, _structured())) == 1


def test_parse_drops_invalid_entries():
    items = [
        _finding_dict(),
        _finding_dict(severity="critical"),
        _finding_dict(evidence=""),
        _finding_dict(file="other.py"),
        _finding_dict(line=99),
        {"severity": "high"},
    ]
    findings = analyzer.parse_findings(
        json.dumps({"findings": items}), _structured()
    )
    assert len(findings) == 1


def test_parse_invalid_output_raises():
    with pytest.raises(analyzer.AnalysisError) as exc:
        analyzer.parse_findings("not json", _structured())
    assert exc.value.kind == AnalysisErrorKind.invalid_output


def test_parse_deterministic():
    raw = json.dumps(
        {"findings": [_finding_dict(), _finding_dict(category="functional")]}
    )
    first = analyzer.parse_findings(raw, _structured())
    second = analyzer.parse_findings(raw, _structured())
    assert [f.model_dump() for f in first] == [f.model_dump() for f in second]


# ---------- call_llm ----------
def test_call_llm_ok(monkeypatch):
    _set_cfg(monkeypatch)
    captured = {}

    def handler(request):
        captured["auth"] = request.headers.get("Authorization")
        captured["url"] = str(request.url)
        return httpx.Response(200, json={"choices": [{"message": {"content": "hi"}}]})

    out = analyzer.call_llm([{"role": "user", "content": "q"}], client=_client(handler))
    assert out == "hi"
    assert captured["auth"] == "Bearer k"
    assert captured["url"].endswith("/chat/completions")


def test_call_llm_not_configured(monkeypatch):
    _set_cfg(monkeypatch, key="")

    def handler(_request):
        raise AssertionError("不应发起请求")

    with pytest.raises(analyzer.AnalysisError) as exc:
        analyzer.call_llm([{"role": "user", "content": "q"}], client=_client(handler))
    assert exc.value.kind == AnalysisErrorKind.not_configured


def test_call_llm_non_https_rejected(monkeypatch):
    _set_cfg(monkeypatch, base="http://llm.example/v1")
    handler = lambda _r: httpx.Response(200, json={})  # noqa: E731
    with pytest.raises(analyzer.AnalysisError) as exc:
        analyzer.call_llm([{"role": "user", "content": "q"}], client=_client(handler))
    assert exc.value.kind == AnalysisErrorKind.not_configured


def test_call_llm_timeout(monkeypatch):
    _set_cfg(monkeypatch)

    def handler(_request):
        raise httpx.TimeoutException("boom")

    with pytest.raises(analyzer.AnalysisError) as exc:
        analyzer.call_llm([{"role": "user", "content": "q"}], client=_client(handler))
    assert exc.value.kind == AnalysisErrorKind.timeout


def test_call_llm_network(monkeypatch):
    _set_cfg(monkeypatch)

    def handler(_request):
        raise httpx.ConnectError("no")

    with pytest.raises(analyzer.AnalysisError) as exc:
        analyzer.call_llm([{"role": "user", "content": "q"}], client=_client(handler))
    assert exc.value.kind == AnalysisErrorKind.network


@pytest.mark.parametrize("status", [401, 403, 429, 500])
def test_call_llm_upstream_error(monkeypatch, status):
    _set_cfg(monkeypatch)

    def handler(_request):
        return httpx.Response(status, json={"error": "x"})

    with pytest.raises(analyzer.AnalysisError) as exc:
        analyzer.call_llm([{"role": "user", "content": "q"}], client=_client(handler))
    assert exc.value.kind == AnalysisErrorKind.upstream_error


def test_call_llm_input_too_large(monkeypatch):
    _set_cfg(monkeypatch)

    def handler(_request):
        return httpx.Response(400, json={"error": {"code": "context_length_exceeded"}})

    with pytest.raises(analyzer.AnalysisError) as exc:
        analyzer.call_llm([{"role": "user", "content": "q"}], client=_client(handler))
    assert exc.value.kind == AnalysisErrorKind.input_too_large


def test_call_llm_invalid_response(monkeypatch):
    _set_cfg(monkeypatch)

    def handler(_request):
        return httpx.Response(200, json={"nope": 1})

    with pytest.raises(analyzer.AnalysisError) as exc:
        analyzer.call_llm([{"role": "user", "content": "q"}], client=_client(handler))
    assert exc.value.kind == AnalysisErrorKind.invalid_output