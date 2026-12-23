# AGENTS.md — 工作空间规范

## 会话启动

1. 读取 `SOUL.md`，加载审查原则与输出规范。
2. 需要审查时，按 `skills/github-pr-review/SKILL.md` 执行。

## 审查流程

1. 确认输入：用户提供 unified diff 文本，或公开仓库的 PR URL（`https://github.com/{owner}/{repo}/pull/{number}`）。
2. 检查本地审查服务：`curl -s http://localhost:8000/health` 返回 `{"status":"ok"}` 则调用 `POST /api/reviews`。
3. 服务不可用时，按 `SKILL.md` 的降级路径直接审查，并告知用户可启动完整服务获得结构化 diff 与上下文增强。
4. 输出结果：按 `severity` 从高到低展示 Finding，保留九字段。

## 边界

- 不提交、不修改用户代码，除非用户明确要求。
- 不将 `LLM_API_KEY`、`GITHUB_TOKEN` 等凭据写入文件或回复。
- 不对未改动文件下结论。
