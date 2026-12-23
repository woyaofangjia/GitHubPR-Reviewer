"""PR 审查评论渲染（纯函数、无网络、确定性）。"""
from app.schemas import Finding, Severity, StructuredChangeResult

# GitHub 评论长度上限
COMMENT_MAX_CHARS = 65536

_TITLE = "## GitHub PR Review Agent 审查结果"
_FOOTER = "\n\n---\n由 GitHub PR Review Agent 自动生成。"
_EMPTY = "本次改动未发现需要报告的问题。"
_TRUNCATED = "\n\n…（评论已截断，仅显示部分问题）"


def _summary(findings: list[Finding]) -> str:
    counts = {Severity.high: 0, Severity.medium: 0, Severity.low: 0}
    for finding in findings:
        counts[finding.severity] += 1
    return (
        f"发现 {len(findings)} 个问题"
        f"（high: {counts[Severity.high]}, medium: {counts[Severity.medium]}, "
        f"low: {counts[Severity.low]}）"
    )


def _render_finding(index: int, finding: Finding) -> str:
    evidence = finding.evidence
    if len(evidence) > 500:
        evidence = evidence[:500] + "…（证据已截断）"
    return (
        f"### {index}. [{finding.severity.value}] {finding.title}\n"
        f"- 类别：{finding.category.value}\n"
        f"- 位置：{finding.file}:{finding.line}\n"
        f"- 触发条件：{finding.trigger}\n"
        f"- 影响：{finding.impact}\n"
        f"- 修复建议：{finding.suggestion}\n"
        f"- 证据：{evidence}"
    )


def render_comment(result: StructuredChangeResult) -> str:
    """把审查结果渲染为 Markdown 评论正文，长度不超过上限。"""
    findings = result.findings
    if not findings:
        return f"{_TITLE}\n\n{_EMPTY}{_FOOTER}"[:COMMENT_MAX_CHARS]

    body = "\n\n".join(
        [_TITLE, _summary(findings)]
        + [_render_finding(i, f) for i, f in enumerate(findings, start=1)]
    ) + _FOOTER
    if len(body) <= COMMENT_MAX_CHARS:
        return body

    # 超限：按条目边界截断，优先保留摘要与尽可能多的完整条目
    truncated = f"{_TITLE}\n\n{_summary(findings)}"
    for index, finding in enumerate(findings, start=1):
        candidate = f"{truncated}\n\n{_render_finding(index, finding)}"
        if len(candidate) + len(_TRUNCATED) + len(_FOOTER) > COMMENT_MAX_CHARS:
            break
        truncated = candidate
    full = truncated + _TRUNCATED + _FOOTER
    return full[:COMMENT_MAX_CHARS]