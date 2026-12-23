import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { GitPullRequest } from "lucide-react";
import ThemeToggle from "./ThemeToggle";

/** 全局壳层：顶部导航 + 内容区 + 页脚，两页共用。 */
export default function AppShell({ children }: { children: ReactNode }) {
  return (
    <div className="flex min-h-screen flex-col">
      <header className="sticky top-0 z-20 border-b border-border/60 bg-background/75 backdrop-blur-md">
        <div className="mx-auto flex h-14 w-full max-w-5xl items-center justify-between px-4 sm:px-6">
          <Link
            to="/"
            className="inline-flex items-center gap-2.5 rounded-lg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-gradient-to-br from-primary to-violet-500 text-primary-foreground shadow-sm shadow-primary/30">
              <GitPullRequest className="h-4 w-4" />
            </span>
            <span className="text-sm font-semibold tracking-tight">
              PR Review Agent
            </span>
          </Link>
          <ThemeToggle />
        </div>
      </header>
      <main className="flex-1">{children}</main>
      <footer className="border-t border-border/60 py-5 text-center text-xs text-muted-foreground">
        GitHub PR Review Agent · 结构化 findings（where / trigger / impact）
      </footer>
    </div>
  );
}
