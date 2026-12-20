"use client";

import { AlertCircle, ArrowLeft, ChevronRight, FolderGit2, RefreshCw } from "lucide-react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { ActivityList } from "@/components/activity-list";
import { Sidebar, type View } from "@/components/sidebar";
import { isKind, type Kind } from "@/lib/activity";
import { getRepo, type Repo } from "@/lib/repos";

const TABS: [Kind, string][] = [
  ["issues", "Issues"],
  ["pull-requests", "Pull Requests"],
  ["ci", "CI"],
];

function SectionWorkspace({ repoId, section }: { repoId: string; section: string }) {
  const [repo, setRepo] = useState<Repo | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);
  const valid = isKind(section);

  useEffect(() => {
    if (!valid) return;
    let active = true;
    getRepo(repoId).then(
      (data) => {
        if (active) setRepo(data);
      },
      (err: unknown) => {
        if (active) setError(err instanceof Error && err.message ? err.message : "加载仓库信息失败，请重试");
      },
    );
    return () => {
      active = false;
    };
  }, [repoId, attempt, valid]);

  if (!valid) {
    return (
      <div
        role="alert"
        className="panel flex items-start gap-3 border-rose-200 bg-rose-50/50 p-5 text-sm text-rose-700"
      >
        <AlertCircle size={18} className="mt-0.5 shrink-0 text-rose-600" aria-hidden />
        <p>无效的模块路径，请返回仓库工作台选择 Issues、Pull Requests 或 CI。</p>
      </div>
    );
  }
  if (error) {
    return (
      <div
        role="alert"
        className="panel flex flex-col gap-4 border-rose-200 bg-rose-50/50 p-5 sm:flex-row sm:items-center sm:justify-between"
      >
        <div className="flex min-w-0 items-start gap-3">
          <AlertCircle size={20} className="mt-0.5 shrink-0 text-rose-600" aria-hidden />
          <div className="min-w-0">
            <p className="font-semibold text-rose-900">无法加载仓库信息</p>
            <p className="mt-1 text-sm text-rose-700 [overflow-wrap:anywhere]">{error}</p>
          </div>
        </div>
        <button
          type="button"
          onClick={() => {
            setError(null);
            setAttempt((n) => n + 1);
          }}
          className="inline-flex shrink-0 items-center justify-center gap-2 rounded-lg bg-[#3458df] px-4 py-2 text-sm font-medium text-white shadow-xs hover:bg-blue-700"
        >
          <RefreshCw size={15} aria-hidden />
          重试
        </button>
      </div>
    );
  }
  if (!repo) {
    return (
      <div role="status" aria-busy="true" className="panel flex items-center gap-3 p-6 text-sm text-slate-600">
        <RefreshCw size={17} className="shrink-0 animate-spin text-indigo-600" aria-hidden />
        正在加载仓库信息…
      </div>
    );
  }

  const base = `/repos/${encodeURIComponent(repoId)}`;
  return (
    <div className="space-y-5">
      <header className="panel overflow-hidden border-t-2 border-t-indigo-500/80 bg-gradient-to-br from-indigo-50/45 via-white to-white p-4 sm:p-6">
        <div className="flex items-start gap-3">
          <span
            className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-indigo-50 text-indigo-600 ring-1 ring-indigo-100"
            aria-hidden
          >
            <FolderGit2 size={20} />
          </span>
          <div className="min-w-0 flex-1">
            <h1 className="text-lg font-bold tracking-tight text-slate-900 [overflow-wrap:anywhere] sm:text-2xl">
              {repo.owner}/{repo.name}
            </h1>
            <p className="mt-1 text-xs text-slate-500">本地仓库同步视图</p>
          </div>
        </div>
        <nav aria-label="模块导航" className="mt-4 flex flex-wrap gap-2 border-t border-slate-100 pt-4">
          {TABS.map(([slug, label]) => (
            <Link
              key={slug}
              href={`${base}/${slug}`}
              aria-current={section === slug ? "page" : undefined}
              className="rounded-lg px-3.5 py-2 text-sm font-medium text-slate-600 transition-colors hover:bg-slate-100 aria-[current=page]:bg-[#edf2ff] aria-[current=page]:font-semibold aria-[current=page]:text-[#3155d9]"
            >
              {label}
            </Link>
          ))}
        </nav>
      </header>
      <ActivityList key={`${repoId}:${section}`} repoId={repoId} kind={section} />
    </div>
  );
}

export default function RepoSectionPage() {
  const { repoId, section } = useParams<{ repoId: string; section: string }>();
  const router = useRouter();
  const select = (view: View) => router.push(view === "overview" ? "/" : `/?view=${view}`);
  const sectionLabel = TABS.find(([slug]) => slug === section)?.[1] ?? "模块";

  return (
    <div className="min-h-screen md:flex">
      <Sidebar view="repos" select={select} />
      <main className="min-w-0 flex-1">
        <div className="hidden h-16 items-center gap-3 border-b border-slate-200 bg-white px-10 text-sm md:flex">
          <span className="text-slate-500">仓库管理</span>
          <ChevronRight size={15} className="text-slate-400" />
          <span className="text-slate-500">仓库工作台</span>
          <ChevronRight size={15} className="text-slate-400" />
          <span>{sectionLabel}</span>
          <span className="ml-auto font-mono text-xs text-slate-500">localhost</span>
        </div>
        <div className="mx-auto max-w-6xl px-4 py-6 sm:px-8 lg:px-12 lg:py-9">
          <div className="mb-4">
            <Link
              href={`/repos/${encodeURIComponent(repoId)}`}
              className="inline-flex items-center gap-1.5 rounded-lg text-sm font-medium text-slate-600 transition-colors hover:text-[#3155d9]"
            >
              <ArrowLeft size={16} aria-hidden />
              返回仓库工作台
            </Link>
          </div>
          <SectionWorkspace key={repoId} repoId={repoId} section={section} />
        </div>
      </main>
    </div>
  );
}
