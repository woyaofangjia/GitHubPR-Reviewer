---
name: github-pr-reviewer
description: 审查 GitHub Pull Request 改动，输出功能缺陷/安全漏洞/回归风险/测试覆盖四类结构化 Finding
framework: qwenpaw
license: Apache License 2.0
system_files:
  - SOUL.md
  - AGENTS.md
skills:
  - name: github-pr-review
    description: 审查 diff 或 PR URL，输出九字段结构化 Finding（severity/category/file/line/title/trigger/impact/suggestion/evidence）
---

# github-pr-reviewer

> 审查 GitHub Pull Request 改动，输出结构化审查发现

## 它能做什么

- 审查粘贴的 unified diff 或公开仓库 PR URL，产出四类 Finding：功能缺陷、安全漏洞、回归风险、测试覆盖。
- 每条 Finding 九字段齐全，行号落在改动 hunk 新侧范围内，无证据不下结论。
- 优先调用已部署的审查服务（FastAPI 后端），服务不可用时按同一规范直接审查。

## 快速使用

1. 安装 ModelScope CLI：

```bash
pip install --upgrade modelscope-hub
```

2. 从 Agent Hub 下载模板并安装到 QwenPaw 本地工作区：

```bash
modelscope agent install -r <owner>/github-pr-reviewer
```

3. 如需完整审查服务（结构化 diff 解析、函数级上下文增强、Webhook、评论回写），克隆并启动项目：

```bash
git clone https://github.com/woyaofangjia/GitHubPR-Reviewer.git
cd GitHubPR-Reviewer
cp .env.example .env   # 填 LLM_BASE_URL / LLM_API_KEY / LLM_MODEL
docker-compose up --build
```

服务地址 `http://localhost:8000`，接口文档 `/docs`。

## 适用场景

| 场景 | 说明 |
|---|---|
| PR 代码审查 | 粘贴 diff 或给出 PR URL，快速定位高危改动 |
| 安全自查 | 识别 SQL 注入等注入类问题并给出参数化修复建议 |
| 回归风险检查 | 枚举/契约变更未同步消费方时给出回归提示 |
| 测试缺口 | 新增逻辑缺少对应测试时提示补充 |

## 可复现案例

- `case1_sql_injection`：用户输入拼接进 SQL，识别为 `security`。
- `case2_pagination_offbyone`：分页偏移差一，识别为 `functional`。
- `case4_multi_file_export`：多文件订单导出，同时命中 SQL 注入与边界差一。

完整输入、预期与实测记录见 GitHub 仓库 `examples/` 目录。
