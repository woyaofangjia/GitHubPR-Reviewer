# 可复现案例材料 — GitHub PR Reviewer

作品链接：https://www.modelscope.cn/agents/LookingForAJob/github-pr-reviewer
GitHub 仓库：https://github.com/woyaofangjia/GitHubPR-Reviewer

## 统一前置条件

- 环境：Docker + Docker Compose。
- 启动：`cp .env.example .env`，填写 `LLM_BASE_URL`（https）、`LLM_API_KEY`、`LLM_MODEL` 三项；执行 `docker-compose up --build`。
- 就绪检查：`GET http://localhost:8000/health` 返回 `{"status":"ok"}`。
- 提交方式（HTTP 路径，推荐）：

```bash
curl -s -X POST http://localhost:8000/api/reviews \
  -H "Content-Type: application/json" \
  --data-binary @examples/<case>/input.json
```

- 前端路径：打开 `http://localhost:5173`，把 `input.diff` 全文粘贴到 diff 输入框，点击「开始审查」。
- 说明：结构层（`file_count`、`context`、九字段、行号落在 hunk 内）与模型无关，每次一致；语义层（类别、措辞、具体行号）随所接入模型波动。以下实测使用 `glm-4.7-flash`（智谱 OpenAI 兼容接口）。

## 案例一：SQL 注入审查（case1_sql_injection）

- **要解决的问题**：`search_users` 把原本的参数化查询改成了字符串拼接并直接执行，用户输入可注入 SQL，需要识别为安全漏洞并给出参数化修复建议。
- **输入**：`examples/case1_sql_injection/input.diff`（19 行 / 689 字节，单个改动块 `@@ -6,9 +6,12 @@`，目标文件 `backend/app/services/user_search.py`；等价请求体 `examples/case1_sql_injection/input.json`）。
- **操作步骤**：启动服务并配置 LLM 三变量；执行上方 curl 命令提交 `examples/case1_sql_injection/input.json`（或前端粘贴 `input.diff`）；查看响应 JSON 或结果页。
- **预期结果**：HTTP 200；`status=has_findings`、`result_state=fetched`、`structured_diff.file_count=1`、`warnings=[]`、`context=[]`；`findings≥1`；主 Finding `category=security`、`file=backend/app/services/user_search.py`、`line∈[8,14]`；`suggestion` 指向参数化查询。
- **实际运行结果**：`status=has_findings`、`result_state=fetched`、`finding_count=3`、`file_count=1`、`context=[]`；主 Finding 为 `high` / `security` / `backend/app/services/user_search.py:9`（SQL 注入，命中注入与拼接关键词）；结构、语义、负面断言全部通过。

## 案例二：分页差一（case2_pagination_offbyone）

- **要解决的问题**：分页起始位置由 `(page - 1) * page_size` 改成 `page * page_size`，导致首屏第一条数据被跳过、末页越界，需要识别为功能缺陷并给出正确公式或边界校验。
- **输入**：`examples/case2_pagination_offbyone/input.diff`（14 行 / 554 字节，单个改动块 `@@ -11,7 +11,8 @@`，目标文件 `backend/app/services/pagination.py`；等价请求体 `examples/case2_pagination_offbyone/input.json`）。
- **操作步骤**：同上，执行 curl 提交 `examples/case2_pagination_offbyone/input.json`（或前端粘贴 `input.diff`）。
- **预期结果**：HTTP 200；`status=has_findings`、`result_state=fetched`、`file_count=1`、`context=[]`；`findings≥1`；主 Finding `category=functional`、`file=backend/app/services/pagination.py`、`line∈[14,17]`；`suggestion` 给出 `(page - 1) * page_size` 或补齐越界校验。
- **实际运行结果**：`glm-4.7-flash` 返回 `status=has_findings`、`result_state=fetched`、`finding_count=1`、`file_count=1`；Finding 为 `high` / `functional` / `backend/app/services/pagination.py:15`（分页偏移差一），`suggestion` 给出 `(page - 1) * page_size`，断言通过。同批次 `glm-4.5-flash`（line=15）与 `glm-4-flash-250414`（line=16）复测同样通过。

## 案例三：多文件订单导出（case4_multi_file_export）

- **要解决的问题**：新增订单导出接口在 `orders.py` 中拼接 SQL 查询，并在新文件 `order_export.py` 中用 `rows[: limit - 1]` 导致少返回一条；需要在一次审查中跨两个文件给出多条 Finding。
- **输入**：`examples/case4_multi_file_export/input.diff`（38 行 / 1085 字节，2 个文件：`backend/app/api/orders.py` 与 `backend/app/services/order_export.py`；等价请求体 `examples/case4_multi_file_export/input.json`）。
- **操作步骤**：同上，执行 curl 提交 `examples/case4_multi_file_export/input.json`（或前端粘贴 `input.diff`）。
- **预期结果**：HTTP 200；`status=has_findings`、`result_state=fetched`、`structured_diff.file_count=2`、`additions=21`、`deletions=0`、`warnings=[]`、`context=[]`；`findings≥2` 且覆盖 2 个文件；至少 1 条 `security` 命中 `orders.py` 且 `line∈[7,9]`，至少 1 条 `functional` 命中 `order_export.py` 且 `line∈[11,13]`。
- **实际运行结果**：HTTP 200；`status=has_findings`、`result_state=fetched`、`finding_count=4`、`file_count=2`、`additions=21`、`deletions=0`、`context=[]`；4 条 Finding 分别为 `high/security/backend/app/api/orders.py:8`（SQL 注入）、`medium/functional/backend/app/services/order_export.py:12`（切片边界少一条）、`medium/functional/backend/app/api/orders.py:10`（缺少函数导入）、`medium/test-coverage/backend/app/services/order_export.py:8`（缺少单元测试）；覆盖 2 个文件，结构、语义、负面断言全部通过。首次提交遇上游 429 限流、重试耗尽后间隔 15 秒重跑成功，属免费模型限流波动。

## 附件说明

`examples/` 下每个案例包含四个文件：`input.diff`（输入）、`input.json`（HTTP 请求体）、`expected.md`（预期断言）、`actual.md`（实测记录）。
