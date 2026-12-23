# GitHub PR Review Agent — 开发计划

> 赛题：GitHub Pull Request Review — 在上下文中审查 PR 并定位风险。
> 目标：读取 PR 的 diff 与相关上下文，识别功能缺陷、安全漏洞、回归风险、关键测试覆盖缺口；每条发现说明「位置 / 触发条件 / 影响」。

## 1. 产品定位与范围

- **输入**：一个 GitHub PR（手动粘贴 diff / PR URL，或 GitHub Webhook 实时事件）。
- **处理**：拉取 diff 及改动相关的代码上下文 → LLM 结构化分析。
- **输出**：结构化 findings 列表，对齐赛题「where / trigger / impact」要求。
- **范围克制**：只做审查链路本身，不做多模型编排、插件体系、权限体系等扩展点。

## 2. 交付物清单（对齐四项评分）

| 评分项 | 权重 | 对应交付物 |
|---|---|---|
| Task Performance | 45% | 可运行的分析 pipeline + 3 个可复现案例（输入 / 期望 / 实际） |
| Reliability & Reusability | 30% | scope 参数化、重跑一致、超时/重试、幂等、成本控制、明确声明支持范围 |
| User Experience | 15% | React 输入页 + 结果页（Finding 卡片），一键启动 |
| Submission Completeness | 10% | Agent Card（输入输出规范 / 使用示例 / 依赖与配置）+ docker-compose 一键起 |

## 3. 技术栈与开发规范

- **后端**：Python 3.11 + FastAPI + Pydantic；PEP 8，`ruff` 校验。
- **LLM 接入**：OpenAI 兼容接口，通过 `LLM_BASE_URL / LLM_API_KEY / LLM_MODEL` 三变量切换厂商（GPT / Qwen / DeepSeek）。
- **前端**：React + Vite，页面路由 + 设计 token，结果以卡片列表呈现。
- **编排**：`docker-compose.yml` 一键启动前后端。
- **命名**：自解释命名，避免炫技写法；注释只写「为什么」，不复述代码。
- **最简实现**：多方案并存时，一句话说明取舍并选最简单的一个，不罗列备选。

## 4. 双接入方式

1. **手动路径**：粘贴 diff 或填 PR URL → 后端用 GitHub REST 拉 diff 与相关文件/函数上下文。
2. **实时路径**：GitHub Webhook 接收 `pull_request` 事件 → 校验签名 → 异步触发分析 → 结果回写为 PR 评论。

## 5. 核心模块与依赖方向

```
backend/app/
  main.py               # FastAPI 入口，注册路由
  api/reviews.py        # POST /api/reviews：接收 PR，返回 findings
  api/webhook.py        # POST /api/webhook/github：签名校验 + 异步触发
  core/pipeline.py      # 编排：解析 diff → 取上下文 → LLM 分析 → 汇总
  services/github.py    # GitHub REST 拉 PR diff 与相关文件/函数上下文
  services/analyzer.py  # prompt 构造 + LLM 调用 + 结构化输出解析
  schemas.py            # Finding / ReviewResult 模型
  config.py             # TOKEN、LLM key/endpoint 等环境变量
frontend/src/
  pages/ReviewPage.tsx  # 输入（PR URL / 粘贴 diff）
  components/FindingCard.tsx
  api/client.ts
examples/               # 3 个真实 PR：input.json / expected.md / 说明
docker-compose.yml
```

依赖方向：`api → core → services`；`schemas` 被全层引用；前端仅通过 REST 调用后端。

## 6. Finding 输出 schema

```json
{
  "severity": "high | medium | low",
  "category": "functional | security | regression | test-coverage",
  "file": "path/to/file",
  "line": 123,
  "title": "一句话概括",
  "trigger": "什么输入/条件会触发该问题",
  "impact": "触发后造成的影响",
  "suggestion": "修复建议",
  "evidence": "引用的上下文片段或调用链"
}
```

## 7. 开发日程（10 天基线）

| Day | 目标 | 验收 |
|---|---|---|
| 1 | 需求固化 + Agent Card 草案 + 脚手架 | compose 空壳前后端可启动 |
| 2 | GitHub REST 接入（拉 diff + 上下文）+ diff 解析 | 手动路径能拿到结构化改动 |
| 3 | Analyzer 核心（prompt + 结构化输出） | 能识别三类问题 |
| 4 | 上下文增强 + 手动路径后端联调 | `/api/reviews` 稳定返回 |
| 5 | Webhook 实时触发（签名校验、异步任务、PR 评论回写） | 真实 PR 事件端到端跑通 |
| 6 | React 前端（输入页 + 结果页 + Finding 卡片 + 触发记录） | 两条路径结果都能可视化 |
| 7 | 3 个可复现案例固化验证 | input / expected / actual 齐备并通过 |
| 8 | 可靠性与可复用性 | 重跑一致、scope 参数化、超时重试、幂等、成本控制 |
| 9 | UX + 文档 | Agent Card 定稿 + 使用示例 + 依赖配置 + 一键启动说明 |
| 10 | 缓冲 / 打磨 | 录 demo + 按评分表自检 |

## 8. 关键取舍与风险

- **检索上下文越多 ≠ 越准**：上下文过载会稀释信号，Day4 用「改动函数 + 直接调用点」限定范围。
- **误报是最大风险**：坚决要求每条 finding 附带 `evidence`，无证据不下结论，宁可少报。
- **Webhook 异步与幂等**：同一 PR 的重复事件需去重，避免重复评论与重复计费。
- **成本控制**：大 diff 需分段/截断策略，设定单次分析 token 上限。

## 9. 评分表自检（Day10 用）

- [x] 3 个案例输入/期望/实际齐全且可复现（四件套齐全；case1 `verified`、case2/3 `pending`，见 `examples/README.md`）
- [x] 每条 finding 有 where / trigger / impact + evidence（`Finding` 九字段必填，解析层校验 `evidence` 非空）
- [x] 重跑结果稳定，scope 可配置（结构层/成本层单测覆盖；scope 经 `MAX_CONTEXT_FILES`/`CONTEXT_*`/`COST_CONTROL_ENABLED` 等配置控制）
- [x] 首次使用者能照 README/Agent Card 独立导入运行（快速开始与原生运行命令已修正；后端冒烟与前端构建已执行）
- [x] 依赖与配置说明与提交版本一致（33 个变量与 `config.py`/compose 对照无缺项、默认值一致；已修正 `.env.example` 与 `VITE_API_BASE_URL` 构建期说明）

> D10 自检结论（2026-12-22）与修复清单见根 [README.md](../README.md) §8；demo 视频见 [demo/github-pr-reviewer-demo.mp4](../demo/github-pr-reviewer-demo.mp4)。