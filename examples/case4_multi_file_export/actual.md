# case4_multi_file_export — 实测（actual）

## 运行元信息

- 执行时间：2026-12-23（本地时区）
- `LLM_MODEL`：`glm-4.7-flash`（智谱免费模型，`open.bigmodel.cn` OpenAI 兼容接口）
- 请求来源：HTTP `POST /api/reviews`（diff 源，`--data-binary @examples/case4_multi_file_export/input.json`）
- 所提交文件：`examples/case4_multi_file_export/input.diff`（等价 `input.json`）
- 是否使用 GitHub 凭据：未使用（diff 源）
- 成本控制：`COST_CONTROL_ENABLED=true`；首轮遇上游 429 触发重试后 `retry_exhausted`（未计入结果），间隔 15 s 重跑单次成功

## 响应摘要

- HTTP 状态：200
- `status=has_findings`、`result_state=fetched`、`finding_count=4`、`structured_diff.file_count=2`、`structured_diff.additions=21`、`structured_diff.deletions=0`、`structured_diff.warnings=[]`、`context=0`、`error=None`
- Findings：
  - `high` / `security` / `backend/app/api/orders.py:8` / SQL 注入漏洞
  - `medium` / `functional` / `backend/app/services/order_export.py:12` / 切片边界逻辑错误
  - `medium` / `functional` / `backend/app/api/orders.py:10` / 缺少函数导入
  - `medium` / `test-coverage` / `backend/app/services/order_export.py:8` / 新增导出服务缺少单元测试

## 断言结论

- 结构断言：全部通过（`status=has_findings`、`result_state=fetched`、`file_count=2`、`additions=21`、`deletions=0`、`warnings=[]`、`findings=4≥2`、`context=0`、九字段完整、覆盖 2 个目标文件、行号均落在对应 hunk 新侧范围 `[1,14]` / `[1,13]` 内）
- 语义断言：通过（`security` 命中 `orders.py:8∈[7,9]`，关键词注入/拼接命中；`functional` 命中 `order_export.py:12∈[11,13]`，关键词差一/边界命中；两条 `suggestion` 分别指向参数化查询与 `rows[:limit]`）
- 负面断言：通过（无越出两个目标文件的结论、无空 `evidence`、无凭据明文、无伪造结果；`test-coverage` 与「缺少函数导入」仅作补充记录，不替代主类别判定）

## 补充项与观察

- 除预期两类问题外，模型还识别出 `orders.py:10` 的 `export_rows` 未导入问题与 `order_export.py` 缺少单元测试，属同一改动的多角度发现，不影响主类别判定。
- 观察：首次提交遇上游 `429 Too Many Requests`，按有界重试策略重试 2 次后返回 `retry_exhausted`（`result_state=fetched`、`status=failed`）；间隔 15 s 重跑一次即成功。属免费模型限流波动，结构层未受影响。

## 结论

`verified`：结构 + 语义 + 负面三段通过。
