"use client";

import { AlertCircle, RefreshCw, Search } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { ActivityDetail } from "@/components/activity-detail";
import { listItems, syncItems, type Kind, type Page } from "@/lib/activity";

const META: Record<Kind, { label: string; syncLabel: string; states: [string, string][] }> = {
  issues: {
    label: "Issues",
    syncLabel: "同步 Issues",
    states: [
      ["", "全部状态"],
      ["open", "open（开放）"],
      ["closed", "closed（已关闭）"],
    ],
  },
  "pull-requests": {
    label: "Pull Requests",
    syncLabel: "同步 PR",
    states: [
      ["", "全部状态"],
      ["open", "open（开放）"],
      ["closed", "closed（已关闭）"],
      ["merged", "merged（已合并）"],
    ],
  },
  ci: {
    label: "CI",
    syncLabel: "同步 CI",
    states: [
      ["", "全部状态"],
      ["success", "success（成功）"],
      ["failure", "failure（失败）"],
      ["cancelled", "cancelled（已取消）"],
      ["in_progress", "in_progress（进行中）"],
      ["queued", "queued（排队中）"],
      ["skipped", "skipped（已跳过）"],
      ["timed_out", "timed_out（超时）"],
    ],
  },
};

function badgeClass(state: string): string {
  switch (state.toLowerCase()) {
    case "open":
    case "success":
      return "bg-emerald-50 text-emerald-700 ring-emerald-200";
    case "merged":
      return "bg-violet-50 text-violet-700 ring-violet-200";
    case "closed":
    case "failure":
    case "timed_out":
    case "startup_failure":
    case "action_required":
      return "bg-rose-50 text-rose-700 ring-rose-200";
    case "in_progress":
    case "queued":
    case "pending":
    case "waiting":
      return "bg-amber-50 text-amber-700 ring-amber-200";
    default:
      return "bg-slate-100 text-slate-600 ring-slate-200";
  }
}

const fmtDate = (v: string) => {
  const d = new Date(v);
  return Number.isNaN(d.getTime()) ? v : d.toLocaleString("zh-CN", { dateStyle: "medium", timeStyle: "short" });
};
const errText = (err: unknown, fallback: string) =>
  err instanceof Error && err.message ? err.message : fallback;

export function ActivityList({ repoId, kind }: { repoId: string; kind: Kind }) {
  const cfg = META[kind];
  const mountedRef = useRef(true);
  const [draftQ, setDraftQ] = useState("");
  const [q, setQ] = useState("");
  const [state, setState] = useState("");
  const [page, setPage] = useState(1);
  const [reload, setReload] = useState(0);
  const [res, setRes] = useState<{ key: string; viewKey: string; data: Page | null; error: string | null }>({
    key: "",
    viewKey: "",
    data: null,
    error: null,
  });
  const [syncing, setSyncing] = useState(false);
  const [notice, setNotice] = useState<{ ok: boolean; text: string } | null>(null);
  const [selected, setSelected] = useState<number | null>(null);
  const viewKey = `${repoId}\0${kind}\0${q}\0${state}\0${page}`;
  const reqKey = `${viewKey}\0${reload}`;

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);

  useEffect(() => {
    let active = true;
    listItems(repoId, kind, q, state, page).then(
      (data) => {
        if (active) setRes({ key: reqKey, viewKey, data, error: null });
      },
      (err: unknown) => {
        if (active)
          setRes((prev) => ({
            key: reqKey,
            viewKey,
            data: prev.viewKey === viewKey ? prev.data : null,
            error: errText(err, `加载 ${cfg.label} 列表失败，请重试`),
          }));
      },
    );
    return () => {
      active = false;
    };
  }, [repoId, kind, q, state, page, viewKey, reqKey, cfg.label]);

  const handleSync = () => {
    if (syncing) return;
    setSyncing(true);
    setNotice(null);
    syncItems(repoId, kind)
      .then(
        (r) => {
          if (!mountedRef.current) return;
          setNotice({ ok: true, text: `同步完成，已更新 ${r.synced} 条 ${cfg.label} 记录。` });
          setSelected(null);
          setPage(1);
          setReload((n) => n + 1);
        },
        // 同步失败时保留现有列表，仅提示错误
        (err: unknown) => {
          if (mountedRef.current)
            setNotice({ ok: false, text: errText(err, `同步 ${cfg.label} 失败，请稍后重试`) });
        },
      )
      .finally(() => {
        if (mountedRef.current) setSyncing(false);
      });
  };

  const loading = res.key !== reqKey;
  const error = loading ? null : res.error;
  const currentData = res.viewKey === viewKey ? res.data : null;
  const items = currentData?.items ?? [];
  const total = currentData?.total ?? 0;
  const totalPages = Math.max(1, Math.ceil(total / Math.max(1, currentData?.page_size ?? 10)));
  const fieldCls =
    "rounded-lg border border-slate-200 bg-white py-2 text-sm text-slate-800 focus:border-[#3458df] focus:ring-2 focus:ring-blue-100 focus:outline-none";

  return (
    <section className="panel min-w-0 overflow-hidden">
      <div className="flex flex-col gap-3 border-b border-slate-100 p-4 sm:p-5">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              setSelected(null);
              setQ(draftQ.trim());
              setPage(1);
              setReload((n) => n + 1);
            }}
            className="flex min-w-0 flex-1 flex-col gap-2 sm:flex-row"
          >
            <label className="relative min-w-0 flex-1">
              <span className="sr-only">搜索标题、作者或编号</span>
              <Search
                size={15}
                className="pointer-events-none absolute top-1/2 left-3 -translate-y-1/2 text-slate-400"
                aria-hidden
              />
              <input
                type="search"
                value={draftQ}
                maxLength={100}
                onChange={(e) => setDraftQ(e.target.value)}
                placeholder="搜索标题、作者或 #编号"
                className={`${fieldCls} w-full pr-3 pl-9 placeholder:text-slate-400`}
              />
            </label>
            <select
              aria-label="按状态筛选"
              value={state}
              onChange={(e) => {
                setState(e.target.value);
                setSelected(null);
                setPage(1);
              }}
              className={`${fieldCls} w-full px-3 text-slate-700 sm:w-auto`}
            >
              {cfg.states.map(([value, text]) => (
                <option key={value || "all"} value={value}>
                  {text}
                </option>
              ))}
            </select>
            <button
              type="submit"
              className="shrink-0 rounded-lg border border-slate-200 bg-slate-50 px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-100"
            >
              搜索
            </button>
          </form>
          <button
            type="button"
            onClick={handleSync}
            disabled={syncing}
            aria-busy={syncing}
            className="inline-flex shrink-0 items-center justify-center gap-2 rounded-lg bg-[#3458df] px-4 py-2 text-sm font-medium text-white shadow-xs transition-colors hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-60"
          >
            <RefreshCw size={15} className={syncing ? "animate-spin" : ""} aria-hidden />
            {cfg.syncLabel}
          </button>
        </div>
        {notice && (
          <p
            role={notice.ok ? "status" : "alert"}
            className={`rounded-lg px-3 py-2 text-sm [overflow-wrap:anywhere] ${notice.ok ? "bg-emerald-50 text-emerald-800" : "bg-rose-50 text-rose-700"}`}
          >
            {notice.text}
          </p>
        )}
        <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500">
          <span>
            {loading ? (
              "加载中…"
            ) : currentData ? (
              <>
                共 <strong className="font-semibold text-slate-700">{total}</strong> 条记录
              </>
            ) : error ? (
              "加载失败"
            ) : (
              "暂无数据"
            )}
          </span>
          <span>
            第 {page} / {totalPages} 页
          </span>
        </div>
      </div>
      {error && (
        <div
          role="alert"
          className="m-4 flex flex-col gap-3 rounded-xl border border-rose-200 bg-rose-50/60 p-4 sm:flex-row sm:items-center sm:justify-between"
        >
          <p className="flex min-w-0 items-start gap-2 text-sm text-rose-700 [overflow-wrap:anywhere]">
            <AlertCircle size={16} className="mt-0.5 shrink-0" aria-hidden />
            {error}
          </p>
          <button
            type="button"
            onClick={() => setReload((n) => n + 1)}
            className="inline-flex shrink-0 items-center justify-center gap-1.5 rounded-lg bg-white px-3 py-1.5 text-xs font-medium text-rose-700 ring-1 ring-rose-200 hover:bg-rose-50"
          >
            <RefreshCw size={13} aria-hidden />
            重试
          </button>
        </div>
      )}
      {loading && items.length === 0 ? (
        <div role="status" aria-busy="true" className="flex items-center gap-2.5 p-6 text-sm text-slate-600">
          <RefreshCw size={16} className="shrink-0 animate-spin text-indigo-600" aria-hidden />
          正在加载 {cfg.label}…
        </div>
      ) : !loading && !error && items.length === 0 ? (
        <p className="p-8 text-center text-sm text-slate-500">
          {q || state
            ? "没有符合筛选条件的记录，请调整关键词或状态。"
            : `暂无本地 ${cfg.label} 记录，点击“${cfg.syncLabel}”获取最新数据。`}
        </p>
      ) : (
        <ul
          aria-busy={loading}
          className={`divide-y divide-slate-100 ${loading ? "opacity-60 transition-opacity" : ""}`}
          aria-label={`${cfg.label} 列表`}
        >
          {items.map((item) => {
            const open = selected === item.number;
            return (
              <li key={item.number} className="min-w-0">
                <button
                  type="button"
                  aria-expanded={open}
                  onClick={() => setSelected(open ? null : item.number)}
                  className={`flex w-full min-w-0 flex-col gap-2 px-4 py-3.5 text-left transition-colors hover:bg-slate-50/90 sm:px-5 ${open ? "bg-indigo-50/40" : ""}`}
                >
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-xs font-medium text-slate-500">#{item.number}</span>
                    <span
                      className={`inline-flex shrink-0 rounded-full px-2 py-0.5 text-xs font-medium ring-1 ${badgeClass(item.state)}`}
                    >
                      {item.state}
                    </span>
                    <span className="text-xs text-slate-500 [overflow-wrap:anywhere]">
                      {item.author || "未知作者"}
                    </span>
                    <span className="text-xs text-slate-400 sm:ml-auto">{fmtDate(item.updated_at)}</span>
                  </div>
                  <span className="text-sm font-medium leading-snug text-slate-900 [overflow-wrap:anywhere]">
                    {item.title}
                  </span>
                </button>
                {open && (
                  <div className="border-t border-slate-100 bg-slate-50/70 p-3 sm:p-4">
                    <ActivityDetail
                      key={`${repoId}:${kind}:${item.number}`}
                      repoId={repoId}
                      kind={kind}
                      number={item.number}
                      onClose={() => setSelected(null)}
                    />
                  </div>
                )}
              </li>
            );
          })}
        </ul>
      )}
      <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 bg-slate-50/50 px-4 py-3 sm:px-5">
        <button
          type="button"
          disabled={loading || page <= 1}
          onClick={() => {
            setSelected(null);
            setPage((p) => Math.max(1, p - 1));
          }}
          className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50"
        >
          上一页
        </button>
        <span className="text-xs text-slate-500">
          第 {page} / {totalPages} 页
        </span>
        <button
          type="button"
          disabled={loading || page >= totalPages}
          onClick={() => {
            setSelected(null);
            setPage((p) => Math.min(totalPages, p + 1));
          }}
          className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50"
        >
          下一页
        </button>
      </div>
    </section>
  );
}
