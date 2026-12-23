import { Route, Routes, Link } from "react-router-dom";
import { ArrowLeft } from "lucide-react";
import AppShell from "./components/AppShell";
import { Button } from "./components/ui/button";
import ResultsPage from "./pages/ResultsPage";
import ReviewPage from "./pages/ReviewPage";

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<ReviewPage />} />
      <Route path="/results" element={<ResultsPage />} />
      <Route path="*" element={<NotFound />} />
    </Routes>
  );
}

function NotFound() {
  return (
    <AppShell>
      <div className="mx-auto flex max-w-md flex-col items-center px-4 py-24 text-center">
        <p className="text-5xl font-bold tracking-tight text-primary">404</p>
        <p className="mt-3 text-lg font-semibold">未找到页面</p>
        <p className="mt-1 text-sm text-muted-foreground">
          该地址不存在或已被移除。
        </p>
        <Button asChild variant="outline" className="mt-6">
          <Link to="/">
            <ArrowLeft className="h-4 w-4" aria-hidden />
            返回输入页
          </Link>
        </Button>
      </div>
    </AppShell>
  );
}
