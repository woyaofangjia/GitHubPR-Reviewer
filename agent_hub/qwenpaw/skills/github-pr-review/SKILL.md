---
name: github-pr-review
description: 审查 GitHub Pull Request 的 diff 或 PR URL，输出结构化 Finding。当用户要求审查 PR、review 代码改动、检查安全漏洞、回归风险或测试覆盖时使用。
---

# GitHub PR Review

## 输入

- diff 文本（unified diff，直接粘贴）
- 或 PR URL：`https://github.com/{owner}/{repo}/pull/{number}`（仅公开仓库；服务端配置 `GITHUB_TOKEN` 时支持评论回写）

二选一，不能同时提供。

## 路径一：调用审查服务（优先）

服务地址默认 `http://localhost:8000`，可用环境变量 `REVIEW_API_BASE` 覆盖。

1. 检查服务是否就绪：

```bash
curl -s http://localhost:8000/health
```

2. 提交审查：

- diff 源：先把 diff 写入 JSON 文件再提交，避免转义问题：

```bash
python -c "import json;json.dump({'diff':open('change.diff',encoding='utf-8').read()},open('payload.json','w',encoding='utf-8'),ensure_ascii=False)"
curl -s -X POST http://localhost:8000/api/reviews \
  -H "Content-Type: application/json" \
  --data-binary @payload.json
```

- PR URL 源：

```bash
curl -s -X POST http://localhost:8000/api/reviews \
  -H "Content-Type: application/json" \
  -d '{"pr_url":"https://github.com/owner/repo/pull/1"}'
```

3. 读取响应字段：`findings`、`status`、`result_state`、`structured_diff`、`context`、`error`。
   - `status`：`has_findings` / `empty` / `failed`
   - `result_state`：`fetched` / `no_changes` / `failed`
   - `status=failed` 时如实转述 `error`，不要伪造 Finding。

服务未启动时，提示用户按项目 README 启动（`docker-compose up --build`，配置 `LLM_BASE_URL`/`LLM_API_KEY`/`LLM_MODEL`），或走路径二。

## 路径二：直接审查（降级）

逐文件阅读 diff 的新增/修改行，按以下规则输出 Finding：

- `severity`：`high` / `medium` / `low`
- `category`：`functional` / `security` / `regression` / `test-coverage`
- `file`：改动文件路径
- `line`：改动 hunk 新侧行号（必须落在 hunk 范围内）
- `title`：一句话概括问题
- `trigger`：触发条件
- `impact`：影响
- `suggestion`：可执行的修复建议
- `evidence`：改动中的具体代码片段（无证据不下结论）

重点检查：
- 安全：SQL/命令/模板注入、硬编码凭据、越权
- 功能：边界条件、差一错误、空值、异常分支
- 回归：枚举/字段/接口契约变更是否同步所有消费方
- 测试覆盖：新增逻辑是否有对应测试

## 输出格式

先给概览（发现 N 条，最高 severity），再按 severity 从高到低列出每条 Finding 的九字段；末尾附 `structured_diff` 的文件清单与增删统计（若服务返回）。
