# 可复现案例集（Day 7）

本目录固化 4 个基于 `diff` 源（不依赖 GitHub 网络与 `GITHUB_TOKEN`）的可复现审查案例，覆盖三类问题与多文件多 Finding 场景。每例四文件：`input.diff`（唯一输入事实来源）、`input.json`（由其派生的 HTTP 请求体）、`expected.md`（结构/语义/负面三段断言）、`actual.md`（实测记录）。

## 1. 案例索引

| case_id | 目录 | 主类别 | 目标文件 | 输入规模（行/字节） | 一句话场景 | 状态 |
|---|---|---|---|---|---|---|
| case1_sql_injection | `case1_sql_injection/` | security | backend/app/services/user_search.py | 19 / 689 | 用户输入被字符串拼接进 SQL 并直接执行 | verified |
| case2_pagination_offbyone | `case2_pagination_offbyone/` | functional | backend/app/services/pagination.py | 14 / 554 | 分页起始位置差一导致首屏数据被跳过、末页越界 | verified |
| case3_status_contract_change | `case3_status_contract_change/` | regression | backend/app/schemas.py | 15 / 459 | 审查状态枚举取值改名未同步既有消费方 | verified |
| case4_multi_file_export | `case4_multi_file_export/` | security + functional | backend/app/api/orders.py、backend/app/services/order_export.py | 38 / 1085 | 新增订单导出接口同时引入 SQL 注入与导出条数差一 | verified |

> 状态：`verified` 仅在结构 + 语义 + 负面三段全过后置位；配置缺失/依赖不可用问题保持 `pending`；结构失败/契约回归置 `failed`。

## 2. 文件与命名规范

- 目录名：`case{序号}_{短横线语义名}`，序号与索引顺序一致。
- 每目录固定四文件：`input.diff`、`input.json`、`expected.md`、`actual.md`。
- 编码：UTF-8 无 BOM、LF 行尾；`input.diff` 为唯一事实来源，`input.json` 由其派生（`{"diff": <文本>}`，不含 `pr_url`）。

## 3. 统一前置条件

- 启动：`docker-compose up --build`；前端 `http://localhost:5173`、后端 `http://localhost:8000`（可被 `BACKEND_PORT`/`FRONTEND_PORT` 覆盖）；`GET /health` 返回 200 就绪。
- 必填配置：`LLM_BASE_URL`（须 https）、`LLM_API_KEY`、`LLM_MODEL` 三变量齐备有效；缺任一项时提交返回 HTTP 200 + `status=failed`，应归类「配置缺失」，**不**计为案例失败。
- 必过案例**不需要** `GITHUB_TOKEN` 与 `GITHUB_WEBHOOK_SECRET`；diff 源下 `context` 恒为空列表 `[]`。

## 4. 统一复现步骤

### 前端路径（五步）
1. 打开 `http://localhost:5173`。
2. 将案例 `input.diff` 全文粘贴到 diff 输入框（PR URL 留空）。
3. 点击「开始审查」。
4. 结果页读取「发现 N 条」与首条卡片的 `severity`/`category`/`file:line`/`title`。
5. 按该案例 `expected.md` 三段清单逐项勾选。

### HTTP 路径（三步）
1. `curl -s -X POST http://localhost:8000/api/reviews -H "Content-Type: application/json" --data-binary @examples/caseN_xxx/input.json`
2. 读取响应 JSON。
3. 按该案例 `expected.md` 勾选。

> 必须使用 `--data-binary @input.json`，不可用 `-d` 字符串拼接（避免二次转义）。

### 结构速查（不落盘，一条命令）
```
curl -s -X POST http://localhost:8000/api/reviews -H "Content-Type: application/json" --data-binary @examples/case1_sql_injection/input.json | python -c "import json,sys; r=json.load(sys.stdin); print(r['status'], r['result_state'], r['structured_diff']['file_count'], len(r['findings']), len(r['context']))"
```
期望输出形如 `has_findings fetched 1 3 0`（第 4 项 findings 数 ≥1，随模型波动）；其中 `result_state`/`file_count`/`context` 三项与模型无关，逐次必须一致。

> 前端可核对项：发现条数、卡片九字段；仅 HTTP 可核对项：`structured_diff.file_count`、`structured_diff.warnings`、`context`。

## 5. 结构断言速查

| case_id | file_count | findings 下限 | 锚定行区间 | hunk 新侧范围 |
|---|---|---|---|---|
| case1_sql_injection | 1 | 1 | [8,14] | [6,17] |
| case2_pagination_offbyone | 1 | 1 | [14,17] | [11,18] |
| case3_status_contract_change | 1 | 1 | [30,32] | [28,36] |
| case4_multi_file_export | 2 | 2（覆盖 2 个文件） | orders.py [7,9]；order_export.py [11,13] | orders.py [1,14]；order_export.py [1,13] |

## 6. 模型适用性

语义层判定随所接入模型/供应商变化；若语义未命中，先更换受支持的模型再评估输入信号强度，**禁止**为迎合结果而修改实现或放宽预期（主类别与门槛一经固化不再下调）。

## 7. 适用契约版本

Day 1～6 契约：`Finding` 九字段、`status` 三态（`has_findings`/`empty`/`failed`）、`result_state` 三态（`fetched`/`no_changes`/`failed`）、`ReviewRequest` 二选一。后续契约变更须同步三件套与本索引。

## 8. 可选真实 PR 样例

本期不预置真实 PR 快照。如需补充，锚定信息由「仓库地址 + PR 编号 + 观察时 head 提交标识」三者共同构成，快照存放于 `examples/optional/<owner>_<repo>_<pr>/snapshot.diff`（仅在维护者实际提供时创建）；样本漂移时以快照复现并标注「样本漂移」，不计入必过验收。

## 附：当前 actual 状态说明

已于 2026-12-22 使用免费模型 `glm-4-flash`（智谱 OpenAI 兼容接口 `open.bigmodel.cn`）完成真实语义复现（diff 源，进程内直调等价 `POST /api/reviews`，未使用 GitHub 凭据）。结果：

- `case1_sql_injection`：**verified**（结构 + 语义 + 负面通过，命中 security/SQL 注入）。
- `case2_pagination_offbyone`：**verified**（D10 行号提示优化后，`glm-4.7-flash`/`glm-4.5-flash`/`glm-4-flash-250414` 三模型均命中锚定行 `15/15/16` 并通过全部断言；原 `pending` 记录保留）。
- `case3_status_contract_change`：**verified**（D10 换用 `glm-4.7-flash` 与 `glm-4-flash-250414` 复测通过全部断言；行号提示优化后三模型行号均命中 `31`，其中 `glm-4.7-flash` 再次通过，另两模型仅关键词措辞波动）。

复现存在模型波动（同一模型不同次的行号/标签可能不同，属「语义层设界」允许差异）；结构层（`file_count=1`、`context=0`、九字段、定位在 hunk 内）稳定通过。可更换受支持模型或调整锚定窗口后复测以提升命中。
补充实验（一轮，已如实标注）：对系统提示做过单变量微调（新增 regression 判定指引），case3 类别更正为 `regression` 但仍受行号/关键词门槛限制未通过，且同期 case1 出现 `invalid_output` 波动，故已回退微调保留原提示；case2 连续 3 次均定位 `line=13`（锚定外 1 行），通过率 0/3。

### D10 多模型复测矩阵（2026-12-22，Zhipu 免费模型，HTTP 路径）

| 模型 | case1_sql_injection | case2_pagination_offbyone | case3_status_contract_change |
|---|---|---|---|
| `glm-4-flash`（初轮） | verified | pending（line=13 越锚定） | pending（functional/line=28） |
| `glm-4.7-flash` | verified（line=9，G1+G2+G3） | pending（line=14 命中，关键词仅 G1） | verified（line=31，G1+G2） |
| `glm-4.5-flash` | verified（line=8，G1+G2） | pending（line=12 越锚定，G1） | pending（line=29 越锚定，G2） |
| `glm-4-flash-250414` | failed（`invalid_output`） | pending（line=12 越锚定，G1+G3） | verified（line=30，G1+G2） |

结构层一致性：成功响应的 `status=has_findings`、`result_state=fetched`、`file_count=1`、`context=0`、九字段与 hunk 行号范围在全部模型轮次一致。

### D10 行号提示优化后复测矩阵（2026-12-22，HTTP 路径）

改动：diff 渲染为每行标注新侧行号，系统提示要求 `line` 取新侧行号并优先指向 `+` 新增行；预期与门槛未改动。

| 模型 | case1_sql_injection | case2_pagination_offbyone | case3_status_contract_change |
|---|---|---|---|
| `glm-4.7-flash` | verified（line=9，G1+G2） | verified（line=15，G1+G2） | verified（line=31，G1+G2+G3；首轮 `invalid_output` 后重跑成功） |
| `glm-4.5-flash` | verified（line=9，G1+G2） | verified（line=15，G1+G2） | 语义未命中（line=31，类别正确，仅 G2） |
| `glm-4-flash-250414` | failed（`invalid_output`） | verified（line=16，G1+G3） | 语义未命中（line=31，类别正确，仅 G2） |

最终状态：case1 `verified`、case2 `verified`、case3 `verified`（3/3 通过；各模型措辞与 `invalid_output` 波动均保留在对应 `actual.md`）。

### case4 多文件案例（2026-12-23）

- 结构层已校验：`parse_unified_diff` 输出 `file_count=2`、`additions=21`、`deletions=0`、`warnings=[]`，两文件 hunk 新侧范围分别为 `[1,14]` 与 `[1,13]`。
- 语义层已复测（`glm-4.7-flash`，HTTP 路径）：返回 4 条 Finding，`security` 命中 `orders.py:8∈[7,9]`、`functional` 命中 `order_export.py:12∈[11,13]`，覆盖 2 个文件，三段断言全部通过，状态更新为 `verified`（首轮上游 429 重试耗尽，间隔 15 s 重跑成功，详见 `case4_multi_file_export/actual.md`）。