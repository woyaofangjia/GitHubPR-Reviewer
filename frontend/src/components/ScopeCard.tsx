import { FileCode2, Layers } from "lucide-react";
import type { ReviewScope } from "../types";
import { Badge } from "./ui/badge";

const CHANGE_TYPE_LABELS: Record<string, string> = {
  added: "新增",
  modified: "修改",
  deleted: "删除",
  renamed: "重命名",
};

const GRANULARITY_LABELS: Record<string, string> = {
  function: "函数级",
  file: "整文件",
};

interface ScopeCardProps {
  scope: ReviewScope;
}

/** 审查范围卡片：展示结构化 diff 文件清单与上下文覆盖/降级信息。 */
export default function ScopeCard({ scope }: ScopeCardProps) {
  const { structured, context } = scope;
  if (structured === null && context === null) {
    return null;
  }
  const contextFiles = context?.files ?? [];
  return (
    <section
      aria-label="审查范围"
      className="rounded-xl border border-border bg-card px-4 py-4 shadow-sm shadow-slate-900/5 dark:shadow-black/20"
    >
      <header className="flex flex-wrap items-center gap-x-4 gap-y-1">
        <h2 className="flex items-center gap-1.5 text-sm font-semibold">
          <FileCode2 className="h-4 w-4 text-primary" aria-hidden />
          审查范围
        </h2>
        {structured && (
          <p className="text-xs text-muted-foreground">
            改动 {structured.file_count} 个文件 ·{" "}
            <span className="text-low">+{structured.additions}</span> /{" "}
            <span className="text-high">-{structured.deletions}</span>
          </p>
        )}
        <p className="text-xs text-muted-foreground">
          上下文 {contextFiles.length} 个文件
        </p>
      </header>

      {structured && structured.files.length > 0 && (
        <ul className="mt-3 space-y-1.5">
          {structured.files.map((file) => (
            <li
              key={file.path}
              className="flex flex-wrap items-center gap-2 rounded-lg bg-muted/50 px-2.5 py-1.5 font-mono text-xs"
            >
              <span className="min-w-0 break-all text-foreground">
                {file.path}
              </span>
              <Badge variant="outline">
                {CHANGE_TYPE_LABELS[file.change_type] ?? file.change_type}
              </Badge>
              <span className="ml-auto shrink-0 text-muted-foreground">
                +{file.additions} / -{file.deletions}
              </span>
            </li>
          ))}
        </ul>
      )}

      {contextFiles.length > 0 ? (
        <ul className="mt-3 space-y-1.5 border-t border-border/60 pt-3">
          {contextFiles.map((item) => (
            <li
              key={item.file_path}
              className="flex flex-wrap items-center gap-2 text-xs"
            >
              <Layers
                className="h-3.5 w-3.5 shrink-0 text-muted-foreground"
                aria-hidden
              />
              <span className="min-w-0 break-all font-mono text-foreground">
                {item.file_path}
              </span>
              <Badge variant="outline">
                {GRANULARITY_LABELS[item.granularity] ?? item.granularity}
              </Badge>
              {!item.available && <Badge variant="medium">上下文不可用</Badge>}
              {item.degraded && <Badge variant="medium">已降级</Badge>}
            </li>
          ))}
        </ul>
      ) : (
        context !== null && (
          <p className="mt-3 border-t border-border/60 pt-3 text-xs text-muted-foreground">
            未附带代码上下文（diff 源或未启用上下文增强）
          </p>
        )
      )}
    </section>
  );
}
