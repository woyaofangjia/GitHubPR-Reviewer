# case1_sql_injection — 实测（actual）

## 运行元信息

- 执行时间：2026-12-22（本地时区）
- `LLM_MODEL`：`glm-4-flash`（免费模型）
- 接入供应商标识：`open.bigmodel.cn`（智谱 OpenAI 兼容接口）
- 请求来源：本地直调编排（diff 源，等价 `POST /api/reviews`）
- 所提交文件：`examples/case1_sql_injection/input.diff`（等价 `input.json`）
- 是否使用 GitHub 凭据：未使用（diff 源）
- 成本控制：`COST_CONTROL_ENABLED=true`；`llm_calls=1`、`retries=0`（单段单次成功）

## 响应摘要

- HTTP 状态：等价成功（进程内直调，`status=has_findings`）
- `status=has_findings`、`result_state=fetched`、`finding_count=3`、`structured_diff.file_count=1`、`context=0`、`error=None`
- Findings：
  - `high` / `security` / `backend/app/services/user_search.py:9` / SQL Injection Vulnerability
  - `medium` / `functional` / `backend/app/services/user_search.py:9` / Incorrect Query Construction
  - `low` / `test-coverage` / `backend/app/services/user_search.py:6` / Missing Test Coverage

## 断言结论

- 结构断言：全部通过（HTTP 成功、`result_state=fetched`、`status=has_findings`、`file_count=1`、`findings≥1`、`context=0`、九字段完整、枚举合法、`file` 命中目标文件、`line∈[6,17]`）
- 语义断言：通过（主类别 `security`、目标文件命中、`line=9∈[8,14]` 锚定区间、关键词组命中 ≥2 组：注入/拼接）
- 负面断言：通过（无越出目标文件结论、无空 evidence、无凭据明文、无伪造）

## 补充项与观察

- 同一响应还产出 `functional` 与 `test-coverage` 条目，属模型对同一改动的多角度发现，不影响主类别判定。
- 观察：`glm-4-flash` 输出格式偶发波动，过程中曾出现 `invalid_output`（模型返回非纯 JSON，按契约即判失败、不重试）。本次 `verified` 基于一次成功复现；建议复现时重试以获得稳定结构化输出。

## 结论

`verified`：结构 + 语义 + 负面三段通过。

## D10 多模型复测（2026-12-22，Zhipu 免费模型，HTTP 路径）

| 模型 | 结果 | 主 Finding（severity/category/line） | 关键词组命中 | 备注 |
|---|---|---|---|---|
| `glm-4.7-flash` | `has_findings` | `high` / `security` / `9` | G1+G2+G3 | 首轮遇瞬态 `retry_exhausted`（上游错误），重跑一次成功；`llm_calls=3, retries=2` |
| `glm-4.5-flash` | `has_findings` | `high` / `security` / `8` | G1+G2 | 结构/语义/负面全过；`llm_calls=2, retries=1`（90 s 超时后重试成功） |
| `glm-4-flash-250414` | `failed` | — | — | `invalid_output`（模型输出非可解析 JSON，按契约判失败、不重试） |

结构层（`file_count=1`、`context=0`、九字段、`line∈[6,17]`）在成功响应中均一致；结论保持 `verified`。

## D10 行号提示优化后复测（2026-12-22，HTTP 路径）

| 模型 | 结果 | 主 Finding（severity/category/line） | 关键词组命中 | 判定 |
|---|---|---|---|---|
| `glm-4.7-flash` | `has_findings` | `high` / `security` / `9` | G1+G2 | 通过 |
| `glm-4.5-flash` | `has_findings` | `high` / `security` / `9` | G1+G2 | 通过 |
| `glm-4-flash-250414` | `failed` | — | — | `invalid_output`（与初轮波动一致，按契约判失败、不重试） |

结论保持 `verified`。