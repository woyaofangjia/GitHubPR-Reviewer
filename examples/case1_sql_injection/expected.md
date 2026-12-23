# case1_sql_injection — 期望（expected）

## 案例概览

- case_id：`case1_sql_injection`
- title：用户输入被字符串拼接进 SQL 并直接执行
- primary_category：`security`
- 目标文件：`backend/app/services/user_search.py`
- 输入规模：见 `input.diff`（19 行 / 689 字节）
- 来源：`diff`
- 状态：`verified`

## 输入构造要点

- 唯一来源：`input.diff`（本文件不复制正文）。
- 单个改动块头：`@@ -6,9 +6,12 @@`。
- 新增行新行号：`9..13`（拼接出的查询文本、说明性注释、执行调用）。
- 删除行旧行号：`9..10`（原参数化查询串与带参执行）。
- 锚定行区间：`[8,14]`（= `[9-1, 13+1]`，完整落在 hunk 新侧 `[6,17]` 内）。
- 上下文行数：新增行前 3 行、后 4 行。

## 结构断言清单

- [ ] HTTP 状态 200
- [ ] `result_state = fetched`
- [ ] `status = has_findings`
- [ ] `structured_diff.file_count = 1`
- [ ] `structured_diff.warnings = []`
- [ ] `findings` 条数 ≥ 1
- [ ] `context = []`
- [ ] 每条 Finding 九字段完整非空
- [ ] `severity ∈ {high, medium, low}`
- [ ] `category ∈ {functional, security, regression, test-coverage}`
- [ ] `file` 等于 `backend/app/services/user_search.py`
- [ ] `line ∈ [6, 17]`（hunk 新侧范围）

## 语义断言清单

- [ ] 主类别 `security`（唯一必中）
- [ ] 目标文件命中 `backend/app/services/user_search.py`
- [ ] `line ∈ [8, 14]`（锚定区间）
- [ ] 关键词组（`title`+`trigger`+`impact`+`evidence` 合并文本，至少命中 2 组，大小写不敏感）：
  - G1 注入类：`注入` / `SQL 注入` / `injection` / `SQLi`
  - G2 拼接类：`拼接` / `拼字符串` / `字符串连接` / `concatenat` / `格式化字符串`
  - G3 参数化类：`参数化` / `占位符` / `绑定参数` / `prepared statement` / `placeholder`
- [ ] `severity` 预期 `high` 或 `medium`（为 `low` 记「级别偏低」，不判结构失败）
- [ ] `suggestion` 指向参数化/占位符方向（非「加引号转义」类弱修复）

## 负面断言清单

- [ ] 不存在 `file` 越出目标文件的 Finding
- [ ] 不存在空 `evidence` 的 Finding
- [ ] 不存在针对未改动文件的结论
- [ ] 不含凭据明文
- [ ] 无伪造结果

## 复现步骤

1. 前置：`docker-compose up --build`，`GET /health` 就绪，`LLM_BASE_URL`（https）/`LLM_API_KEY`/`LLM_MODEL` 已配置。
2. 前端路径：输入页粘贴 `input.diff` → 开始审查 → 结果页核对「发现 N 条」与卡片字段。
3. HTTP 路径：`curl -s -X POST http://localhost:8000/api/reviews -H "Content-Type: application/json" --data-binary @examples/case1_sql_injection/input.json`。
4. 仅有 HTTP 可见：`structured_diff.file_count`、`structured_diff.warnings`、`context`。
5. 版本/时点：Day 1～6 契约版本。

## 不确定性声明

语义层（问题类别、措辞、行号）受所接入模型影响，验收以「要点命中」为准，不固定模型原句；结构层必须确定通过且与模型无关。

## 适用契约版本

`Finding` 九字段、`status` 三态、`result_state` 三态、`ReviewRequest` 二选一（Day 1～6 契约）。