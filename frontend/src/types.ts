// 与后端 schemas.py 对齐的跨端契约类型
export type Severity = "high" | "medium" | "low";

export type Category =
  | "functional"
  | "security"
  | "regression"
  | "test-coverage";

export type ResultStatus = "has_findings" | "empty" | "failed";

export type ResultState = "fetched" | "no_changes" | "failed";

export interface Finding {
  severity: Severity;
  category: Category;
  file: string;
  line: number;
  title: string;
  trigger: string;
  impact: string;
  suggestion: string;
  evidence: string;
}

export interface StructuredFileSummary {
  path: string;
  change_type: string;
  additions: number;
  deletions: number;
}

export interface StructuredDiffSummary {
  file_count: number;
  additions: number;
  deletions: number;
  files: StructuredFileSummary[];
  warnings: string[];
}

export interface ContextFileSummary {
  file_path: string;
  available: boolean;
  granularity: string;
  degraded: boolean;
}

export interface ContextSummary {
  files: ContextFileSummary[];
}

export interface ReviewScope {
  structured: StructuredDiffSummary | null;
  context: ContextSummary | null;
}

export interface ReviewResult {
  findings: Finding[];
  status: ResultStatus;
  result_state: ResultState | null;
  error?: string | null;
  warnings: string[];
  scope: ReviewScope;
}

export interface ReviewRequest {
  pr_url?: string | null;
  diff?: string | null;
}

// 结果页展示状态（不含加载态，加载态由输入页 submitting 表达）
export type ViewState = "has_findings" | "empty" | "failed" | "unavailable";

export type ReviewView =
  | {
      state: "has_findings";
      findings: Finding[];
      warnings: string[];
      scope: ReviewScope;
    }
  | { state: "empty"; reason?: string; warnings: string[]; scope: ReviewScope }
  | { state: "failed"; reason: string; warnings: string[]; scope: ReviewScope }
  | {
      state: "unavailable";
      reason: string;
      warnings: string[];
      scope: ReviewScope;
    };

// 提交结果：从类型上排除「网络失败却携带响应体」
export type SubmitOutcome =
  | { kind: "network_error" }
  | {
      kind: "response";
      status: number;
      payload: ReviewResult | null;
      message: string | null;
    };

export type SourceInput =
  | { kind: "pr_url"; value: string; suspicious: boolean }
  | { kind: "diff"; value: string }
  | { kind: "invalid"; message: string };