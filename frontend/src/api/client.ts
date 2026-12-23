import type { ReviewRequest, SubmitOutcome } from "../types";
import {
  parseReviewResult,
  readableFailureMessage,
} from "../review/reviewView";

const baseURL = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000";
const HEALTH_TIMEOUT_MS = 3000;
// 与后端 REVIEW_TOTAL_TIMEOUT 默认 240s 对齐，避免长审查在前端先报网络失败
const REVIEW_TIMEOUT_MS = 240000;

/**
 * 探测后端健康状态。
 * 3s 超时，超时/异常/非 2xx 一律视为不可达（返回 false），不抛错。
 */
export async function checkHealth(): Promise<boolean> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), HEALTH_TIMEOUT_MS);
  try {
    const response = await fetch(`${baseURL}/health`, {
      signal: controller.signal,
    });
    return response.ok;
  } catch {
    return false;
  } finally {
    clearTimeout(timer);
  }
}

/**
 * 提交审查请求，区分「网络层失败」与「取得响应」两种结果形态。
 * 不抛业务异常，视图状态由 resolveReviewView 统一判定。
 */
export async function submitReview(
  request: ReviewRequest
): Promise<SubmitOutcome> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), REVIEW_TIMEOUT_MS);
  try {
    const response = await fetch(`${baseURL}/api/reviews`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(request),
      signal: controller.signal,
    });
    const text = await response.text();
    let body: unknown = null;
    if (text.length > 0) {
      try {
        body = JSON.parse(text);
      } catch {
        body = null;
      }
    }
    return {
      kind: "response",
      status: response.status,
      payload: parseReviewResult(body),
      message: readableFailureMessage(body),
    };
  } catch {
    return { kind: "network_error" };
  } finally {
    clearTimeout(timer);
  }
}