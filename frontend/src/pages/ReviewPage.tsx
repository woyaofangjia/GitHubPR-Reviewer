import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { motion } from "framer-motion";
import {
  FileDiff,
  Layers,
  Link2,
  ListChecks,
  Loader2,
  Sparkles,
  type LucideIcon,
} from "lucide-react";
import { checkHealth, submitReview } from "../api/client";
import AppShell from "../components/AppShell";
import StatusNotice from "../components/StatusNotice";
import { Button } from "../components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "../components/ui/card";
import { Input, Textarea } from "../components/ui/input";
import { buildReviewRequest, validateSource } from "../review/sourceInput";
import { resolveReviewView } from "../review/reviewView";

const FEATURES: { icon: LucideIcon; title: string; desc: string }[] = [
  { icon: FileDiff, title: "改动解析", desc: "解析 PR diff 与变更范围" },
  { icon: Layers, title: "上下文增强", desc: "拉取改动函数与调用点" },
  { icon: ListChecks, title: "结构化发现", desc: "位置 / 触发条件 / 影响 + 证据" },
];

export default function ReviewPage() {
  const navigate = useNavigate();
  const [prUrl, setPrUrl] = useState("");
  const [diffText, setDiffText] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [formMessage, setFormMessage] = useState<string | null>(null);

  // PR 形态即时提示：可疑仍允许提交，把判定权交后端
  const prCheck = validateSource(prUrl, "");
  const prSuspicious = prCheck.kind === "pr_url" && prCheck.suspicious;

  async function handleSubmit() {
    if (submitting) {
      return;
    }
    setFormMessage(null);
    setSubmitting(true);
    try {
      const reachable = await checkHealth();
      if (!reachable) {
        setFormMessage("服务不可用：无法连接后端，请确认服务已启动");
        return;
      }
      const source = validateSource(prUrl, diffText);
      if (source.kind === "invalid") {
        setFormMessage(source.message);
        return;
      }
      const outcome = await submitReview(buildReviewRequest(source));
      const view = resolveReviewView(outcome);
      navigate("/results", { state: { view } });
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <AppShell>
      <div className="mx-auto w-full max-w-3xl px-4 pb-16 pt-10 sm:px-6 sm:pt-14">
        <motion.section
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.3 }}
        >
          <span className="inline-flex items-center gap-1.5 rounded-full border border-primary/20 bg-accent px-3 py-1 text-xs font-medium text-accent-foreground">
            <Sparkles className="h-3.5 w-3.5" aria-hidden />
            AI Code Review
          </span>
          <h1 className="mt-4 text-3xl font-bold tracking-tight sm:text-4xl">
            GitHub PR Review{" "}
            <span className="bg-gradient-to-r from-primary to-violet-500 bg-clip-text text-transparent">
              Agent
            </span>
          </h1>
          <p className="mt-3 text-base leading-relaxed text-muted-foreground">
            填写 PR URL 或粘贴 diff（二选一），提交后可在结果页查看审查发现。
          </p>
        </motion.section>

        <motion.div
          initial={{ opacity: 0, y: 14 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.35, delay: 0.08 }}
        >
          <Card className="mt-8">
            <CardHeader className="border-b border-border/60">
              <CardTitle className="flex items-center gap-2">
                <Sparkles className="h-4 w-4 text-primary" aria-hidden />
                提交审查
              </CardTitle>
              <CardDescription>
                识别功能缺陷、安全漏洞、回归风险与测试覆盖缺口。
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-5 pt-6">
              <label className="block space-y-2">
                <span className="flex items-center gap-1.5 text-sm font-medium">
                  <Link2 className="h-3.5 w-3.5 text-muted-foreground" aria-hidden />
                  PR URL
                </span>
                <Input
                  type="url"
                  placeholder="https://github.com/owner/repo/pull/1"
                  value={prUrl}
                  onChange={(event) => setPrUrl(event.target.value)}
                />
              </label>
              {prSuspicious && (
                <StatusNotice
                  tone="warning"
                  title="疑似非 GitHub PR 地址（仍可提交，由后端判定）"
                />
              )}

              <div className="relative py-1">
                <div className="absolute inset-0 flex items-center" aria-hidden>
                  <span className="w-full border-t border-border" />
                </div>
                <div className="relative flex justify-center">
                  <span className="bg-card px-3 text-xs text-muted-foreground">
                    或
                  </span>
                </div>
              </div>

              <label className="block space-y-2">
                <span className="flex items-center gap-1.5 text-sm font-medium">
                  <FileDiff className="h-3.5 w-3.5 text-muted-foreground" aria-hidden />
                  或粘贴 diff
                </span>
                <Textarea
                  rows={10}
                  placeholder="diff --git a/... b/..."
                  value={diffText}
                  onChange={(event) => setDiffText(event.target.value)}
                />
              </label>

              {formMessage && <StatusNotice tone="error" title={formMessage} />}

              <Button
                type="button"
                size="lg"
                className="w-full"
                onClick={handleSubmit}
                disabled={submitting}
              >
                {submitting ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" aria-hidden />
                    审查中…
                  </>
                ) : (
                  <>
                    <Sparkles className="h-4 w-4" aria-hidden />
                    开始审查
                  </>
                )}
              </Button>
            </CardContent>
          </Card>
        </motion.div>

        <div className="mt-8 grid gap-3 sm:grid-cols-3">
          {FEATURES.map(({ icon: Icon, title, desc }) => (
            <div
              key={title}
              className="flex items-start gap-3 rounded-xl border border-border/70 bg-card/60 p-4 backdrop-blur-sm"
            >
              <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-accent text-accent-foreground">
                <Icon className="h-4 w-4" aria-hidden />
              </span>
              <div>
                <p className="text-sm font-medium">{title}</p>
                <p className="mt-0.5 text-xs text-muted-foreground">{desc}</p>
              </div>
            </div>
          ))}
        </div>
      </div>
    </AppShell>
  );
}
