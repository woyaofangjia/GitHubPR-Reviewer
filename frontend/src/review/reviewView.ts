import type {
  ContextFileSummary,
  ContextSummary,
  Finding,
  ResultState,
  ReviewResult,
  ReviewScope,
  ReviewView,
  StructuredDiffSummary,
  StructuredFileSummary,
  SubmitOutcome,
} from "../types";

const STATUS_SET = new Set(["has_findings", "empty", "failed"]);
const RESULT_STATE_SET = new Set(["fetched", "no_changes", "failed"]);
const VIEW_STATE_SET = new Set([
  "has_findings",
  "empty",
  "failed",
  "unavailable",
]);

const GENERIC_FAILURE = "审查失败，请稍后重试";

/** 从失败响应体提取可读原因：error → detail(string) → detail[0].msg → null。 */
export function readableFailureMessage(body: unknown): string | null {
  if (typeof body !== "object" || body === null) {
    return null;
  }
  const record = body as Record<string, unknown>;
  if (typeof record.error === "string" && record.error.length > 0) {
    return record.error;
  }
  if (typeof record.detail === "string" && record.detail.length > 0) {
    return record.detail;
  }
  if (Array.isArray(record.detail) && record.detail.length > 0) {
    const first = record.detail[0];
    if (typeof first === "object" && first !== null) {
      const msg = (first as Record<string, unknown>).msg;
      if (typeof msg === "string" && msg.length > 0) {
        return msg;
      }
    }
  }
  return null;
}

/** 把 unknown 响应体收窄为契约类型；结构不符返回 null。 */
export function parseReviewResult(payload: unknown): ReviewResult | null {
  if (typeof payload !== "object" || payload === null) {
    return null;
  }
  const record = payload as Record<string, unknown>;
  if (!Array.isArray(record.findings)) {
    return null;
  }
  if (typeof record.status !== "string" || !STATUS_SET.has(record.status)) {
    return null;
  }
  const rawState = record.result_state;
  const resultState: ResultState | null =
    typeof rawState === "string" && RESULT_STATE_SET.has(rawState)
      ? (rawState as ResultState)
      : null;
  const structured = parseStructuredDiff(record.structured_diff);
  return {
    findings: record.findings as Finding[],
    status: record.status as ReviewResult["status"],
    result_state: resultState,
    error: typeof record.error === "string" ? record.error : null,
    warnings: structured?.warnings ?? [],
    scope: {
      structured,
      context: parseContext(record.context),
    },
  };
}

/** 从 structured_diff 提取文件级摘要与告警；字段缺失或类型不符时返回 null。 */
function parseStructuredDiff(value: unknown): StructuredDiffSummary | null {
  if (typeof value !== "object" || value === null) {
    return null;
  }
  const record = value as Record<string, unknown>;
  const files: StructuredFileSummary[] = Array.isArray(record.files)
    ? record.files.flatMap((item) => {
        if (typeof item !== "object" || item === null) {
          return [];
        }
        const file = item as Record<string, unknown>;
        const path =
          typeof file.new_path === "string" && file.new_path.length > 0
            ? file.new_path
            : typeof file.old_path === "string" && file.old_path.length > 0
              ? file.old_path
              : "";
        if (path.length === 0) {
          return [];
        }
        return [
          {
            path,
            change_type:
              typeof file.change_type === "string"
                ? file.change_type
                : "modified",
            additions: typeof file.additions === "number" ? file.additions : 0,
            deletions: typeof file.deletions === "number" ? file.deletions : 0,
          },
        ];
      })
    : [];
  const warnings = Array.isArray(record.warnings)
    ? record.warnings.filter((item): item is string => typeof item === "string")
    : [];
  return {
    file_count:
      typeof record.file_count === "number" ? record.file_count : files.length,
    additions: typeof record.additions === "number" ? record.additions : 0,
    deletions: typeof record.deletions === "number" ? record.deletions : 0,
    files,
    warnings,
  };
}

/** 从 context 提取文件级上下文摘要；字段缺失或类型不符时返回 null。 */
function parseContext(value: unknown): ContextSummary | null {
  if (!Array.isArray(value)) {
    return null;
  }
  const files: ContextFileSummary[] = value.flatMap((item) => {
    if (typeof item !== "object" || item === null) {
      return [];
    }
    const entry = item as Record<string, unknown>;
    if (typeof entry.file_path !== "string" || entry.file_path.length === 0) {
      return [];
    }
    return [
      {
        file_path: entry.file_path,
        available: entry.available === true,
        granularity:
          typeof entry.granularity === "string" ? entry.granularity : "file",
        degraded: entry.degraded === true,
      },
    ];
  });
  return { files };
}

const EMPTY_SCOPE: ReviewScope = { structured: null, context: null };

/** 五态判定的唯一入口，严格按判定顺序返回。 */
export function resolveReviewView(outcome: SubmitOutcome): ReviewView {
  if (outcome.kind === "network_error") {
    return {
      state: "unavailable",
      reason: "服务不可用：无法连接后端，请确认服务已启动",
      warnings: [],
      scope: EMPTY_SCOPE,
    };
  }
  if (outcome.status < 200 || outcome.status >= 300) {
    return {
      state: "failed",
      reason: outcome.message ?? GENERIC_FAILURE,
      warnings: [],
      scope: EMPTY_SCOPE,
    };
  }
  const payload = outcome.payload;
  if (payload === null) {
    return {
      state: "failed",
      reason: outcome.message ?? GENERIC_FAILURE,
      warnings: [],
      scope: EMPTY_SCOPE,
    };
  }
  if (payload.status === "failed" || payload.result_state === "failed") {
    return {
      state: "failed",
      reason: payload.error ?? outcome.message ?? GENERIC_FAILURE,
      warnings: payload.warnings,
      scope: payload.scope,
    };
  }
  if (payload.findings.length > 0) {
    return {
      state: "has_findings",
      findings: payload.findings,
      warnings: payload.warnings,
      scope: payload.scope,
    };
  }
  const reason =
    payload.status === "has_findings"
      ? "数据异常：标记有结果但未返回条目"
      : undefined;
  return { state: "empty", reason, warnings: payload.warnings, scope: payload.scope };
}

/** 结果页从路由 state 读取并校验视图状态。 */
export function parseReviewView(value: unknown): ReviewView | null {
  if (typeof value !== "object" || value === null) {
    return null;
  }
  const record = value as Record<string, unknown>;
  if (typeof record.state !== "string" || !VIEW_STATE_SET.has(record.state)) {
    return null;
  }
  const warnings = Array.isArray(record.warnings)
    ? record.warnings.filter((item): item is string => typeof item === "string")
    : [];
  const scope = parseScope(record.scope);
  if (record.state === "has_findings") {
    if (!Array.isArray(record.findings)) {
      return null;
    }
    return {
      state: "has_findings",
      findings: record.findings as Finding[],
      warnings,
      scope,
    };
  }
  const reason =
    typeof record.reason === "string" ? record.reason : undefined;
  if (record.state === "empty") {
    return { state: "empty", reason, warnings, scope };
  }
  if (record.state === "failed") {
    return { state: "failed", reason: reason ?? GENERIC_FAILURE, warnings, scope };
  }
  return {
    state: "unavailable",
    reason: reason ?? "服务不可用：无法连接后端，请确认服务已启动",
    warnings,
    scope,
  };
}

function parseScope(value: unknown): ReviewScope {
  if (typeof value !== "object" || value === null) {
    return EMPTY_SCOPE;
  }
  const record = value as Record<string, unknown>;
  const context = record.context;
  const contextFiles =
    typeof context === "object" && context !== null
      ? (context as Record<string, unknown>).files
      : null;
  return {
    structured: parseStructuredDiff(record.structured),
    context: parseContext(contextFiles),
  };
}