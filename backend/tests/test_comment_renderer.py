from app.schemas import (
    Finding,
    ResultState,
    ResultStatus,
    StructuredChangeResult,
)
from app.services.comment_renderer import COMMENT_MAX_CHARS, render_comment


def _finding(**overrides) -> Finding:
    base = {
        "severity": "high",
        "category": "security",
        "file": "a.py",
        "line": 3,
        "title": "SQL 注入",
        "trigger": "用户输入拼接",
        "impact": "数据泄露",
        "suggestion": "参数化查询",
        "evidence": "cursor.execute(...)",
    }
    base.update(overrides)
    return Finding(**base)


def _result(findings, status=ResultStatus.has_findings):
    return StructuredChangeResult(
        findings=findings, status=status, result_state=ResultState.fetched
    )


def test_render_two_findings():
    findings = [
        _finding(),
        _finding(severity="low", category="test-coverage", line=7),
    ]
    body = render_comment(_result(findings))
    assert "发现 2 个问题" in body
    assert "high: 1" in body and "low: 1" in body
    assert "a.py:3" in body and "a.py:7" in body
    assert body.count("触发条件") == 2
    assert "自动生成" in body


def test_render_empty_state():
    body = render_comment(_result([], status=ResultStatus.empty))
    assert "未发现需要报告的问题" in body
    assert "自动生成" in body


def test_render_truncates():
    findings = [
        _finding(suggestion="x" * 2000, evidence="y" * 2000) for _ in range(60)
    ]
    body = render_comment(_result(findings))
    assert len(body) <= COMMENT_MAX_CHARS
    assert "评论已截断" in body


def test_render_no_secret_or_full_diff():
    body = render_comment(_result([_finding()]))
    assert "diff --git" not in body
    assert "GITHUB_TOKEN" not in body