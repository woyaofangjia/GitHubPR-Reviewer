import { CircleAlert, Info, TriangleAlert, type LucideIcon } from "lucide-react";
import { cn } from "../lib/utils";

interface StatusNoticeProps {
  tone: "info" | "warning" | "error";
  title: string;
  detail?: string;
}

const TONE_STYLES: Record<
  StatusNoticeProps["tone"],
  { icon: LucideIcon; box: string; title: string }
> = {
  info: {
    icon: Info,
    box: "border-info/25 bg-info-soft",
    title: "text-info",
  },
  warning: {
    icon: TriangleAlert,
    box: "border-medium/25 bg-medium-soft",
    title: "text-medium",
  },
  error: {
    icon: CircleAlert,
    box: "border-high/25 bg-high-soft",
    title: "text-high",
  },
};

/** 统一状态提示块，仅呈现调用方传入的最终文案（纯展示）。 */
export default function StatusNotice({
  tone,
  title,
  detail,
}: StatusNoticeProps) {
  const style = TONE_STYLES[tone];
  const Icon = style.icon;
  return (
    <div
      role={tone === "error" ? "alert" : "status"}
      className={cn("flex items-start gap-3 rounded-xl border px-4 py-3", style.box)}
    >
      <Icon className={cn("mt-0.5 h-4 w-4 shrink-0", style.title)} aria-hidden />
      <div className="min-w-0">
        <p className={cn("text-sm font-medium", style.title)}>{title}</p>
        {detail && (
          <p className="mt-1 whitespace-pre-wrap break-words text-sm text-foreground/80">
            {detail}
          </p>
        )}
      </div>
    </div>
  );
}
