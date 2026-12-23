# Agent Card — GitHub PR Review Agent（定稿）

> 状态：定稿（对应当前实现：Day 1–9 已完成能力，D10 自检与真实 PR 验证结论见根 [README.md](../README.md) §8）。详细机制与配置见根 [README.md](../README.md)，可复现案例见 [examples/README.md](../examples/README.md)。

## 1. 输入输出规范

**输入（两条路径）**
- 手动：`POST /api/reviews`，请求体 `{"pr_url": string}` 或 `{"diff": string}`，恰好其一（否则 422）。
- 实时：`POST /api/webhook/github`，GitHub `pull_request` 的 `opened`/`synchronize` 事件。

**输出（`StructuredChangeResult`）**：`findings`、`status`（`has_findings|empty|failed`）、`result_state`（`fetched|no_changes|failed`）、`structured_diff`、`context`、`error`。

**Finding 九字段**

| 字段 | 类型 | 约束 |
|---|---|---|
| `severity` | `high\|medium\|low` | 枚举 |
| `category` | `functional\|security\|regression\|test-coverage` | 枚举 |
| `file` | string | 非空 |
| `line` | int | 正整数，落在改动 hunk 新侧区间 |
| `title` | string | 非空 |
| `trigger` | string | 非空 |
| `impact` | string | 非空 |
| `suggestion` | string | 非空 |
| `evidence` | string | 非空（无证据不下结论） |

## 2. 使用示例

> 以下片段为**示意**，实际以运行结果为准；不含真实凭据或真实签名摘要。

```bash
# diff 提交（推荐）
curl -s -X POST http://localhost:8000/api/reviews \
  -H "Content-Type: application/json" \
  --data-binary @examples/case1_sql_injection/input.json

# PR URL 提交（需 GITHUB_TOKEN 且为公开仓库）
curl -s -X POST http://localhost:8000/api/reviews \
  -H "Content-Type: application/json" \
  -d '{"pr_url":"https://github.com/owner/repo/pull/1"}'
```

```text
# Webhook 投递前置（示意）：
POST /api/webhook/github
头：X-GitHub-Event: pull_request
    X-GitHub-Delivery: <delivery-id>
    X-Hub-Signature-256: sha256=<64位十六进制>
应答：202 {"status":"accepted"|"ignored","delivery_id":"...","reason":null|"..."}
```

## 3. 依赖与配置

**运行依赖**：Python 3.11（后端）、Node 22（前端构建/预览）、Docker + Docker Compose。

**变量摘要**（完整表与生效范围见 README §4；敏感三项仅经环境变量注入）

| 变量 | 默认值 | 必填性 | 说明 |
|---|---|---|---|
| `LLM_BASE_URL` | 空 | 必填（分析可用） | 须 `https://` |
| `LLM_API_KEY` | 空 | 必填（分析可用） | 敏感 |
| `LLM_MODEL` | 空 | 必填（分析可用） | 模型名 |
| `LLM_TIMEOUT` | 90 | 可选 | 单次超时（秒） |
| `GITHUB_TOKEN` | 空 | 可选 | 评论写回；缺失则跳过评论 |
| `GITHUB_WEBHOOK_SECRET` | 空 | 条件必填 | 缺失时 Webhook 503 |
| `REVIEW_TOTAL_TIMEOUT` | 240 | 可选 | 端到端预算（秒） |
| `COST_CONTROL_ENABLED` | true | 可选 | 成本控制开关 |

其余可靠性/成本/端口变量见 README §4。

## 4. 支持范围

**当前支持**：手动 diff/PR URL 审查、Webhook 实时审查与评论回写、四类问题结构化 Finding、函数级上下文增强、有界重试、Webhook 幂等、大 diff 分段/裁剪/截断、调用与 token 预算、`review_run` 运行记录、React 前端输入/结果页（结果页展示审查范围文件清单/增删统计、上下文覆盖与降级、`warnings` 与失败原因）。

**案例现状**：`case1_sql_injection` `verified` / `case2_pagination_offbyone` `verified` / `case3_status_contract_change` `verified` / `case4_multi_file_export` `verified`（多文件多 Finding 案例，`glm-4.7-flash` 实测 4 条 Finding 覆盖 2 个文件；详见 [examples/README.md](../examples/README.md)）。

**已知限制**（与 README §6 一致，摘要）
- L1 幂等仅进程内 TTL，重启丢失、不跨实例。
- L2 免费模型语义波动（`glm-4-flash`/`glm-4-flash-250414` 等曾出现 `invalid_output`、行号/类别偏移）。
- L3 结果页展示文件清单/增删统计/上下文覆盖与告警，不渲染逐 hunk 明细与上下文全文。
- L5 后台任务进程内执行，重启丢失。
- L6 `GITHUB_TOKEN` 缺失跳过评论。
- L7 评论写入失败不重试。
- L8 token 为估算口径，非精确计费。
- L9 不做调用方鉴权、CORS 放开。
- L10 compose 未透传 4 项变量。

> 原 L4（失败详情仅在输入页）、L11（前端超时）、L12（`/docs` 文案滞后）已在 D10 修复移除；编号保持不变以便追溯。

**暂不支持**：多实例幂等、精确计费、调用方鉴权、分布式限流。

## 5. 一键启动

```bash
cp .env.example .env      # 填 LLM_BASE_URL(https) / LLM_API_KEY / LLM_MODEL
docker-compose up --build
```

前端 `http://localhost:5173`，健康 `http://localhost:8000/health`，接口文档 `http://localhost:8000/docs`。