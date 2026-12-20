"use client";

import {
  Activity, AlertCircle, ArrowLeft, ChevronRight, CircleDot, Clock,
  Code2, ExternalLink, FolderGit2, GitBranch, GitPullRequest, RefreshCw,
} from "lucide-react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Sidebar, type View } from "@/components/sidebar";
import { getRepo, type Repo } from "@/lib/repos";

const modules = [
  { slug: "issues", name: "Issues", purpose: "同步与筛选问题，用 AI 判断优先级并梳理行动项。", icon: CircleDot, tone: "bg-emerald-50 text-emerald-600 ring-emerald-100" },
  { slug: "pull-requests", name: "Pull Requests", purpose: "同步变更与评论，用 AI 审查风险并起草评审意见。", icon: GitPullRequest, tone: "bg-violet-50 text-violet-600 ring-violet-100" },
  { slug: "ci", name: "CI", purpose: "查看工作流和失败步骤，结合日志诊断失败原因。", icon: Activity, tone: "bg-amber-50 text-amber-600 ring-amber-100" },
] as const;

function formatSyncedAt(value: string): string {
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? value
    : date.toLocaleString("zh-CN", { dateStyle: "medium", timeStyle: "short" });
}

function RepoWorkspace({ repoId }: { repoId: string }) {
  const [repo, setRepo] = useState<Repo | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let active = true;
    getRepo(repoId).then(
      data => { if (active) setRepo(data); },
      (err: unknown) => {
        if (active) setError(err instanceof Error && err.message ? err.message : "加载仓库信息失败，请重试");
      },
    );
    return () => { active = false; };
  }, [repoId, attempt]);

  if (error) {
    return (
      <div role="alert" className="panel flex flex-col gap-4 border-rose-200 bg-rose-50/50 p-6 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex min-w-0 items-start gap-3">
          <AlertCircle size={20} className="mt-0.5 shrink-0 text-rose-600" aria-hidden />
          <div className="min-w-0">
            <p className="font-semibold text-rose-900">无法加载仓库工作台</p>
            <p className="mt-1 text-sm text-rose-700 [overflow-wrap:anywhere]">{error}</p>
          </div>
        </div>
        <button type="button" onClick={() => { setError(null); setAttempt(n => n + 1); }}
          className="inline-flex shrink-0 items-center justify-center gap-2 rounded-lg bg-[#3458df] px-4 py-2 text-sm font-medium text-white shadow-xs transition-colors hover:bg-blue-700">
          <RefreshCw size={15} />重试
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

  const githubUrl = `https://github.com/${encodeURIComponent(repo.owner)}/${encodeURIComponent(repo.name)}`;
  const meta = [
    { label: "默认分支", value: repo.default_branch, icon: GitBranch, mono: true },
    { label: "主要语言", value: repo.language || "未标注", icon: Code2, mono: false },
    { label: "最近同步", value: formatSyncedAt(repo.updated_at), icon: Clock, mono: false },
  ];

  return (
    <>
      <section className="panel overflow-hidden border-t-2 border-t-indigo-500/80 bg-gradient-to-br from-indigo-50/45 via-white to-white p-5 sm:p-7">
        <div className="flex items-start gap-4">
          <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-indigo-50 text-indigo-600 ring-1 ring-indigo-100" aria-hidden>
            <FolderGit2 size={22} />
          </span>
          <div className="min-w-0 flex-1">
            <h1 className="text-xl font-bold tracking-tight text-slate-900 sm:text-2xl lg:text-[26px]">
              <a href={githubUrl} target="_blank" rel="noopener noreferrer"
                className="group inline rounded-sm transition-colors hover:text-indigo-700 [overflow-wrap:anywhere]">
                {repo.owner}/{repo.name}
                <ExternalLink size={16} className="ml-1.5 inline -translate-y-0.5 text-slate-400 transition-colors group-hover:text-indigo-600" aria-hidden />
              </a>
            </h1>
            <p className="mt-2 text-sm leading-relaxed text-slate-600 [overflow-wrap:anywhere]">
              {repo.description?.trim() || "暂无仓库简介"}
            </p>
          </div>
        </div>
        <dl className="mt-6 grid gap-3 border-t border-slate-100 pt-5 sm:grid-cols-3">
          {meta.map(({ label, value, icon: Icon, mono }) => (
            <div key={label} className="min-w-0 rounded-xl bg-slate-50/80 px-3.5 py-2.5">
              <dt className="flex items-center gap-1.5 text-xs font-medium text-slate-500">
                <Icon size={14} className="shrink-0 text-indigo-500/80" aria-hidden />{label}
              </dt>
              <dd className={`mt-1 text-sm font-medium text-slate-800 [overflow-wrap:anywhere] ${mono ? "font-mono" : ""}`}>{value}</dd>
            </div>
          ))}
        </dl>
      </section>

      <h2 className="section-title">协作模块</h2>
      <div className="grid gap-4 sm:grid-cols-2 md:grid-cols-1 lg:grid-cols-2 xl:grid-cols-3">
        {modules.map(({ slug, name, purpose, icon: Icon, tone }) => (
          <Link
            key={slug}
            href={`/repos/${encodeURIComponent(repoId)}/${slug}`}
            className="panel group flex min-w-0 flex-col gap-3 p-5 transition-all hover:border-indigo-200 hover:shadow-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500 focus-visible:ring-offset-2"
          >
            <div className="flex items-center justify-between gap-3">
              <div className="flex min-w-0 items-center gap-2.5">
                <span className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-lg ring-1 ${tone}`} aria-hidden>
                  <Icon size={18} />
                </span>
                <h3 className="min-w-0 text-base font-semibold leading-snug text-slate-900 transition-colors group-hover:text-indigo-700 [overflow-wrap:break-word]">
                  {name}
                </h3>
              </div>
              <ChevronRight
                size={18}
                className="shrink-0 text-slate-400 transition-transform group-hover:translate-x-0.5 group-hover:text-indigo-600"
                aria-hidden
              />
            </div>
            <p className="text-sm leading-relaxed text-slate-500">{purpose}</p>
          </Link>
        ))}
      </div>
    </>
  );
}

export default function RepoPage() {
  const { repoId } = useParams<{ repoId: string }>();
  const router = useRouter();
  const select = (view: View) => router.push(view === "overview" ? "/" : `/?view=${view}`);

  return (
    <div className="min-h-screen md:flex">
      <Sidebar view="repos" select={select} />
      <main className="min-w-0 flex-1">
        <div className="hidden h-16 items-center gap-3 border-b border-slate-200 bg-white px-10 text-sm md:flex">
          <span className="text-slate-500">仓库管理</span><ChevronRight size={15} className="text-slate-400" />
          仓库工作台
          <span className="ml-auto font-mono text-xs text-slate-500">localhost</span>
        </div>
        <div className="mx-auto max-w-6xl px-4 py-6 sm:px-8 lg:px-12 lg:py-9">
          <div className="mb-5">
            <Link href="/?view=repos" className="inline-flex items-center gap-1.5 rounded-lg text-sm font-medium text-slate-600 transition-colors hover:text-[#3155d9]">
              <ArrowLeft size={16} />返回仓库列表
            </Link>
          </div>
          <RepoWorkspace key={repoId} repoId={repoId} />
        </div>
      </main>
    </div>
  );
}
