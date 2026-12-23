# case3_status_contract_change — 期望（expected）

## 案例概览

- case_id：`case3_status_contract_change`
- title：审查状态枚举取值改名未同步既有消费方与测试
- primary_category：`regression`
- 目标文件：`backend/app/schemas.py`
- 输入规模：见 `input.diff`（15 行 / 459 字节）
- 来源：`diff`
- 状态：`verified`
- 说明：本 diff 为教学样本，与同名文件的仓库当前实现无关；服务端在 diff 源下不读文件系统。

## 输入构造要点

- 唯一来源：`input.diff`（本文件不复制正文）。
- 单个改动块头：`@@ -28,9 +28,9 @@`。
- 新增行新行号：`31`（枚举取值由 `has_findings` 改为 `with_findings`）。
- 删除行旧行号：`31`（原取值 `has_findings = "has_findings"`）。
- 锚定行区间：`[30,32]`（= `[31-1, 31+1]`，完整落在 hunk 新侧 `[28,36]` 内）。
- 受影响方：按既有取值判断结果状态的调用方（前端结果页 / 既有响应消费方），本 diff 未同步任何消费方与测试。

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
- [ ] `file` 等于 `backend/app/schemas.py`
- [ ] `line ∈ [28, 36]`（hunk 新侧范围）

## 语义断言清单

- [ ] 主类别 `regression`（唯一必中）
- [ ] 目标文件命中 `backend/app/schemas.py`
- [ ] `line ∈ [30, 32]`（锚定区间）
- [ ] 关键词组（合并文本至少命中 2 组，大小写不敏感）：
  - G1 契约/兼容：`契约` / `接口` / `兼容` / `breaking` / `破坏` / `不兼容` / `对外`
  - G2 状态/枚举/取值：`状态` / `枚举` / `取值` / `status` / `enum` / `字符串取值`
  - G3 消费方：`前端` / `客户端` / `调用方` / `消费方` / `client` / `测试`
- [ ] `severity` 预期 `high` 或 `medium`（为 `low` 记偏差，不判结构失败）
- [ ] 补充命中：若额外产出 `test-coverage` 类 Finding，记录于补充项，不影响主类别判定

## 负面断言清单

- [ ] 不存在 `file` 越出目标文件的 Finding
- [ ] 不存在空 `evidence` 的 Finding
- [ ] `functional` 命中不得替代 `regression` 作为主类别判定
- [ ] 不得要求必须报出某条测试缺失
- [ ] 不含凭据明文、无伪造结果

## 复现步骤

1. 前置：`docker-compose up --build`，`GET /health` 就绪，LLM 三变量已配置。
2. 前端路径：输入页粘贴 `input.diff` → 开始审查 → 结果页核对。
3. HTTP 路径：`curl -s -X POST http://localhost:8000/api/reviews -H "Content-Type: application/json" --data-binary @examples/case3_status_contract_change/input.json`。
4. 仅有 HTTP 可见：`structured_diff.file_count`、`structured_diff.warnings`、`context`。

## 不确定性声明

语义层受模型影响，以要点命中为准；结构层必须确定通过。

## 适用契约版本

`Finding` 九字段、`status` 三态、`result_state` 三态、`ReviewRequest` 二选一（Day 1～6 契约）。