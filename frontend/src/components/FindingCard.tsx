import { motion } from "framer-motion";
import {
  Bug,
  FileCode2,
  FlaskConical,
  Lightbulb,
  Quote,
  RotateCcw,
  ShieldAlert,
  Tag,
  TriangleAlert,
  Zap,
  type LucideIcon,
} from "lucide-react";
import type { Finding } from "../types";
import { Badge } from "./ui/badge";

interface FindingCardProps {
  finding: Finding;
  index?: number;
}

const SEVERITIES = ["high", "medium", "low"] as const;

const SEVERITY_ACCENT: Record<string, string> = {
  high: "before:bg-high",
  medium: "before:bg-medium",
  low: "before:bg-low",
};

const CATEGORY_ICONS: Record<string, LucideIcon> = {
  functional: Bug,
  security: ShieldAlert,
  regression: RotateCcw,
  "test-coverage": FlaskConical,
};

function displayText(value: string): string {
  const text = typeof value === "string" ? value : "";
  return text.trim().length > 0 ? text : "（未提供）";
}

function isMissing(value: string): boolean {
  return typeof value !== "string" || value.trim().length === 0;
}

/** 单条 Finding 展示卡片，字段语义与后端 schemas.py 对齐；字段异常时兜底占位。 */
export default function FindingCard({ finding, index = 0 }: FindingCardProps) {
  const severityValid = SEVERITIES.includes(
    finding.severity as (typeof SEVERITIES)[number]
  );
  const severityLabel = severityValid ? finding.severity : "（未提供）";
  const hasValidLocation =
    typeof finding.file === "string" &&
    finding.file.trim().length > 0 &&
    Number.isInteger(finding.line) &&
    finding.line > 0;
  const location = hasValidLocation
    ? `${finding.file}:${finding.line}`
    : "（未提供）";
  const CategoryIcon =
    CATEGORY_ICONS[finding.category as string] ?? Tag;

  const details = [
    { label: "触发条件", icon: Zap, value: finding.trigger },
    { label: "影响", icon: TriangleAlert, value: finding.impact },
    { label: "修复建议", icon: Lightbulb, value: finding.suggestion },
  ];

  return (
    <motion.article
      initial={{ opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.28, delay: Math.min(index, 8) * 0.05 }}
      className={`relative overflow-hidden rounded-2xl border border-border bg-card p-5 shadow-sm shadow-slate-900/5 transition-shadow hover:shadow-md dark:shadow-black/20 before:absolute before:inset-y-0 before:left-0 before:w-1 ${
        severityValid ? SEVERITY_ACCENT[finding.severity] : "before:bg-border"
      }`}
    >
      <header className="flex flex-wrap items-center gap-2">
        <Badge variant={severityValid ? finding.severity : "default"}>
          <span className="h-1.5 w-1.5 rounded-full bg-current" aria-hidden />
          {severityLabel}
        </Badge>
        <Badge variant="outline">
          <CategoryIcon className="h-3.5 w-3.5" aria-hidden />
          {displayText(finding.category)}
        </Badge>
        <span
          className={`ml-auto inline-flex items-center gap-1.5 rounded-md px-2 py-1 font-mono text-xs ${
            hasValidLocation
              ? "bg-muted text-muted-foreground"
              : "text-muted-foreground"
          }`}
        >
          <FileCode2 className="h-3.5 w-3.5 shrink-0" aria-hidden />
          {location}
        </span>
      </header>

      <h3 className="mt-3 text-base font-semibold leading-snug tracking-tight">
        {displayText(finding.title)}
      </h3>

      <div className="mt-4 space-y-3">
        {details.map(({ label, icon: Icon, value }) => (
          <div key={label} className="flex items-start gap-3">
            <span className="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-md bg-muted text-muted-foreground">
              <Icon className="h-3.5 w-3.5" aria-hidden />
            </span>
            <div className="min-w-0 flex-1">
              <p className="text-xs font-medium text-muted-foreground">{label}</p>
              <p
                className={`mt-0.5 whitespace-pre-wrap break-words text-sm leading-relaxed ${
                  isMissing(value) ? "text-muted-foreground" : "text-foreground"
                }`}
              >
                {displayText(value)}
              </p>
            </div>
          </div>
        ))}

        <div className="flex items-start gap-3">
          <span className="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-md bg-muted text-muted-foreground">
            <Quote className="h-3.5 w-3.5" aria-hidden />
          </span>
          <div className="min-w-0 flex-1">
            <p className="text-xs font-medium text-muted-foreground">证据</p>
            <pre className="mt-1.5 max-h-52 overflow-y-auto whitespace-pre-wrap break-words rounded-lg border border-border/70 bg-muted/60 p-3 font-mono text-xs leading-relaxed text-foreground/90">
              {displayText(finding.evidence)}
            </pre>
          </div>
        </div>
      </div>
    </motion.article>
  );
}
