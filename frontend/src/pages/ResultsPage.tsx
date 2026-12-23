import { useEffect, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { motion } from "framer-motion";
import { ArrowLeft, ListChecks, ShieldAlert, TriangleAlert, Info } from "lucide-react";
import { checkHealth } from "../api/client";
import AppShell from "../components/AppShell";
import FindingCard from "../components/FindingCard";
import ScopeCard from "../components/ScopeCard";
import StatusNotice from "../components/StatusNotice";
import { Button } from "../components/ui/button";
import { parseReviewView } from "../review/reviewView";
import type { Finding } from "../types";

const SEVERITY_STATS = [
  { key: "high", label: "high", icon: ShieldAlert, tone: "text-high" },
  { key: "medium", label: "medium", icon: TriangleAlert, tone: "text-medium" },
  { key: "low", label: "low", icon: Info, tone: "text-low" },
] as const;

function countBySeverity(findings: Finding[], severity: string): number {
  return findings.filter((item) => item.severity === severity).length;
}

export default function ResultsPage() {
  const location = useLocation();
  const routerState = location.state as { view?: unknown } | null;
  const view = parseReviewView(routerState?.view);
  const [reachable, setReachable] = useState(true);

  useEffect(() => {
    let active = true;
    checkHealth().then((ok) => {
      if (active) {
        setReachable(ok);
      }
    });
    return () => {
      active = false;
    };
  }, []);

  return (
    <AppShell>
      <div className="mx-auto w-full max-w-4xl px-4 pb-16 pt-10 sm:px-6 sm:pt-12">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <span className="inline-flex items-center gap-1.5 rounded-full border border-primary/20 bg-accent px-3 py-1 text-xs font-medium text-accent-foreground">
              <ListChecks className="h-3.5 w-3.5" aria-hidden />
              Review Report
            </span>
            <h1 className="mt-3 text-2xl font-bold tracking-tight sm:text-3xl">
              审查结果
            </h1>
            <p className="mt-1.5 text-sm text-muted-foreground">
              每条发现包含位置、触发条件与影响，并附证据引用。
            </p>
          </div>
          <Button asChild variant="outline" size="sm">
            <Link to="/">
              <ArrowLeft className="h-4 w-4" aria-hidden />
              返回输入页
            </Link>
          </Button>
        </div>

        <div className="mt-8 space-y-4">
          {!reachable && (
            <StatusNotice
              tone="error"
              title="服务不可用：无法连接后端，请确认服务已启动"
            />
          )}
          {view === null ? (
            <StatusNotice
              tone="info"
              title="尚未提交审查，请返回输入页提交 PR URL 或 diff"
            />
          ) : (
            <>
              {view.warnings.length > 0 && (
                <StatusNotice
                  tone="warning"
                  title={`审查告警（${view.warnings.length} 条）`}
                  detail={view.warnings.join("\n")}
                />
              )}
              <ScopeCard scope={view.scope} />
              {view.state === "has_findings" ? (
                <motion.div
                  initial={{ opacity: 0, y: 8 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ duration: 0.3 }}
                >
                  <div className="mb-5 grid grid-cols-2 gap-3 sm:grid-cols-4">
                    <div className="rounded-xl border border-border bg-card px-4 py-3 shadow-sm shadow-slate-900/5 dark:shadow-black/20">
                      <p className="text-xs text-muted-foreground">发现总数</p>
                      <p className="mt-1 text-2xl font-semibold tracking-tight">
                        {view.findings.length}
                      </p>
                    </div>
                    {SEVERITY_STATS.map(({ key, label, icon: Icon, tone }) => (
                      <div
                        key={key}
                        className="rounded-xl border border-border bg-card px-4 py-3 shadow-sm shadow-slate-900/5 dark:shadow-black/20"
                      >
                        <p className={`flex items-center gap-1.5 text-xs ${tone}`}>
                          <Icon className="h-3.5 w-3.5" aria-hidden />
                          {label}
                        </p>
                        <p className="mt-1 text-2xl font-semibold tracking-tight">
                          {countBySeverity(view.findings, key)}
                        </p>
                      </div>
                    ))}
                  </div>
                  <div className="space-y-4">
                    {view.findings.map((finding, index) => (
                      <FindingCard key={index} finding={finding} index={index} />
                    ))}
                  </div>
                </motion.div>
              ) : view.state === "empty" ? (
                <StatusNotice
                  tone="warning"
                  title="本次改动未发现需要报告的问题"
                  detail={view.reason}
                />
              ) : (
                <StatusNotice
                  tone="error"
                  title={view.state === "failed" ? "审查失败" : "服务不可用"}
                  detail={view.reason}
                />
              )}
            </>
          )}
        </div>
      </div>
    </AppShell>
  );
}
