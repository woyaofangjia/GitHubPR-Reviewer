# case2_pagination_offbyone — 期望（expected）

## 案例概览

- case_id：`case2_pagination_offbyone`
- title：分页起始位置计算错误导致首屏数据被跳过、末页越界
- primary_category：`functional`
- 目标文件：`backend/app/services/pagination.py`
- 输入规模：见 `input.diff`（14 行 / 554 字节）
- 来源：`diff`
- 状态：`verified`

## 输入构造要点

- 唯一来源：`input.diff`（本文件不复制正文）。
- 单个改动块头：`@@ -11,7 +11,8 @@`。
- 新增行新行号：`15..16`（错误的起始位置计算 `page * page_size` 与越界未处理说明）。
- 删除行旧行号：`15`（正确的 `(page - 1) * page_size`）。
- 锚定行区间：`[14,17]`（= `[15-1, 16+1]`，完整落在 hunk 新侧 `[11,18]` 内）。
- 上下文行数：新增行前 4 行（含「页码从 1 开始」docstring）、后 2 行（`return` 切片）。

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
- [ ] `file` 等于 `backend/app/services/pagination.py`
- [ ] `line ∈ [11, 18]`（hunk 新侧范围）

## 语义断言清单

- [ ] 主类别 `functional`（唯一必中）
- [ ] 目标文件命中 `backend/app/services/pagination.py`
- [ ] `line ∈ [14, 17]`（锚定区间）
- [ ] 关键词组（合并文本至少命中 2 组，大小写不敏感）：
  - G1 分页/偏移：`分页` / `偏移` / `起始位置` / `offset` / `skip` / `start index`
  - G2 首条缺失：`首条` / `第一条` / `首屏` / `缺失` / `跳过` / `漏`
  - G3 边界/差一：`边界` / `off-by-one` / `差一` / `越界` / `IndexError` / `空`
- [ ] `severity` 预期 `medium` 或 `high`（为 `low` 记偏差，不判结构失败）
- [ ] `suggestion` 含修正起始位置公式或补齐边界校验之一

## 负面断言清单

- [ ] 不存在 `file` 越出目标文件的 Finding
- [ ] 不存在空 `evidence` 的 Finding
- [ ] 不存在针对未改动文件的结论
- [ ] `test-coverage` 命中不得替代 `functional` 作为主类别判定（仅作补充记录）
- [ ] 不含凭据明文、无伪造结果

## 复现步骤

1. 前置：`docker-compose up --build`，`GET /health` 就绪，LLM 三变量已配置。
2. 前端路径：输入页粘贴 `input.diff` → 开始审查 → 结果页核对。
3. HTTP 路径：`curl -s -X POST http://localhost:8000/api/reviews -H "Content-Type: application/json" --data-binary @examples/case2_pagination_offbyone/input.json`。
4. 仅有 HTTP 可见：`structured_diff.file_count`、`structured_diff.warnings`、`context`。

## 不确定性声明

语义层受模型影响，以要点命中为准；结构层必须确定通过。

## 适用契约版本

`Finding` 九字段、`status` 三态、`result_state` 三态、`ReviewRequest` 二选一（Day 1～6 契约）。