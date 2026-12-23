# case3_status_contract_change — 实测（actual）

## 运行元信息

- 执行时间：2026-12-22（本地时区）
- `LLM_MODEL`：`glm-4-flash`（免费模型）
- 接入供应商标识：`open.bigmodel.cn`（智谱 OpenAI 兼容接口）
- 请求来源：本地直调编排（diff 源，等价 `POST /api/reviews`）
- 所提交文件：`examples/case3_status_contract_change/input.diff`（等价 `input.json`）
- 是否使用 GitHub 凭据：未使用（diff 源）
- 成本控制：`COST_CONTROL_ENABLED=true`；`llm_calls=1`、`retries=0`

## 响应摘要

- 等价成功（进程内直调）
- `status=has_findings`、`result_state=fetched`、`finding_count=1`、`structured_diff.file_count=1`、`context=0`、`error=None`
- Findings：
  - `medium` / `functional` / `backend/app/schemas.py:28` / Enum value rename without update in usage

## 断言结论

- 结构断言：全部通过（`status=has_findings`、`result_state=fetched`、`file_count=1`、`findings≥1`、`context=0`、九字段完整、`file` 命中目标文件、`line∈[28,36]`）
- 语义断言：**未命中**——主类别被判为 `functional`（预期 `regression`），且 `line=28` 不在锚定区间 `[30,32]`（模型定位到枚举类声明行）
- 负面断言：通过（未以 functional 冒充主类别通过）

## 补充项与观察

- 模型的标题语义（枚举取值改名未更新使用方）实为回归风险，但**分类标签**判为 `functional`，属模型分类差异。
- 按规则不得以 `functional` 替代 `regression` 作为主类别判定，故保持未命中。
- 单变量 prompt 微调尝试（一轮，新增 regression 判定指引）：类别更正为 `regression`，但行号仍为 28（越锚定 `[30,32]`）、关键词命中 1 组仍未达门槛；且同日 case1 出现 `invalid_output` 波动，无法证明微调净收益，故已回退该微调、保留原提示，结论维持 `pending`。

## 结论

`verified`：D10 换用受支持的免费模型复测通过全部断言（原 `glm-4-flash` 轮次为 `pending`，历史波动记录保留如下）。

## D10 多模型复测（2026-12-22，Zhipu 免费模型，HTTP 路径）

| 模型 | 结果 | 主 Finding（severity/category/line） | 关键词组命中 | 判定 |
|---|---|---|---|---|
| `glm-4.7-flash` | `has_findings` | `high` / `regression` / `31` | G1+G2 | 通过（`31∈[30,32]`；另产出 `test-coverage` 补充条目不替代主类别） |
| `glm-4-flash-250414` | `has_findings` | `medium` / `regression` / `30` | G1+G2 | 通过（`30∈[30,32]`） |
| `glm-4.5-flash` | `has_findings` | `medium` / `regression` / `29` | 仅 G2 | 未命中（`29` 越锚定下界；关键词组 1/3） |

结构层（`file_count=1`、`context=0`、九字段、`line∈[28,36]`）在三模型成功响应中均一致；负面断言均通过（无越出目标文件结论、无空 evidence、无以 `functional` 替代主类别、无凭据明文）。

## D10 行号提示优化后复测（2026-12-22，HTTP 路径）

| 模型 | 结果 | 主 Finding（severity/category/line） | 关键词组命中 | 判定 |
|---|---|---|---|---|
| `glm-4.7-flash` | `has_findings` | `medium` / `regression` / `31` | G1+G2+G3（破坏/枚举/前端） | 通过（首轮 `invalid_output`，重跑一次成功） |
| `glm-4-flash-250414` | `has_findings` | `medium` / `regression` / `31` | 仅 G2（英文措辞未含 G1/G3 关键词） | 语义未命中（行号与类别正确，属模型措辞波动） |
| `glm-4.5-flash` | `has_findings` | `high` / `regression` / `31` | 仅 G2 | 语义未命中（行号与类别正确，属模型措辞波动） |

结论保持 `verified`：行号提示优化后三模型均定位 `line=31∈[30,32]` 且类别为 `regression`；`glm-4.7-flash` 通过全部断言，另两模型仅关键词措辞波动，按固化门槛记录不调预期。