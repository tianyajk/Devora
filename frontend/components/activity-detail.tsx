"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  Clock,
  ExternalLink,
  Loader2,
  MessageSquare,
  RefreshCw,
  X,
  XCircle,
} from "lucide-react";
import { AnalysisPanel } from "./analysis-panel";
import { getItem, syncExtra, type Detail, type Kind } from "../lib/activity";

export interface ActivityDetailProps {
  repoId: string;
  kind: Kind;
  number: number;
  onClose: () => void;
}

const FAIL = new Set([
  "failure",
  "failed",
  "error",
  "timed_out",
  "cancelled",
  "action_required",
  "startup_failure",
]);
const isFail = (v?: string | null) => FAIL.has((v ?? "").toLowerCase());

// 仅允许 https://github.com/ 链接，避免异常协议或外站跳转
function safeGitHubUrl(raw: string): string | null {
  try {
    const u = new URL(raw);
    return u.protocol === "https:" && u.hostname === "github.com" ? u.toString() : null;
  } catch {
    return null;
  }
}

function fmtTime(raw?: string | null): string {
  if (!raw) return "-";
  const d = new Date(raw);
  return Number.isNaN(d.getTime()) ? raw : d.toLocaleString("zh-CN");
}

function badgeCls(state?: string | null): string {
  const s = (state ?? "").toLowerCase();
  if (FAIL.has(s)) return "border-rose-200 bg-rose-100 text-rose-800";
  if (s === "success" || s === "open") return "border-emerald-200 bg-emerald-100 text-emerald-800";
  if (s === "merged") return "border-indigo-200 bg-indigo-100 text-indigo-800";
  if (s === "in_progress" || s === "queued" || s === "pending")
    return "border-amber-200 bg-amber-100 text-amber-800";
  return "border-slate-200 bg-slate-100 text-slate-700";
}

function StatusIcon({ value }: { value?: string | null }) {
  if (isFail(value)) return <XCircle className="h-3.5 w-3.5 shrink-0 text-rose-600" aria-hidden="true" />;
  if ((value ?? "").toLowerCase() === "success")
    return <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-emerald-600" aria-hidden="true" />;
  return <Clock className="h-3.5 w-3.5 shrink-0 text-slate-400" aria-hidden="true" />;
}

export function ActivityDetail({ repoId, kind, number, onClose }: ActivityDetailProps) {
  const [detail, setDetail] = useState<Detail | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [syncing, setSyncing] = useState(false);
  const [syncError, setSyncError] = useState<string | null>(null);
  const mountedRef = useRef(true);
  const reqIdRef = useRef(0);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);

  const loadDetail = useCallback(
    async (reset = false) => {
      const reqId = ++reqIdRef.current;
      if (reset) {
        setDetail(null);
        setSyncError(null);
        setSyncing(false);
      }
      setLoading(true);
      setLoadError(null);
      try {
        const data = await getItem(repoId, kind, number);
        if (mountedRef.current && reqId === reqIdRef.current) setDetail(data);
      } catch (err) {
        if (mountedRef.current && reqId === reqIdRef.current)
          setLoadError(err instanceof Error && err.message.trim() ? err.message : "加载详情失败，请重试");
      } finally {
        if (mountedRef.current && reqId === reqIdRef.current) setLoading(false);
      }
    },
    [repoId, kind, number],
  );

  useEffect(() => {
    void loadDetail(true);
    return () => {
      reqIdRef.current += 1;
    };
  }, [loadDetail]);

  const handleSync = async () => {
    if (kind === "issues" || syncing) return;
    const reqId = ++reqIdRef.current;
    setSyncing(true);
    setSyncError(null);
    try {
      const next = await syncExtra(repoId, kind, number);
      if (mountedRef.current && reqId === reqIdRef.current) setDetail(next);
    } catch (err) {
      // 同步失败时保留已有详情，仅展示错误提示
      if (mountedRef.current && reqId === reqIdRef.current)
        setSyncError(
          err instanceof Error && err.message.trim()
            ? err.message
            : kind === "ci"
              ? "同步任务失败"
              : "同步变更失败",
        );
    } finally {
      if (mountedRef.current && reqId === reqIdRef.current) setSyncing(false);
    }
  };

  const safeUrl = detail ? safeGitHubUrl(detail.url) : null;
  const syncLabel = kind === "ci" ? "同步任务" : "同步变更";
  const m = detail?.meta ?? {};
  const extra = detail?.extra ?? null;
  const files = extra?.files ?? [],
    comments = extra?.comments ?? [],
    jobs = extra?.jobs ?? [];
  const labels = m.labels ?? [],
    assignees = m.assignees ?? [];

  return (
    <div className="min-w-0 max-w-full overflow-hidden rounded-lg border border-indigo-200 bg-slate-50 p-3 text-sm text-slate-800 sm:p-4">
      <div className="flex flex-wrap items-start justify-between gap-2 border-b border-slate-200 pb-2.5">
        <div className="min-w-0 flex-1 space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-mono text-xs font-medium text-indigo-700">#{number}</span>
            {detail && (
              <span
                className={`inline-flex rounded-full border px-2 py-0.5 text-xs font-medium ${badgeCls(detail.state)}`}
              >
                {detail.state}
              </span>
            )}
            {detail && <h3 className="min-w-0 break-words font-semibold text-slate-900">{detail.title}</h3>}
          </div>
          {detail && (
            <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-slate-500">
              <span>作者：{detail.author ?? "未知"}</span>
              <span>创建：{fmtTime(detail.created_at)}</span>
              <span>更新：{fmtTime(detail.updated_at)}</span>
              {safeUrl && (
                <a
                  href={safeUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-1 font-medium text-indigo-600 hover:underline"
                >
                  GitHub
                  <ExternalLink className="h-3 w-3" aria-hidden="true" />
                </a>
              )}
            </div>
          )}
        </div>
        <div className="flex shrink-0 items-center gap-1.5">
          {kind !== "issues" && (
            <button
              type="button"
              onClick={() => void handleSync()}
              disabled={loading || syncing || !detail}
              className="inline-flex items-center gap-1.5 rounded-md bg-indigo-600 px-2.5 py-1.5 text-xs font-medium text-white hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-50"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${syncing ? "animate-spin" : ""}`} aria-hidden="true" />
              {syncing ? "同步中..." : syncLabel}
            </button>
          )}
          <button
            type="button"
            onClick={onClose}
            aria-label="关闭详情"
            className="rounded-md border border-slate-300 bg-white p-1.5 text-slate-600 hover:bg-slate-100"
          >
            <X className="h-3.5 w-3.5" aria-hidden="true" />
          </button>
        </div>
      </div>
      {loading && !detail && (
        <div role="status" aria-busy="true" className="flex items-center gap-2 py-5 text-xs text-slate-600">
          <Loader2 className="h-4 w-4 animate-spin text-indigo-600" aria-hidden="true" />
          正在加载详情...
        </div>
      )}
      {loadError && !detail && (
        <div
          role="alert"
          className="mt-3 flex flex-wrap items-center justify-between gap-2 rounded-md border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-800"
        >
          <span className="flex min-w-0 items-center gap-1.5 break-words">
            <AlertCircle className="h-4 w-4 shrink-0" aria-hidden="true" />
            {loadError}
          </span>
          <button
            type="button"
            onClick={() => void loadDetail()}
            className="rounded border border-rose-300 bg-white px-2.5 py-1 font-medium text-rose-700 hover:bg-rose-100"
          >
            重试
          </button>
        </div>
      )}
      {syncError && (
        <div
          role="alert"
          className="mt-3 flex items-center gap-1.5 break-words rounded-md border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-800"
        >
          <AlertCircle className="h-4 w-4 shrink-0" aria-hidden="true" />
          {syncError}
        </div>
      )}
      {detail && (
        <div className="mt-3 space-y-3">
          {kind === "issues" && (
            <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-700">
              <span className="flex flex-wrap items-center gap-1">
                标签：
                {labels.length
                  ? labels.map((l, i) => (
                      <span key={`${l}-${i}`} className="rounded bg-indigo-50 px-1.5 py-0.5 text-indigo-700">
                        {l}
                      </span>
                    ))
                  : "无"}
              </span>
              <span className="break-words">指派：{assignees.length ? assignees.join("、") : "无"}</span>
              <span className="inline-flex items-center gap-1">
                <MessageSquare className="h-3.5 w-3.5 text-slate-400" aria-hidden="true" />
                评论：{m.comments ?? 0}
              </span>
            </div>
          )}
          {kind === "pull-requests" && (
            <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-700">
              <span className="break-all font-mono">
                {m.head ?? "-"} → {m.base ?? "-"}
              </span>
              <span className="font-mono">SHA: {m.sha ? m.sha.slice(0, 7) : "-"}</span>
              <span>草稿：{m.draft ? "是" : "否"}</span>
              <span>合并：{fmtTime(m.merged_at)}</span>
            </div>
          )}
          {kind === "ci" && (
            <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-700">
              <span className="break-words">工作流：{m.name ?? "-"}</span>
              <span>运行号：#{m.run_number ?? "-"}</span>
              <span className="break-all font-mono">分支：{m.branch ?? "-"}</span>
              <span className="font-mono">SHA: {m.sha ? m.sha.slice(0, 7) : "-"}</span>
              <span>事件：{m.event ?? "-"}</span>
              <span>状态：{m.status ?? "-"}</span>
              <span className={isFail(m.conclusion) ? "font-semibold text-rose-700" : ""}>
                结论：{m.conclusion ?? "-"}
              </span>
            </div>
          )}
          <AnalysisPanel
            key={`${repoId}:${kind}:${number}`}
            repoId={repoId} kind={kind} detail={detail} syncing={syncing}
            failed={isFail(detail.state)}
          />
          {detail.body && (
            <div className="rounded-md border border-slate-200 bg-white p-3">
              <p className="mb-1 text-xs font-medium text-slate-500">正文</p>
              <div className="max-h-60 overflow-y-auto whitespace-pre-wrap break-words text-xs leading-relaxed text-slate-700">
                {detail.body}
              </div>
            </div>
          )}
          {kind !== "issues" && !extra && (
            <p className="rounded-md border border-dashed border-slate-300 bg-white px-3 py-2 text-xs text-slate-500">
              尚未同步{kind === "ci" ? "任务与步骤" : "文件变更与评审评论"}，点击「{syncLabel}」拉取最新数据。
            </p>
          )}
          {extra?.truncated && (
            <div
              role="alert"
              className="rounded-md border border-amber-200 bg-amber-50 px-3 py-1.5 text-xs text-amber-800"
            >
              部分内容超出上限已截断，仅展示已拉取的数据。
            </div>
          )}
          {kind === "pull-requests" && extra && (
            <div className="space-y-3">
              <section className="space-y-1.5">
                <h4 className="text-xs font-semibold text-slate-700">变更文件 ({files.length})</h4>
                {files.length === 0 ? (
                  <p className="text-xs text-slate-500">暂无变更文件</p>
                ) : (
                  files.map((f, i) => (
                    <details
                      key={`${f.filename}-${i}`}
                      className="min-w-0 rounded-md border border-slate-200 bg-white"
                    >
                      <summary className="flex cursor-pointer flex-wrap items-center justify-between gap-2 px-3 py-2 text-xs hover:bg-slate-50">
                        <span className="min-w-0 break-all font-mono text-slate-800">{f.filename}</span>
                        <span className="shrink-0 space-x-2 font-mono">
                          <span className="text-slate-500">{f.status}</span>
                          <span className="text-emerald-700">+{f.additions}</span>
                          <span className="text-rose-700">-{f.deletions}</span>
                        </span>
                      </summary>
                      {f.patch ? (
                        <pre className="max-h-72 overflow-x-auto border-t border-slate-200 bg-slate-900 p-3 font-mono text-[11px] leading-relaxed text-slate-100">
                          {f.patch}
                        </pre>
                      ) : (
                        <p className="border-t border-slate-200 px-3 py-2 text-xs text-slate-500">
                          无可用 patch 内容
                        </p>
                      )}
                    </details>
                  ))
                )}
              </section>
              <section className="space-y-1.5">
                <h4 className="text-xs font-semibold text-slate-700">评审评论 ({comments.length})</h4>
                {comments.length === 0 ? (
                  <p className="text-xs text-slate-500">暂无评审评论</p>
                ) : (
                  comments.map((c, i) => (
                    <div
                      key={`${c.path}-${i}`}
                      className="rounded-md border border-slate-200 bg-white p-2.5 text-xs"
                    >
                      <div className="mb-1 flex flex-wrap gap-x-2 text-slate-500">
                        <span className="font-medium text-slate-700">{c.author ?? "未知"}</span>
                        <span className="break-all font-mono">{c.path}</span>
                      </div>
                      <div className="whitespace-pre-wrap break-words text-slate-700">{c.body}</div>
                    </div>
                  ))
                )}
              </section>
            </div>
          )}
          {kind === "ci" && extra && (
            <section className="space-y-2">
              <h4 className="text-xs font-semibold text-slate-700">运行任务 ({jobs.length})</h4>
              {jobs.length === 0 ? (
                <p className="text-xs text-slate-500">暂无任务数据</p>
              ) : (
                jobs.map((j, i) => (
                  <div
                    key={`${j.name}-${i}`}
                    className={`rounded-md border bg-white p-2.5 ${isFail(j.conclusion ?? j.status) ? "border-rose-300" : "border-slate-200"}`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                      <span className="flex min-w-0 items-center gap-1.5 font-medium text-slate-900">
                        <StatusIcon value={j.conclusion ?? j.status} />
                        <span className="min-w-0 [overflow-wrap:anywhere]">{j.name}</span>
                      </span>
                      <span
                        className={`rounded-full border px-2 py-0.5 text-[11px] font-medium ${badgeCls(j.conclusion ?? j.status)}`}
                      >
                        {j.conclusion ?? j.status}
                      </span>
                    </div>
                    {j.steps.length > 0 && (
                      <ul className="mt-2 space-y-1 border-t border-slate-100 pt-2">
                        {j.steps.map((s, si) => (
                          <li
                            key={`${s.name}-${si}`}
                            className={`flex items-start justify-between gap-2 text-[11px] ${isFail(s.conclusion ?? s.status) ? "font-medium text-rose-700" : "text-slate-600"}`}
                          >
                            <span className="flex min-w-0 items-center gap-1.5">
                              <StatusIcon value={s.conclusion ?? s.status} />
                              <span className="min-w-0 [overflow-wrap:anywhere]">{s.name}</span>
                            </span>
                            <span className="shrink-0">{s.conclusion ?? s.status}</span>
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>
                ))
              )}
            </section>
          )}
        </div>
      )}
    </div>
  );
}
