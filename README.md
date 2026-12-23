# GitHub PR Review Agent

一个基于 GitHub 与 LLM 的 Pull Request 自动审查服务：接收 PR 改动（粘贴 diff 或 PR URL，或经 Webhook 实时触发），调用 OpenAI 兼容的大模型进行结构化分析，产出「功能缺陷 / 安全漏洞 / 回归风险 / 测试覆盖」四类结构化 Finding，并在实时路径把结果回写为 PR 评论。

> 导航：[1 总览](#1-项目总览与架构) · [2 快速开始](#2-快速开始) · [3 API 契约](#3-api-契约) · [4 配置](#4-环境变量与配置) · [5 可靠性与成本](#5-可靠性与成本控制) · [6 已知限制](#6-已知限制) · [7 案例现状](#7-案例现状) · [8 测试与校验](#8-测试与校验) · [9 遗留与后续](#9-遗留与后续)
>
> 相关：[Agent Card](docs/AGENT_CARD.md) · [可复现案例](examples/README.md) · [开发计划](docs/PLAN.md) · [后端测试](backend/tests/)

## 1. 项目总览与架构

- **两条入口**：`POST /api/reviews`（手动，`pr_url` 或 `diff` 二选一）与 `POST /api/webhook/github`（实时，GitHub `pull_request` 的 `opened`/`synchronize`）。
- **两个下游**：GitHub REST（读取 PR diff 与文件上下文、写评论）与 LLM 兼容服务（OpenAI 兼容接口，环境变量切换厂商）。
- **分层与依赖方向**：`api → core → services`，`schemas` 全层引用。

```
backend/app/
  api/        # reviews.py / webhook.py（路由与错误映射入口）
  core/       # pipeline / diff_parser / context_enricher / input_plan / idempotency / webhook / run_record / webhook_security
  services/   # analyzer / github / retry / budget / comment_renderer
  schemas.py  # 数据契约（Finding 九字段、三态、请求/响应模型）
  config.py   # 环境变量集中读取
frontend/src/ # React + Vite：输入页 / 结果页 / FindingCard
examples/     # 3 个可复现案例（input.diff/input.json/expected.md/actual.md）
docs/         # PLAN.md、AGENT_CARD.md
docker-compose.yml  .env.example
```

**读者阅读路径**

| 读者 | 建议路径 |
|---|---|
| 首次使用者 | §2 快速开始 → §7 案例现状 |
| 评测/审阅者 | §3 API 契约 → §4 配置 → §6 已知限制 → §7 案例 → [Agent Card](docs/AGENT_CARD.md) |
| 运维/部署者 | §4 配置（生效范围列）→ §5 上界 → §6 L1/L5/L9/L10 |
| 维护者 | §1 架构 → §8 测试 → [PLAN](docs/PLAN.md) |

## 2. 快速开始

**前置**：Docker 与 Docker Compose 可用；准备 LLM 三项变量（`LLM_BASE_URL` 须以 `https://` 开头、`LLM_API_KEY`、`LLM_MODEL`）。复现案例只用 diff 源，**不需要** GitHub 变量，无需编辑 `docker-compose.yml`。

```bash
# 1) 准备配置（仅填三项 LLM 变量）
cp .env.example .env

# 2) 一键启动（前端等待后端健康探针通过后启动）
docker-compose up --build
```

启动后：

- 前端：`http://localhost:5173`
- 健康检查：`http://localhost:8000/health`
- 接口文档：`http://localhost:8000/docs`
- 演示视频：[demo/github-pr-reviewer-demo.mp4](demo/github-pr-reviewer-demo.mp4)（约 55 s，含输入 → 审查 → 结果页审查范围与发现卡片完整流程）

说明：`BACKEND_PORT`/`FRONTEND_PORT` 可覆盖端口；改端口后需同步 `VITE_API_BASE_URL` 并重新构建（`docker-compose up --build`，该变量在构建期注入前端产物）。`GET /health` 返回 `{"status":"ok"}` 仅代表**进程就绪**，不探测 LLM、GitHub 与 Webhook secret（即使必填项缺失也返回 200）。

停止与重建：`docker-compose down`；彻底清理镜像 `docker-compose down --rmi local`。服务不持久化状态，重建不影响数据。

**可选原生运行**：后端 `cd backend && pip install -r requirements.txt && uvicorn app.main:app --port 8000`；前端 `cd frontend && npm install && npm run build && npm run preview`。原生运行需本机 Python 3.11+/Node 22，变量只对本地进程生效（容器注入不适用）。

**排查**

| 现象 | 原因 | 处理 |
|---|---|---|
| 提交返回 200 但 `status=failed` | LLM 三变量缺失或占位 | 补齐 `LLM_*`（属「配置缺失」，不计案例失败） |
| 端口占用 | 8000/5173 被占 | 改 `BACKEND_PORT`/`FRONTEND_PORT` 并同步 `VITE_API_BASE_URL` |
| 前端能开但提交失败 | 后端未就绪或地址错 | 先查 `/health`，再查 `VITE_API_BASE_URL` |
| 构建失败 | 依赖源/网络（基础镜像 pip/npm 走镜像源） | 检查网络或重试构建 |

## 3. API 契约

| 端点 | 方法/路径 | 请求 | 成功 | 失败 |
|---|---|---|---|---|
| 健康检查 | `GET /health` | 无 | 200 `{"status":"ok"}` | —（不探测下游） |
| 手动审查 | `POST /api/reviews` | `{"pr_url": string}` 或 `{"diff": string}`，恰好其一 | 200 `{findings,status,result_state,structured_diff,context,error}` | 422/404/401/403/429/502/504 |
| Webhook | `POST /api/webhook/github` | 原始体 ≤1 MB；头 `X-Hub-Signature-256`、`X-GitHub-Delivery`、`X-GitHub-Event` | 202 `{status:"accepted"\|"ignored", delivery_id, reason}` | 401/503/413/422 |

- `/api/reviews` 的 `pr_url` 与 `diff` **同时提供或同时缺失均返回 422**；无其他查询参数或鉴权头。
- 响应六字段：`findings`、`status`、`result_state`、`structured_diff`、`context`、`error`。
- `status ∈ {has_findings, empty, failed}`；`result_state ∈ {fetched, no_changes, failed}`。二者含义不同：**`status=failed` 可能仍是 `result_state=fetched`**（取数成功但分析失败，HTTP 200）。
- 三种失败形态：① HTTP 4xx/5xx 结构化失败体（`result_state=failed`、`structured_diff=null`、`error` 可读）；② HTTP 200 + `status=failed`（分析失败）；③ Webhook 简单 `{"detail": string}` 拒绝体（不回显签名/密钥）。
- 结果页展示 `structured_diff` 的文件清单/增删统计/`warnings`（截断/降级/失败告警）与 `context` 的文件覆盖、粒度、降级标记；逐 hunk 明细与上下文全文仍为调试/取证字段，需从 HTTP 响应读取；diff 源下 `context` 恒为 `[]`。

**Finding 九字段**

| 字段 | 类型 | 约束 | 说明 |
|---|---|---|---|
| `severity` | `high\|medium\|low` | 枚举 | 风险等级 |
| `category` | `functional\|security\|regression\|test-coverage` | 枚举 | 问题类别 |
| `file` | string | 非空 | 问题文件 |
| `line` | int | 正整数 | 行号、落在改动 hunk 新侧区间内 |
| `title` | string | 非空 | 一句话概括 |
| `trigger` | string | 非空 | 触发条件 |
| `impact` | string | 非空 | 影响 |
| `suggestion` | string | 非空 | 修复建议 |
| `evidence` | string | 非空 | 证据片段（无证据不下结论） |

**状态码映射**：`invalid_input`/`parse_error`/`payload_invalid`→422；`pr_not_found`→404；`unauthorized`/`invalid_signature`→401；`forbidden`→403；`rate_limited`→429；`timeout`→504；`network`/`upstream_error`→502；`webhook_not_configured`→503；`payload_too_large`→413。未命中映射时审查侧回落 502、Webhook 侧回落 500。

**Webhook 判定顺序**：请求体大小(1 MB)→secret 是否配置(503)→签名(401)→事件判定→幂等占用→后台任务→202。`ignored` 的 `reason` 仅四个取值：`missing_event_type`、`unsupported_event`、`unsupported_action`、`duplicate_delivery`；缺 `X-GitHub-Delivery` 时照常受理但放弃去重。

```bash
# ① 用案例 diff 提交（推荐：--data-binary 提交原始 JSON）
curl -s -X POST http://localhost:8000/api/reviews \
  -H "Content-Type: application/json" \
  --data-binary @examples/case1_sql_injection/input.json

# ② 用 PR URL 提交（需已配置 GITHUB_TOKEN 且为公开仓库）
curl -s -X POST http://localhost:8000/api/reviews \
  -H "Content-Type: application/json" \
  -d '{"pr_url":"https://github.com/owner/repo/pull/1"}'

# ③ Webhook 投递（示意：secret 与 sha256 摘要均为虚构，非真实值）
curl -s -X POST http://localhost:8000/api/webhook/github \
  -H "X-GitHub-Event: pull_request" \
  -H "X-GitHub-Delivery: demo-delivery-1" \
  -H "X-Hub-Signature-256: sha256=<64位十六进制>" \
  -H "Content-Type: application/json" \
  --data-binary @payload.json
```

## 4. 环境变量与配置

> 默认值以 `backend/app/config.py` 与 `docker-compose.yml` 为准。**生效范围**：「容器内生效」= 经 compose 注入；「仅本地直跑生效」= 未在 compose 透传，容器内恒为代码默认值。

| 变量 | 默认值 | 单位 | 必填性 | 敏感 | 生效范围 | 作用摘要 |
|---|---|---|---|---|---|---|
| `LLM_BASE_URL` | 空 | — | 必填（分析可用） | 否 | 容器内生效 | OpenAI 兼容接口基址，须 `https://` |
| `LLM_API_KEY` | 空 | — | 必填（分析可用） | 是 | 容器内生效 | LLM 密钥 |
| `LLM_MODEL` | 空 | — | 必填（分析可用） | 否 | 容器内生效 | 模型名 |
| `LLM_TIMEOUT` | 90 | 秒 | 可选 | 否 | 容器内生效 | 单次 LLM 调用超时 |
| `GITHUB_TOKEN` | 空 | — | 可选 | 是 | 容器内生效 | 评论写回与私有仓库读取；缺失则跳过评论 |
| `GITHUB_WEBHOOK_SECRET` | 空 | — | 条件必填（实时路径） | 是 | 容器内生效 | 缺失时 Webhook 一律 503 |
| `GITHUB_API_BASE_URL` | `https://api.github.com` | — | 可选 | 否 | 仅本地直跑生效 | GitHub API 基址 |
| `GITHUB_CONNECT_TIMEOUT` | 5 | 秒 | 可选 | 否 | 仅本地直跑生效 | GitHub 连接超时 |
| `GITHUB_READ_TIMEOUT` | 15 | 秒 | 可选 | 否 | 仅本地直跑生效 | GitHub 读取超时 |
| `MAX_CONTEXT_FILES` | 50 | 个 | 可选 | 否 | 仅本地直跑生效 | 单请求上下文文件上限 |
| `CONTEXT_ENHANCE_ENABLED` | true | — | 可选（`false` 关闭） | 否 | 容器内生效 | 函数级上下文增强开关 |
| `CONTEXT_MAX_CHARS` | 8000 | 字符 | 可选 | 否 | 容器内生效 | 单文件上下文字符上限 |
| `CONTEXT_MAX_FUNCTIONS` | 10 | 个 | 可选 | 否 | 容器内生效 | 单文件改动函数上限 |
| `LLM_MAX_RETRIES` | 2 | 次 | 可选 | 否 | 容器内生效 | LLM 瞬态失败重试次数 |
| `RETRY_BASE_DELAY_SECONDS` | 1.0 | 秒 | 可选 | 否 | 容器内生效 | 退避基数 |
| `RETRY_MAX_DELAY_SECONDS` | 8.0 | 秒 | 可选 | 否 | 容器内生效 | 单次退避封顶 |
| `LLM_TOTAL_TIMEOUT` | 180 | 秒 | 可选 | 否 | 容器内生效 | LLM 累计耗时预算 |
| `REVIEW_TOTAL_TIMEOUT` | 240 | 秒 | 可选 | 否 | 容器内生效 | 端到端耗时预算 |
| `WEBHOOK_IDEMPOTENCY_TTL_SECONDS` | 600 | 秒 | 可选 | 否 | 容器内生效 | 幂等窗口 |
| `IDEMPOTENCY_MAX_ENTRIES` | 2048 | 条 | 可选 | 否 | 容器内生效 | 幂等记录容量 |
| `GITHUB_MAX_RETRIES` | 2 | 次 | 可选 | 否 | 容器内生效 | GitHub 读重试次数（写不重试） |
| `MAX_LLM_CALLS_PER_REVIEW` | 10 | 次 | 可选 | 否 | 容器内生效 | 单次审查 LLM 调用上限 |
| `MAX_DIFF_LINES` | 3000 | 行 | 可选 | 否 | 容器内生效 | diff 行数红线 |
| `MAX_DIFF_BYTES` | 524288 | 字节（512 KB） | 可选 | 否 | 容器内生效 | diff 字节红线 |
| `MAX_SEGMENT_LINES` | 600 | 行 | 可选 | 否 | 容器内生效 | 单段行数上限 |
| `MAX_DIFF_SEGMENTS` | 8 | 段 | 可选 | 否 | 容器内生效 | 分段数上限 |
| `MAX_PROMPT_TOKENS` | 24000 | token（估算） | 可选 | 否 | 容器内生效 | 单次输入 token 上限 |
| `MAX_OUTPUT_TOKENS` | 4096 | token（估算） | 可选 | 否 | 容器内生效 | 单次输出 token 上限 |
| `MAX_TOTAL_TOKENS_PER_REVIEW` | 200000 | token（估算） | 可选 | 否 | 容器内生效 | 单次审查总 token 预算 |
| `COST_CONTROL_ENABLED` | true | — | 可选（`false` 关闭） | 否 | 容器内生效 | 成本控制总开关 |
| `BACKEND_PORT` | 8000 | 端口 | 可选 | 否 | 容器内生效 | 后端端口 |
| `FRONTEND_PORT` | 5173 | 端口 | 可选 | 否 | 容器内生效 | 前端端口映射与预览端口；backend 服务未透传，后端进程内恒为 5173 |
| `VITE_API_BASE_URL` | `http://localhost:8000` | — | 可选 | 否 | 容器内生效（构建期注入，改后需 `--build` 重建） | 前端访问后端地址（Vite 构建期内嵌） |

补充：三项 LLM 必填变量缺失时服务仍可启动但分析必然失败（`status=failed`，属配置缺失）；`GITHUB_WEBHOOK_SECRET` 未配置则实时路径一律 503；`GITHUB_TOKEN` 缺失则公开仓库可读但不写评论；**4 项「仅本地直跑生效」变量在 `.env` 中修改对容器无效**；变量名拼错会静默回落默认值；敏感三项仅经环境变量注入，不写入仓库与镜像。

## 5. 可靠性与成本控制

- **有界重试**：退避公式 `基数 × 2^(n-1) + 抖动`，单次封顶 8 秒；**默认无抖动（抖动系数可注入，默认 0）**。可重试：`timeout`/`network`/`429`/`5xx`；不可重试：`not_configured`/`invalid_output`/`input_too_large` 与 GitHub `401`/`403`/`404`；GitHub 写评论**不重试**（避免重复评论与重复计费）。
- **Webhook 幂等**：键为 `X-GitHub-Delivery`，窗口内重复返回 202 `ignored` + `duplicate_delivery`；进程内 TTL（600 s / 2048 条），重启丢失，不跨实例（见限制 L1）。
- **大 diff 降级**：裁剪上下文 → 按文件边界分段 → 段内按 hunk 截断 → 仍超则明确失败；截断/未覆盖信息写入 `structured_diff.warnings`（HTTP 响应与结果页均可见）。
- **预算**：四道闸门（调用次数 / 累计 token / LLM 累计耗时 / 端到端耗时），触顶收口为 `budget_exceeded`。
- **开关**：`COST_CONTROL_ENABLED=false` 时回退「单次调用、重试 0、超限即失败」，不做分段与截断（幂等与 GitHub 读重试不受该开关控制）。
- **审查范围（scope）可配置**：`MAX_CONTEXT_FILES` 限定参与上下文的改动文件数；`CONTEXT_ENHANCE_ENABLED`/`CONTEXT_MAX_CHARS`/`CONTEXT_MAX_FUNCTIONS` 控制函数级上下文范围；`COST_CONTROL_ENABLED` 与规模/预算阈值控制分段、裁剪与截断降级。
- **部署边界**：按单实例设计（幂等与后台任务均为进程内），多实例部署需外部去重与任务队列（见 §6 L1/L5）。
- **行号锚定**：diff 渲染为每行显式标注新侧行号（`+   15 | ...`），提示要求 `line` 取新侧行号并优先指向 `+` 新增行，避免模型按 hunk 内相对位置估算导致行号偏移。

**关键上界**：`LLM_TIMEOUT` 90s / `LLM_TOTAL_TIMEOUT` 180s / `REVIEW_TOTAL_TIMEOUT` 240s / `MAX_LLM_CALLS_PER_REVIEW` 10 次 / `LLM_MAX_RETRIES`·`GITHUB_MAX_RETRIES` 2 次 / `RETRY_BASE_DELAY_SECONDS` 1.0s / `RETRY_MAX_DELAY_SECONDS` 8.0s / `MAX_DIFF_LINES` 3000 行 / `MAX_DIFF_BYTES` 512 KB / `MAX_SEGMENT_LINES` 600 行 / `MAX_DIFF_SEGMENTS` 8 段 / `MAX_PROMPT_TOKENS` 24000 / `MAX_OUTPUT_TOKENS` 4096 / `MAX_TOTAL_TOKENS_PER_REVIEW` 200000 / 幂等窗口 600s·2048 条 / GitHub 读调用 60 次 / Webhook 请求体 1 MB。

**运行记录**：每次审查输出一条 `review_run` 单行日志，字段固定 14 项：`source`、`delivery_id`、`pr_ref`、`llm_calls`、`retries`、`segments`、`tokens_estimated`、`truncated`、`degraded`、`duration_ms`、`status`、`result_state`、`error_kind`、`cost_control_enabled`（best-effort，不含密钥与原文）；失败时 `error_kind` 记错误类别（成功为空），`degraded` 在裁剪/分段/部分聚合时置真。检索示例：`docker-compose logs backend | grep review_run`。

**计量口径**：token 为「字符数 // 2」的**估算值**，用于形成可预期上界，不与供应商账单逐 token 对齐。**重跑一致分层**：结构层与成本层应一致，语义层允许模型波动。

## 6. 已知限制

| # | 限制 | 影响面 | 可采取动作 |
|---|---|---|---|
| L1 | 幂等仅进程内 TTL（600 s / 2048 条），重启丢失、不跨实例 | 重启后重复投递可能再审查/再评论 | 单实例部署；重启后不重放同一 delivery |
| L2 | 免费模型语义波动（`glm-4-flash`/`glm-4-flash-250414` 等），曾出现 `invalid_output`、行号/类别偏移 | 语义层 `pending` 与偶发失败 | 换受支持模型复测；结构层结论不受影响 |
| L3 | 结果页展示文件清单/增删统计/上下文覆盖与告警，但不渲染逐 hunk 明细与上下文全文 | 逐行结构与上下文正文只能看 HTTP 响应 | 用 `curl` 读取完整 JSON |
| L5 | 后台审查任务在进程内执行，重启丢失进行中任务 | 长任务重启后无结果、无补偿 | 避免重启；重复投递重试触发 |
| L6 | `GITHUB_TOKEN` 缺失时跳过评论写入 | 实时路径只审查不评论 | 配置 token；或从日志取结果 |
| L7 | 评论写入失败不重试 | 可能无评论，审查不回滚 | 检索 `comment_write_failed` 日志后手动补 |
| L8 | token 为估算口径（字符数 // 2），非精确计费 | 上界用途，与账单不逐 token 对齐 | 以 `tokens_estimated` 作行为上界参考 |
| L9 | 服务不做调用方鉴权，CORS `allow_origins=["*"]` | 不可直接暴露公网 | 本地/受信网络部署，前置网关 |
| L10 | compose 未透传 `GITHUB_API_BASE_URL`/`GITHUB_CONNECT_TIMEOUT`/`GITHUB_READ_TIMEOUT`/`MAX_CONTEXT_FILES` | `.env` 改这 4 项在容器内无效 | 本地直跑覆盖，或接受默认值 |

> 以上为**有损边界**而非缺陷；原 L4（失败详情仅在输入页）、L11（前端 120 s 超时）、L12（`/docs` 文案滞后）已在 D10 打磨中修复并移除，其余条目未删除或弱化。**暂不支持**仅保留：多实例幂等、精确计费、调用方鉴权、分布式限流。

## 7. 案例现状

| case_id | 目录 | 主类别 | 状态 |
|---|---|---|---|
| case1_sql_injection | [examples/case1_sql_injection/](examples/case1_sql_injection/) | security | **verified** |
| case2_pagination_offbyone | [examples/case2_pagination_offbyone/](examples/case2_pagination_offbyone/) | functional | **verified** |
| case3_status_contract_change | [examples/case3_status_contract_change/](examples/case3_status_contract_change/) | regression | **verified** |
| case4_multi_file_export | [examples/case4_multi_file_export/](examples/case4_multi_file_export/) | security + functional | **verified** |

- **真实复现口径**：初轮用 `glm-4-flash`；D10 多模型复测用 `glm-4.7-flash`/`glm-4.5-flash`/`glm-4-flash-250414`（均为智谱 `open.bigmodel.cn` 免费模型），diff 源复现未使用 `GITHUB_TOKEN`/`GITHUB_WEBHOOK_SECRET`。
- **波动事实**：case2 初轮 `glm-4-flash` 连续 3 次 `line=13`；D10 行号提示优化后 `glm-4.7-flash`/`glm-4.5-flash`/`glm-4-flash-250414` 均命中 `line=15/15/16` 并通过；case3 初轮 `glm-4-flash` 判 `functional`/`line=28`，D10 `glm-4.7-flash`（`regression`/`line=31`）与 `glm-4-flash-250414`（`regression`/`line=30`）均通过，行号提示优化后三模型行号均命中 `31`（另两模型仅关键词措辞波动）；case1 在 `glm-4-flash-250414` 出现 `invalid_output`，一次 prompt 微调尝试已回退。
- **门槛声明**：主类别与锚定区间未因待通过而下调；case2 的越锚定问题通过 diff 渲染标注新侧行号修复（非放宽门槛），三例状态更新均以 `actual.md` 新证据为前提，当前 3 个单文件案例 `verified`。
- **多文件案例**：新增 `case4_multi_file_export`（2 个文件、同时含 SQL 注入与导出条数差一缺陷，`file_count=2`/`additions=21`/`deletions=0`），结构层已通过 `parse_unified_diff` 校验；`glm-4.7-flash` HTTP 路径实测返回 4 条 Finding（`security` 命中 `orders.py:8∈[7,9]`、`functional` 命中 `order_export.py:12∈[11,13]`，覆盖 2 个文件），三段断言通过并更新为 `verified`（首轮上游 429 重试耗尽，间隔 15 s 重跑成功）。
- **复现**：详见 [examples/README.md](examples/README.md)（前端五步 / HTTP 三步，强调 `--data-binary @examples/caseN_xxx/input.json`）；结构速查期望输出形如 `has_findings fetched 1 3 0`（findings 数 ≥1；`result_state`/`file_count`/`context` 三项与模型无关）。
- **状态解读**：结构 + 语义 + 负面三段全过 = `verified`；配置缺失/依赖不可用 = `pending`（不计案例失败）；结构失败或契约回归 = `failed`。状态变更须以新 `actual.md` 证据为前提。

## 8. 测试与校验

```bash
# 后端测试（20 个测试文件：契约/编排/重试/预算/幂等/运行记录/Webhook）
cd backend && pip install -r requirements-dev.txt && python -m pytest -q

# 前端构建校验（需先安装依赖；前端无测试脚本，以 tsc + vite build 通过为口径）
cd frontend && npm install && npm run build

# 健康检查
curl -s http://localhost:8000/health

# 案例提交 + 结构速查
curl -s -X POST http://localhost:8000/api/reviews -H "Content-Type: application/json" \
  --data-binary @examples/case1_sql_injection/input.json
docker-compose logs backend | grep review_run
```

**验证状态（如实）**：后端 `pytest` 已通过（162 项）、`ruff` 通过；前端 `npm run build` 已通过；`docker-compose config` 校验通过；容器 `/health`、`/api/reviews`（diff 源）与 Webhook 拒绝码已在本地及容器中核对（详见 `examples/*/actual.md`）。本机 `docker-compose up --build` 因 Docker buildx 锁问题以 `DOCKER_BUILDKIT=0 docker build` + `docker-compose up --no-build` 等价路径验证。

**D10 自检结论（2026-12-22）**

- 已执行：后端 `pytest`（162 项通过）、`ruff`（通过）、前端 `npm run build`（通过）、`docker-compose config`（通过）、本机 `uvicorn` 冒烟（`/health` 200、非法请求 422、未配置 Webhook secret 503、缺 LLM 变量时 `status=failed` 且运行记录 `error_kind=not_configured`）；以 `DOCKER_BUILDKIT=0 docker build` 重建前后端镜像并完成容器冒烟（`/health` 200、diff 源 `/api/reviews` 返回 `failed/fetched` 且 `error_kind=not_configured`、未配 secret 的 Webhook 503）；验证前端 `VITE_API_BASE_URL` 构建参数已内嵌进产物。
- 多模型复测（Zhipu 免费模型，HTTP 路径）：`glm-4.7-flash`/`glm-4.5-flash`/`glm-4-flash-250414` 各跑 3 案例。结构层在全部成功响应中一致（`has_findings/fetched`、`file_count=1`、`context=0`、九字段、hunk 行号内）；语义层：case1 在 `glm-4.7-flash`/`glm-4.5-flash` 通过（`glm-4-flash-250414` 为 `invalid_output`），case3 在 `glm-4.7-flash`/`glm-4-flash-250414` 通过并更新为 `verified`。
- 行号锚定修复：diff 渲染显式标注新侧行号并在提示中要求 `line` 取新侧行号（优先 `+` 新增行），重跑三模型后 case2 均命中 `15/15/16∈[14,17]` 并通过全部断言，更新为 `verified`（3/3 案例通过；门槛未改动，详见 `examples/*/actual.md` 与 `examples/README.md` 矩阵）。
- 自检修复：运行记录补齐 `error_kind`（失败时）与 `degraded`（裁剪/分段/部分聚合）；`examples/case1` 的 `expected.md` 状态对齐 `actual.md` 为 `verified`，三例输入规模改为实测行数/字节；`.env.example` 的 GitHub 占位密钥改为留空；前端 `VITE_API_BASE_URL` 改为构建期注入（compose build args）；README 原生运行命令改为 `cd frontend && npm install`。
- UX/文档打磨：结果页展示 `structured_diff.warnings` 与失败原因（失败/不可达也进入结果页），前端请求超时对齐后端 240 s；`/docs` 标题/描述/版本更新为 `1.0.0`；清理 `reviews.py`/`webhook.py`/`config.py` 过期注释。
- 真实公开 PR 验证（2026-12-23，`psf/requests#7213`，`glm-4-flash-250414`）：PR URL 路径成功（GitHub 拉取元信息/diff/基线文件 200，`file_count=1`、`context=1`，LLM 1 次调用约 19 s，返回 `has_findings` 2 条九字段 Finding）；签名 Webhook 投递返回 `202 accepted`、同 delivery 重放返回 `ignored duplicate_delivery`，后台任务完成真实拉取与 LLM 分析并尝试评论回写，但评论 POST 返回 `403 Forbidden`（所给细粒度 token 缺少 `Issues: Write`），日志记录 `comment_write_failed cause=forbidden`，未在第三方 PR 留下评论。
- 真实 PR 评论回写验证（2026-12-23，`woyaofangjia/write_my_doc#1`，`glm-4-flash-250414`）：在自有仓库建临时分支/PR（新增含 SQL 注入的 `pr_review_e2e_demo.py`）；PR URL 路径返回 `has_findings` 2 条（`high/security` line=5、`medium/test-coverage` line=4）；签名 Webhook 投递 `202 accepted` → 真实拉取/上下文/LLM → `POST .../issues/1/comments` 返回 `201 Created` → 评论 `id=7986601565`（1503 字符，含 3 条 Finding：high/medium/low），`GET comments` 校验 1 条。验证后已清理：删除评论（204）、关闭 PR（closed）、删除临时分支（404）。
- demo 视频（2026-12-23，重新录制）：已录制 [demo/github-pr-reviewer-demo.mp4](demo/github-pr-reviewer-demo.mp4)（约 55 s，1080p，中文旁白 + 字幕）。画面来自真实前端与真实后端（`glm-4.7-flash`，提交 `case4_multi_file_export`，结果页返回 3 条 Finding 并展示审查范围卡片：2 个改动文件、+21/-0、上下文 0 个文件），仅剪除 LLM 等待中的长耗时片段；录制脚本为临时文件，未留在交付目录。

## 9. 遗留与后续

- **案例复测**：case1～case4 当前均为 `verified`；更换模型或修改提示后须按 `actual.md` 追加复测记录，语义波动不调门槛。
- **真实 PR 快照**：约定 `examples/optional/<owner>_<repo>_<pr>/snapshot.diff`，本期不预置。
- **演示视频**：已录制 [demo/github-pr-reviewer-demo.mp4](demo/github-pr-reviewer-demo.mp4)（见 §2 与 §8）。