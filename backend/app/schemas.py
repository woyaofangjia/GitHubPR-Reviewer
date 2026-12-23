"""领域数据契约：审查请求/结果、Finding、PR 引用与结构化 diff。

Day 1 固化 Finding/ReviewResult；Day 2 增量新增 PR 引用、结构化 diff 与结构化
改动结果，遵循「只增不改」，保持既有字段语义不变。
"""
from enum import Enum

from pydantic import BaseModel, Field, model_validator


class Severity(str, Enum):
    """Finding 风险等级。"""

    high = "high"
    medium = "medium"
    low = "low"


class Category(str, Enum):
    """Finding 问题类别。"""

    functional = "functional"
    security = "security"
    regression = "regression"
    test_coverage = "test-coverage"


class ResultStatus(str, Enum):
    """审查结果三态，满足「有结果 / 无结果 / 失败」区分。"""

    has_findings = "has_findings"
    empty = "empty"
    failed = "failed"


class ChangeType(str, Enum):
    """文件级变更类型。"""

    added = "added"
    modified = "modified"
    deleted = "deleted"
    renamed = "renamed"


class LineChangeType(str, Enum):
    """改动行的类型。"""

    added = "added"
    removed = "removed"
    context = "context"


class ResultState(str, Enum):
    """结构化改动获取三态。"""

    fetched = "fetched"
    no_changes = "no_changes"
    failed = "failed"


class ErrorKind(str, Enum):
    """可分类的错误类型，用于映射 HTTP 状态与失败态。"""

    invalid_input = "invalid_input"
    pr_not_found = "pr_not_found"
    unauthorized = "unauthorized"
    forbidden = "forbidden"
    rate_limited = "rate_limited"
    timeout = "timeout"
    network = "network"
    parse_error = "parse_error"
    upstream_error = "upstream_error"
    invalid_signature = "invalid_signature"
    webhook_not_configured = "webhook_not_configured"
    payload_too_large = "payload_too_large"
    payload_invalid = "payload_invalid"
    comment_write_failed = "comment_write_failed"


class WebhookStatus(str, Enum):
    """Webhook 受理状态。"""

    accepted = "accepted"
    ignored = "ignored"


class WebhookAck(BaseModel):
    """Webhook 对外应答。"""

    status: WebhookStatus
    delivery_id: str = ""
    reason: str | None = None


class WebhookDecision(BaseModel):
    """内部事件判定结果（不对外直接序列化）。"""

    status: WebhookStatus
    pr_url: str | None = None
    reason: str | None = None


class AnalysisErrorKind(str, Enum):
    """分析失败分类，独立于 ErrorKind（只增不改）。"""

    not_configured = "not_configured"
    timeout = "timeout"
    upstream_error = "upstream_error"
    network = "network"
    invalid_output = "invalid_output"
    input_too_large = "input_too_large"
    retry_exhausted = "retry_exhausted"
    budget_exceeded = "budget_exceeded"


class Finding(BaseModel):
    """单条审查发现，九字段全部必填；evidence 强制以抑制误报（无证据不下结论）。"""

    severity: Severity
    category: Category
    file: str = Field(min_length=1, description="问题所在文件路径")
    line: int = Field(gt=0, description="问题所在行号，正整数")
    title: str = Field(min_length=1, description="一句话概括")
    trigger: str = Field(min_length=1, description="触发该问题的输入或条件")
    impact: str = Field(min_length=1, description="触发后造成的影响")
    suggestion: str = Field(min_length=1, description="修复建议")
    evidence: str = Field(min_length=1, description="支撑结论的上下文片段或调用链")


class ReviewResult(BaseModel):
    """审查结果：findings 可为空列表，status 区分三态。"""

    findings: list[Finding] = Field(default_factory=list)
    status: ResultStatus


class PRReference(BaseModel):
    """PR 引用：owner / repo / pull_number 三元组。"""

    owner: str = Field(min_length=1)
    repo: str = Field(min_length=1)
    pull_number: int = Field(gt=0)


class PrMetadata(BaseModel):
    """PR 元信息内部辅助模型（不对外暴露），承载上下文基线。"""

    base_sha: str
    head_sha: str
    changed_files: int = Field(ge=0)
    title: str


class DiffLine(BaseModel):
    """改动行：按类型携带旧/新行号（added 无旧行号、removed 无新行号）。"""

    change_type: LineChangeType
    content: str = ""
    old_line_no: int | None = Field(default=None, gt=0)
    new_line_no: int | None = Field(default=None, gt=0)


class DiffHunk(BaseModel):
    """改动块：旧/新起始行与行数，行列表。"""

    old_start: int = Field(ge=0)
    old_count: int = Field(ge=0)
    new_start: int = Field(ge=0)
    new_count: int = Field(ge=0)
    lines: list[DiffLine] = Field(default_factory=list)


class DiffFile(BaseModel):
    """文件级改动：路径、变更类型、改动块与增删统计。"""

    old_path: str | None = None
    new_path: str | None = None
    change_type: ChangeType
    hunks: list[DiffHunk] = Field(default_factory=list)
    additions: int = Field(default=0, ge=0)
    deletions: int = Field(default=0, ge=0)
    is_binary: bool = False


class StructuredDiff(BaseModel):
    """结构化改动：文件列表、文件数、整体增删与截断告警。"""

    files: list[DiffFile] = Field(default_factory=list)
    file_count: int = Field(default=0, ge=0)
    additions: int = Field(default=0, ge=0)
    deletions: int = Field(default=0, ge=0)
    warnings: list[str] = Field(default_factory=list)


class ContextGranularity(str, Enum):
    """上下文粒度：函数级或整文件降级。"""

    function = "function"
    file = "file"


class FunctionContext(BaseModel):
    """改动函数片段：名称、起止行与片段文本。"""

    name: str = Field(min_length=1)
    qualified_name: str | None = None
    start_line: int = Field(gt=0)
    end_line: int = Field(gt=0)
    content: str = Field(min_length=1)
    is_changed: bool
    source_ref: str | None = None

    @model_validator(mode="after")
    def _check_range(self) -> "FunctionContext":
        if self.start_line > self.end_line:
            raise ValueError("start_line 必须 <= end_line")
        return self


class CallSite(BaseModel):
    """直接调用点：所在文件、行号、被调函数名与片段。"""

    file_path: str = Field(min_length=1)
    line: int = Field(gt=0)
    callee: str = Field(min_length=1)
    snippet: str = Field(min_length=1)


class RelatedCodeContext(BaseModel):
    """改动文件的上下文；Day 4 起承载函数级上下文标注（只增不改）。"""

    file_path: str = Field(min_length=1)
    content: str | None = None
    available: bool
    source_ref: str | None = None
    granularity: ContextGranularity = ContextGranularity.file
    functions: list[FunctionContext] = Field(default_factory=list)
    call_sites: list[CallSite] = Field(default_factory=list)
    degraded: bool = False


class StructuredChangeResult(ReviewResult):
    """结构化改动结果：继承 ReviewResult 复用 findings/status，只增不改。"""

    structured_diff: StructuredDiff | None = None
    context: list[RelatedCodeContext] = Field(default_factory=list)
    result_state: ResultState
    error: str | None = None


class ReviewRequest(BaseModel):
    """审查请求：pr_url 与 diff 恰好提供其一（Day 2 补全互斥校验）。"""

    pr_url: str | None = None
    diff: str | None = None

    @model_validator(mode="after")
    def _require_exactly_one_source(self) -> "ReviewRequest":
        if (self.pr_url is not None) == (self.diff is not None):
            raise ValueError("pr_url 与 diff 须恰好提供其一")
        return self