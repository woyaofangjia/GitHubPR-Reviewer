import type { ReviewRequest, SourceInput } from "../types";

// 标准 GitHub PR 地址形态：https://github.com/{owner}/{repo}/pull/{number}
const PR_URL_RE = /^https:\/\/github\.com\/[^/]+\/[^/]+\/pull\/\d+$/;

export type ValidSource = Exclude<SourceInput, { kind: "invalid" }>;

/**
 * 二选一硬校验 + PR 形态软提示。
 * PR 形态可疑仅置 suspicious，不阻止提交（判定权交后端）。
 */
export function validateSource(prUrl: string, diffText: string): SourceInput {
  const trimmedUrl = prUrl.trim();
  const hasUrl = trimmedUrl.length > 0;
  const hasDiff = diffText.trim().length > 0;

  if (!hasUrl && !hasDiff) {
    return { kind: "invalid", message: "请填写 PR URL 或粘贴 diff（二选一）" };
  }
  if (hasUrl && hasDiff) {
    return { kind: "invalid", message: "只需提供其中一种（PR URL 或 diff）" };
  }
  if (hasUrl) {
    return {
      kind: "pr_url",
      value: trimmedUrl,
      suspicious: !PR_URL_RE.test(trimmedUrl),
    };
  }
  // diff 原值原样返回，不做换行归一或语法解析
  return { kind: "diff", value: diffText };
}

/** 只填与来源一致的一个字段，另一字段不出现。 */
export function buildReviewRequest(source: ValidSource): ReviewRequest {
  if (source.kind === "pr_url") {
    return { pr_url: source.value };
  }
  return { diff: source.value };
}