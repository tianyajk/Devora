"use client";

import { useEffect, useState, type FormEvent } from "react";
import Link from "next/link";
import { ArrowRight, AlertCircle, CheckCircle2, Clock, ExternalLink, FolderGit2, GitBranch, Info, Plus, RefreshCw } from "lucide-react";
import { connectRepo, listRepos, syncRepo, type Repo } from "@/lib/repos";

type Busy = "init" | "refresh" | "add" | number | null;
type Notice = { tone: "success" | "info" | "error"; text: string };

const NOTICE_CLASS: Record<Notice["tone"], string> = {
  success: "border-emerald-200 bg-emerald-50 text-emerald-800",
  info: "border-blue-200 bg-blue-50 text-blue-800",
  error: "border-rose-200 bg-rose-50 text-rose-800",
};

const getErrorMessage = (err: unknown): string =>
  err instanceof Error && err.message ? err.message : "操作失败，请稍后重试";

function formatTime(value: string): string {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat("zh-CN", {
    year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hour12: false,
  }).format(date);
}

export function Repositories() {
  const [repos, setRepos] = useState<Repo[]>([]);
  const [listError, setListError] = useState(false);
  const [url, setUrl] = useState("");
  const [busy, setBusy] = useState<Busy>("init");
  const [notice, setNotice] = useState<Notice | null>(null);
  const isBusy = busy !== null;

  useEffect(() => {
    let active = true;
    listRepos()
      .then((data) => { if (active) { setRepos(data); setListError(false); } })
      .catch((err: unknown) => { if (active) { setListError(true); setNotice({ tone: "error", text: getErrorMessage(err) }); } })
      .finally(() => { if (active) setBusy(null); });
    return () => { active = false; };
  }, []);

  async function runAction(next: Exclude<Busy, null>, task: () => Promise<Notice>) {
    if (isBusy) return;
    setBusy(next);
    setNotice(null);
    try {
      setNotice(await task());
    } catch (err: unknown) {
      setNotice({ tone: "error", text: getErrorMessage(err) });
    } finally {
      setBusy(null);
    }
  }

  function handleAdd(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (isBusy) return;
    const trimmed = url.trim();
    if (!trimmed) { setNotice({ tone: "error", text: "请输入 GitHub 仓库地址" }); return; }
    void runAction("add", async () => {
      const { created } = await connectRepo(trimmed);
      setUrl("");
      try {
        setRepos(await listRepos());
        setListError(false);
      } catch {
        setListError(true);
        return { tone: "error", text: `${created ? "仓库" : "该仓库"}已接入，但列表加载失败，请点击“刷新列表”重试。` };
      }
      return created
        ? { tone: "success", text: "仓库添加成功，列表已更新。" }
        : { tone: "info", text: "该仓库已接入，无需重复添加，已更新列表。" };
    });
  }

  const handleRefresh = () => {
    void runAction("refresh", async () => {
      try {
        setRepos(await listRepos());
        setListError(false);
        return { tone: "info", text: "仓库列表已刷新。" };
      } catch (err: unknown) {
        setListError(true);
        throw err;
      }
    });
  };

  const handleSync = (id: number) => {
    void runAction(id, async () => {
      const updated = await syncRepo(id);
      setRepos((prev) => prev.map((item) => (item.id === updated.id ? updated : item)));
      return { tone: "success", text: `已同步 ${updated.owner}/${updated.name}。` };
    });
  };

  const NoticeIcon = notice?.tone === "error" ? AlertCircle : notice?.tone === "success" ? CheckCircle2 : Info;

  return (
    <div className="space-y-5">
      <section className="panel p-5 sm:p-6">
        <form onSubmit={handleAdd} className="space-y-2.5">
          <label htmlFor="repo-url" className="block text-sm font-medium text-slate-700">GitHub 仓库 URL</label>
          <div className="flex flex-col gap-3 sm:flex-row">
            <input
              id="repo-url" type="text" inputMode="url" value={url} disabled={isBusy}
              onChange={(e) => setUrl(e.target.value)} placeholder="https://github.com/owner/repo"
              className="w-full flex-1 rounded-xl border border-slate-200 bg-slate-50/70 px-3.5 py-2.5 text-sm text-slate-900 placeholder:text-slate-400 transition focus:border-[#3458df] focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#3458df]/15 disabled:opacity-60"
            />
            <button type="submit" disabled={isBusy} className="inline-flex shrink-0 items-center justify-center gap-2 rounded-xl bg-[#3458df] px-5 py-2.5 text-sm font-medium text-white shadow-xs transition hover:bg-[#2a49c2] disabled:cursor-not-allowed disabled:opacity-55">
              {busy === "add" ? <RefreshCw className="h-4 w-4 animate-spin" /> : <Plus className="h-4 w-4" />}添加仓库
            </button>
          </div>
        </form>
      </section>
      <div aria-live="polite" aria-atomic="true">
        {notice && (
          <div role={notice.tone === "error" ? "alert" : "status"} className={`flex items-center gap-2.5 rounded-xl border px-4 py-3 text-sm ${NOTICE_CLASS[notice.tone]}`}>
            <NoticeIcon className="h-4 w-4 shrink-0" /><span>{notice.text}</span>
          </div>
        )}
      </div>
      <section className="panel overflow-hidden" aria-busy={isBusy}>
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200/80 px-5 py-4 sm:px-6">
          <div className="flex items-center gap-2.5">
            <h2 className="text-base font-semibold text-slate-900">已接入仓库</h2>
            <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-600">{repos.length}</span>
          </div>
          <button type="button" onClick={handleRefresh} disabled={isBusy} className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-sm font-medium text-slate-700 transition hover:border-slate-300 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-55">
            <RefreshCw className={`h-4 w-4 ${busy === "refresh" ? "animate-spin" : ""}`} />刷新列表
          </button>
        </div>
        {busy === "init" ? (
          <div className="flex items-center justify-center gap-2.5 px-6 py-14 text-sm text-slate-500"><RefreshCw className="h-4 w-4 animate-spin text-[#3458df]" />正在加载仓库列表…</div>
        ) : repos.length === 0 && listError ? (
          <div className="flex flex-col items-center px-6 py-14 text-center">
            <div className="mb-3 flex h-11 w-11 items-center justify-center rounded-2xl bg-rose-50 text-rose-500"><AlertCircle className="h-5 w-5" /></div>
            <p className="text-sm font-medium text-slate-700">仓库列表加载失败</p>
            <p className="mt-1 text-xs text-slate-500">请点击上方“刷新列表”重试</p>
          </div>
        ) : repos.length === 0 ? (
          <div className="flex flex-col items-center px-6 py-14 text-center">
            <div className="mb-3 flex h-11 w-11 items-center justify-center rounded-2xl bg-slate-100 text-slate-400"><FolderGit2 className="h-5 w-5" /></div>
            <p className="text-sm font-medium text-slate-700">暂无已接入仓库</p>
            <p className="mt-1 text-xs text-slate-500">在上方输入 GitHub 仓库地址后点击“添加仓库”；私有仓库所需 Token 请在后端配置，不能粘贴到输入框</p>
          </div>
        ) : (
          <ul className="divide-y divide-slate-100">
            {repos.map((repo) => (
              <li key={repo.id} className="flex flex-col gap-3 px-5 py-4 transition hover:bg-slate-50/70 sm:flex-row sm:items-center sm:justify-between sm:px-6">
                <div className="min-w-0 flex-1 space-y-1.5">
                  <div className="flex flex-wrap items-center gap-2">
                    <a href={`https://github.com/${encodeURIComponent(repo.owner)}/${encodeURIComponent(repo.name)}`} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1.5 font-semibold text-slate-900 transition hover:text-[#3458df] break-all">
                      {repo.owner}/{repo.name}<ExternalLink className="h-3.5 w-3.5 shrink-0 text-slate-400" />
                    </a>
                    <span title={repo.default_branch} className="inline-flex max-w-full items-center gap-1 rounded-full bg-slate-100 px-2.5 py-0.5 text-xs text-slate-600"><GitBranch className="h-3 w-3 shrink-0" /><span className="min-w-0 truncate">{repo.default_branch}</span></span>
                    <span title={repo.language ?? "未标注"} className="max-w-full truncate rounded-full bg-[#3458df]/10 px-2.5 py-0.5 text-xs font-medium text-[#3458df]">{repo.language ?? "未标注"}</span>
                  </div>
                  <p className="line-clamp-2 text-sm text-slate-600 [overflow-wrap:anywhere]">{repo.description || "暂无仓库描述"}</p>
                  <p className="inline-flex items-center gap-1.5 text-xs text-slate-400"><Clock className="h-3.5 w-3.5" />最近同步：{formatTime(repo.updated_at)}</p>
                </div>
                <div className="flex w-full shrink-0 flex-wrap items-center gap-2 sm:w-auto sm:flex-nowrap">
                  <button type="button" onClick={() => handleSync(repo.id)} disabled={isBusy} className="inline-flex min-w-fit flex-1 items-center justify-center gap-1.5 whitespace-nowrap rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-sm font-medium text-slate-700 transition hover:border-[#3458df]/40 hover:text-[#3458df] disabled:cursor-not-allowed disabled:opacity-55 sm:flex-none">
                    <RefreshCw className={`h-3.5 w-3.5 shrink-0 ${busy === repo.id ? "animate-spin" : ""}`} />同步
                  </button>
                  <Link href={`/repos/${repo.id}`} className="inline-flex min-w-fit flex-1 items-center justify-center gap-1.5 whitespace-nowrap rounded-xl bg-[#3458df] px-3.5 py-2 text-sm font-medium text-white transition hover:bg-blue-700 sm:flex-none">
                    进入工作台<ArrowRight className="h-3.5 w-3.5 shrink-0" />
                  </Link>
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
