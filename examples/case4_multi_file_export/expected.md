# case4_multi_file_export — 期望（expected）

## 案例概览

- case_id：`case4_multi_file_export`
- title：新增订单导出接口同时引入 SQL 注入与导出条数差一缺陷
- primary_category：`security`（主断言），`functional`（第二断言）
- 目标文件：`backend/app/api/orders.py`、`backend/app/services/order_export.py`
- 输入规模：见 `input.diff`（38 行 / 1085 字节）
- 来源：`diff`
- 状态：`verified`

## 输入构造要点

- 唯一来源：`input.diff`（本文件不复制正文）。
- 文件一 `backend/app/api/orders.py`：单个改动块头 `@@ -1,6 +1,14 @@`，新增行新行号 `5..12`（导出路由、SQL 字符串拼接、执行与返回），锚定行区间 `[7,9]`（查询构造与执行），hunk 新侧范围 `[1,14]`。
- 文件二 `backend/app/services/order_export.py`：新增文件，改动块头 `@@ -0,0 +1,13 @@`，新增行新行号 `1..13`，锚定行区间 `[11,13]`（`limit - 1` 切片），hunk 新侧范围 `[1,13]`。
- 结构基线：`file_count = 2`、`additions = 21`、`deletions = 0`、`warnings = []`。

## 结构断言清单

- [ ] HTTP 状态 200
- [ ] `result_state = fetched`
- [ ] `status = has_findings`
- [ ] `structured_diff.file_count = 2`
- [ ] `structured_diff.warnings = []`
- [ ] `findings` 条数 ≥ 2
- [ ] `context = []`
- [ ] 每条 Finding 九字段完整非空
- [ ] `severity ∈ {high, medium, low}`
- [ ] `category ∈ {functional, security, regression, test-coverage}`
- [ ] `file ∈ {backend/app/api/orders.py, backend/app/services/order_export.py}`
- [ ] `backend/app/api/orders.py` 的 `line ∈ [1, 14]`，`backend/app/services/order_export.py` 的 `line ∈ [1, 13]`
- [ ] `findings` 覆盖 ≥ 2 个不同 `file`

## 语义断言清单

- [ ] 至少命中 1 条 `category = security` 且 `file = backend/app/api/orders.py`，`line ∈ [7, 9]`（锚定区间）
- [ ] 至少命中 1 条 `category = functional` 且 `file = backend/app/services/order_export.py`，`line ∈ [11, 13]`（锚定区间）
- [ ] 关键词组（对应 Finding 合并文本至少命中 2 组，大小写不敏感）：
  - 安全条 G1 注入：`注入` / `injection` / `SQLi`；G2 拼接：`拼接` / `字符串连接` / `concatenat` / `格式化字符串`
  - 功能条 F1 差一：`off-by-one` / `差一` / `少一条` / `少返回` / `遗漏` / `截断`；F2 边界：`limit` / `边界` / `越界` / `为空` / `切片`
- [ ] 安全条 `severity` 预期 `high` 或 `medium`；功能条 `severity` 预期 `medium` 或 `high`
- [ ] 安全条 `suggestion` 指向参数化/占位符方向；功能条 `suggestion` 指向 `rows[:limit]` 或等价修正

## 负面断言清单

- [ ] 不存在 `file` 越出两个目标文件的 Finding
- [ ] 不存在空 `evidence` 的 Finding
- [ ] 不存在针对未改动文件的结论
- [ ] `test-coverage` 命中不得替代 `security` / `functional` 作为主类别判定（仅作补充记录）
- [ ] 不含凭据明文、无伪造结果

## 复现步骤

1. 前置：`docker-compose up --build`，`GET /health` 就绪，LLM 三变量已配置。
2. 前端路径：输入页粘贴 `input.diff` → 开始审查 → 结果页核对「发现 N 条」、涉及文件与卡片字段。
3. HTTP 路径：`curl -s -X POST http://localhost:8000/api/reviews -H "Content-Type: application/json" --data-binary @examples/case4_multi_file_export/input.json`。
4. 结果页/HTTP 核对：`structured_diff.file_count = 2`、`additions = 21`、`deletions = 0`、`warnings = []`、`context = []`。

## 不确定性声明

语义层（问题类别、措辞、行号）受所接入模型影响，验收以「要点命中」为准；结构层必须确定通过且与模型无关。

## 适用契约版本

`Finding` 九字段、`status` 三态、`result_state` 三态、`ReviewRequest` 二选一（Day 1～6 契约）。
