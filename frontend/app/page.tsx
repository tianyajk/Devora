"use client";

import { ArrowRight, ChevronRight, RefreshCw } from "lucide-react";
import { Suspense } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { Sidebar, type View, views } from "@/components/sidebar";
import { ServiceCard, Summary } from "@/components/status";
import { Repositories } from "@/components/repositories";
import { HistoryTable } from "@/components/history";
import { useHealth } from "@/lib/use-health";

export default function Home() {
  return (
    <Suspense
      fallback={
        <main
          role="status"
          aria-live="polite"
          aria-busy="true"
          className="flex min-h-screen items-center justify-center px-6 text-sm text-slate-600"
        >
          正在加载页面…
        </main>
      }
    >
      <HomeContent />
    </Suspense>
  );
}

function HomeContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const param = searchParams.get("view");
  const view: View = param === "repos" || param === "history" ? param : "overview";
  const setView = (next: View) => {
    router.push(next === "overview" ? "/" : "/?view=" + next);
  };
  const { checks, busy, error, refresh } = useHealth();
  const overview = view === "overview";
  const latest = error ? undefined : checks[0];

  return (
    <div className="min-h-screen md:flex">
      <Sidebar view={view} select={setView} />
      <main className="min-w-0 flex-1">
        <div className="hidden h-16 items-center gap-3 border-b border-slate-200 bg-white px-10 text-sm md:flex">
          <span className="text-slate-500">工作台</span><ChevronRight size={15} className="text-slate-400" />
          {views[view]}
          <span className="ml-auto font-mono text-xs text-slate-500">localhost</span>
        </div>
        <div className="mx-auto max-w-6xl px-4 py-6 sm:px-8 lg:px-12 lg:py-9">
          <header className="mb-6 flex items-center justify-between">
            <h1 className="text-2xl font-bold tracking-tight lg:text-[28px]">{views[view]}</h1>
            {view !== "repos" && <button className="flex items-center gap-2 rounded-lg bg-[#3458df] px-4 py-2.5 text-sm font-medium text-white shadow-xs transition-colors hover:bg-blue-700 disabled:opacity-70"
              disabled={busy} onClick={refresh}>
              <RefreshCw size={16} className={busy ? "animate-spin" : ""} />
              {busy ? "检查中" : "立即检查"}
            </button>}
          </header>
          {view === "repos" ? <Repositories /> : overview ? (
            <>
              <Summary check={latest} error={error} />
              <h2 className="section-title">服务状态</h2>
              <div className="grid gap-5 lg:grid-cols-2">
                <ServiceCard kind="api" check={latest} error={error} />
                <ServiceCard kind="db" check={latest} error={error} />
              </div>
              <div className="section-title flex items-center justify-between">
                <h2>最近检查</h2>
                <button onClick={() => setView("history")} className="flex items-center gap-1.5 text-sm font-medium text-blue-700 hover:underline">
                  查看全部<ArrowRight size={15} />
                </button>
              </div>
            </>
          ) : (
            <p className="mb-4 text-sm text-slate-500">
              {error ? "检查请求失败，请稍后重试。" : "本页最多保留最近 20 次检查，刷新页面后清空。"}
            </p>
          )}
          {view !== "repos" && <HistoryTable checks={overview ? checks.slice(0, 3) : checks} />}
        </div>
      </main>
    </div>
  );
}
