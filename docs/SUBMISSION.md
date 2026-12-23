# Agent Card 共创赛道 — 提交材料

## 1. 作品链接

- 魔搭 AgentHub（QwenPaw 分类）：https://www.modelscope.cn/agents/LookingForAJob/github-pr-reviewer
- GitHub 仓库：https://github.com/woyaofangjia/GitHubPR-Reviewer

## 2. 社区介绍帖链接

- 待发布后填写：`<帖子链接>`

## 3. 可复现案例（3 个）

**统一前置条件**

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

### 案例一：SQL 注入审查（case1_sql_injection）

- **要解决的问题**：`search_users` 把原本的参数化查询改成了字符串拼接并直接执行，用户输入可注入 SQL，需要识别为安全漏洞并给出参数化修复建议。
- **输入**：[examples/case1_sql_injection/input.diff](../examples/case1_sql_injection/input.diff)（19 行 / 689 字节，单个改动块 `@@ -6,9 +6,12 @@`，目标文件 `backend/app/services/user_search.py`；等价请求体 `examples/case1_sql_injection/input.json`）。
- **操作步骤**：启动服务并配置 LLM 三变量；执行上方 curl 命令提交 `input.json`（或前端粘贴 `input.diff`）；查看响应 JSON 或结果页。
- **预期结果**：HTTP 200；`status=has_findings`、`result_state=fetched`、`structured_diff.file_count=1`、`warnings=[]`、`context=[]`；`findings≥1`；主 Finding `category=security`、`file=backend/app/services/user_search.py`、`line∈[8,14]`；`suggestion` 指向参数化查询。
- **实际运行结果**：`status=has_findings`、`result_state=fetched`、`finding_count=3`、`file_count=1`、`context=[]`；主 Finding 为 `high` / `security` / `backend/app/services/user_search.py:9`（SQL 注入，命中注入与拼接关键词）；结构、语义、负面断言全部通过。完整记录见 [examples/case1_sql_injection/actual.md](../examples/case1_sql_injection/actual.md)。

### 案例二：分页差一（case2_pagination_offbyone）

- **要解决的问题**：分页起始位置由 `(page - 1) * page_size` 改成 `page * page_size`，导致首屏第一条数据被跳过、末页越界，需要识别为功能缺陷并给出正确公式或边界校验。
- **输入**：[examples/case2_pagination_offbyone/input.diff](../examples/case2_pagination_offbyone/input.diff)（14 行 / 554 字节，单个改动块 `@@ -11,7 +11,8 @@`，目标文件 `backend/app/services/pagination.py`；等价请求体 `examples/case2_pagination_offbyone/input.json`）。
- **操作步骤**：同上，执行 curl 提交 `examples/case2_pagination_offbyone/input.json`（或前端粘贴 `input.diff`）。
- **预期结果**：HTTP 200；`status=has_findings`、`result_state=fetched`、`file_count=1`、`context=[]`；`findings≥1`；主 Finding `category=functional`、`file=backend/app/services/pagination.py`、`line∈[14,17]`；`suggestion` 给出 `(page - 1) * page_size` 或补齐越界校验。
- **实际运行结果**：`glm-4.7-flash` 返回 `status=has_findings`、`result_state=fetched`、`finding_count=1`、`file_count=1`；Finding 为 `high` / `functional` / `backend/app/services/pagination.py:15`（分页偏移差一），`suggestion` 给出 `(page - 1) * page_size`，断言通过。同批次 `glm-4.5-flash`（line=15）与 `glm-4-flash-250414`（line=16）复测同样通过。完整记录见 [examples/case2_pagination_offbyone/actual.md](../examples/case2_pagination_offbyone/actual.md)。

### 案例三：多文件订单导出（case4_multi_file_export）

- **要解决的问题**：新增订单导出接口在 `orders.py` 中拼接 SQL 查询，并在新文件 `order_export.py` 中用 `rows[: limit - 1]` 导致少返回一条；需要在一次审查中跨两个文件给出多条 Finding。
- **输入**：[examples/case4_multi_file_export/input.diff](../examples/case4_multi_file_export/input.diff)（38 行 / 1085 字节，2 个文件：`backend/app/api/orders.py` 与 `backend/app/services/order_export.py`；等价请求体 `examples/case4_multi_file_export/input.json`）。
- **操作步骤**：同上，执行 curl 提交 `examples/case4_multi_file_export/input.json`（或前端粘贴 `input.diff`）。
- **预期结果**：HTTP 200；`status=has_findings`、`result_state=fetched`、`structured_diff.file_count=2`、`additions=21`、`deletions=0`、`warnings=[]`、`context=[]`；`findings≥2` 且覆盖 2 个文件；至少 1 条 `security` 命中 `orders.py` 且 `line∈[7,9]`，至少 1 条 `functional` 命中 `order_export.py` 且 `line∈[11,13]`。
- **实际运行结果**：HTTP 200；`status=has_findings`、`result_state=fetched`、`finding_count=4`、`file_count=2`、`additions=21`、`deletions=0`、`context=[]`；4 条 Finding 分别为 `high/security/backend/app/api/orders.py:8`（SQL 注入）、`medium/functional/backend/app/services/order_export.py:12`（切片边界少一条）、`medium/functional/backend/app/api/orders.py:10`（缺少函数导入）、`medium/test-coverage/backend/app/services/order_export.py:8`（缺少单元测试）；覆盖 2 个文件，结构、语义、负面断言全部通过。首次提交遇上游 429 限流、重试耗尽后间隔 15 秒重跑成功，属免费模型限流波动。完整记录见 [examples/case4_multi_file_export/actual.md](../examples/case4_multi_file_export/actual.md)。

---

## 附：社区介绍帖正文草稿

**标题**：GitHub PR Reviewer：可复现的结构化 PR 审查 Agent

**正文**：

GitHub PR Reviewer 是一个面向 Pull Request 的自动代码审查 Agent。输入一段 unified diff 或一个公开仓库的 PR URL，它会解析改动范围、调用 OpenAI 兼容大模型，输出「功能缺陷 / 安全漏洞 / 回归风险 / 测试覆盖」四类结构化 Finding（九字段：severity、category、file、line、title、trigger、impact、suggestion、evidence），每条结论都附代码证据与可执行修复建议。

主要能力：
- 手动审查：`POST /api/reviews`，`pr_url` 或 `diff` 二选一。
- 实时审查：`POST /api/webhook/github`，接收 GitHub `pull_request` 的 `opened`/`synchronize` 事件，幂等去重并回写 PR 评论。
- 可靠性：有界重试、总超时预算、大 diff 分段/裁剪/截断、调用与 token 预算。
- 前端：React + Vite 输入页与结果页，展示发现列表、审查范围与告警。

快速启动：

```bash
git clone https://github.com/woyaofangjia/GitHubPR-Reviewer.git
cd GitHubPR-Reviewer
cp .env.example .env   # 填 LLM_BASE_URL / LLM_API_KEY / LLM_MODEL
docker-compose up --build
```

项目内置 4 个可复现案例（本贴附 3 个），结构层结果与模型无关，语义层随所接入模型波动。

- GitHub：https://github.com/woyaofangjia/GitHubPR-Reviewer
- AgentHub（QwenPaw）：https://www.modelscope.cn/agents/LookingForAJob/github-pr-reviewer
- 演示视频：仓库 `demo/github-pr-reviewer-demo.mp4`
