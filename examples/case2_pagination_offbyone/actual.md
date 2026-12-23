# case2_pagination_offbyone — 实测（actual）

## 运行元信息

- 执行时间：2026-12-22（本地时区）
- `LLM_MODEL`：`glm-4-flash`（免费模型）
- 接入供应商标识：`open.bigmodel.cn`（智谱 OpenAI 兼容接口）
- 请求来源：本地直调编排（diff 源，等价 `POST /api/reviews`）
- 所提交文件：`examples/case2_pagination_offbyone/input.diff`（等价 `input.json`）
- 是否使用 GitHub 凭据：未使用（diff 源）
- 成本控制：`COST_CONTROL_ENABLED=true`；`llm_calls=1`、`retries=0`

## 响应摘要

- 等价成功（进程内直调）
- `status=has_findings`、`result_state=fetched`、`finding_count=1`、`structured_diff.file_count=1`、`context=0`、`error=None`
- Findings：
  - `high` / `functional` / `backend/app/services/pagination.py:13` / 末页越界未校验

## 断言结论

- 结构断言：全部通过（`status=has_findings`、`result_state=fetched`、`file_count=1`、`findings≥1`、`context=0`、九字段完整、`file` 命中目标文件、`line∈[11,18]`）
- 语义断言：**未命中**——主类别 `functional` 命中、目标文件命中、关键词组命中 2 组，但 `line=13` 不在锚定区间 `[14,17]`（差 1 行，模型定位到校验分支行而非 `offset` 计算行）
- 负面断言：通过

## 补充项与观察

- 模型类别与关键词均正确，仅行号落在锚定下界外 1 行，属**模型定位差异**，非结构失败。
- 复现不可重复保证逐字一致（`glm-4-flash` 输出存在波动，另一次复现的定位行落在锚定区间内即判通过）。
- 本轮稳定性确认（3 次）：3/3 均定位 `line=13`（锚定 `[14,17]` 外 1 行），通过率 0/3；定位稳定但落点不在锚定区间。

## 结论

`verified`：D10 行号提示优化后，`glm-4.7-flash`/`glm-4.5-flash`/`glm-4-flash-250414` 三模型复测均通过全部断言（原 `pending` 与各轮波动记录保留如下）。

## D10 多模型复测（2026-12-22，Zhipu 免费模型，HTTP 路径）

| 模型 | 结果 | 主 Finding（severity/category/line） | 关键词组命中 | 未命中原因 |
|---|---|---|---|---|
| `glm-4.7-flash` | `has_findings` | `high` / `functional` / `14` | 仅 G1 | 类别与行号 `14∈[14,17]` 命中，关键词组 1/3（缺 G2 首条/缺失/跳过、G3 边界/差一/越界） |
| `glm-4.5-flash` | `has_findings` | `high` / `functional` / `12` | 仅 G1 | 行号 `12` 落锚定区间外（仍在 hunk `[11,18]` 内） |
| `glm-4-flash-250414` | `has_findings` | `high` / `functional` / `12` | G1+G3 | 行号 `12` 落锚定区间外 |

结构层（`file_count=1`、`context=0`、九字段、`line∈[11,18]`）在成功响应中均一致；三模型均未同时满足「锚定行 + 关键词 ≥2 组」，按固化门槛不调预期，状态保持 `pending`。

## D10 行号提示优化后复测（2026-12-22，HTTP 路径）

- 改动：`analyzer._render_diff` 在 diff 每行显式标注新侧行号（`+   15 | ...`），系统提示要求 `line` 取新侧行号并优先指向 `+` 新增行，避免模型按 hunk 内相对位置估算；门槛与预期未改动。
- 结果：

| 模型 | 结果 | 主 Finding（severity/category/line） | 关键词组命中 | 判定 |
|---|---|---|---|---|
| `glm-4.7-flash` | `has_findings` | `high` / `functional` / `15` | G1+G2（分页/偏移 + 缺失） | 通过（`15∈[14,17]`；suggestion 给出 `(page - 1) * page_size`） |
| `glm-4.5-flash` | `has_findings` | `high` / `functional` / `15` | G1+G2（分页/偏移 + 跳过） | 通过（`15∈[14,17]`；suggestion 给出 `(page - 1) * page_size`） |
| `glm-4-flash-250414` | `has_findings` | `high` / `functional` / `16` | G1+G3（分页/offset + 越界） | 通过（`16∈[14,17]`；suggestion 补齐越界校验） |

- 结构层与负面断言均通过；三模型行号全部落入锚定区间 `[14,17]`，状态更新为 `verified`。