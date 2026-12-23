import * as React from "react";
import { cn } from "../../lib/utils";

const fieldBase =
  "w-full rounded-xl border border-input bg-card text-sm text-foreground shadow-sm transition placeholder:text-muted-foreground/70 focus-visible:border-ring focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring/30";

export function Input({
  className,
  ...props
}: React.InputHTMLAttributes<HTMLInputElement>) {
  return (
    <input className={cn(fieldBase, "h-11 px-3.5", className)} {...props} />
  );
}

export function Textarea({
  className,
  ...props
}: React.TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return (
    <textarea
      className={cn(
        fieldBase,
        "resize-y px-3.5 py-3 font-mono text-xs leading-relaxed",
        className
      )}
      {...props}
    />
  );
}
