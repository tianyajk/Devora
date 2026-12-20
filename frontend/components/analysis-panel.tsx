"use client";

import { useEffect, useRef, useState } from "react";
import { History, Loader2, Sparkles } from "lucide-react";
import { analyze, analysisHistory, type AnalysisRecord, type Detail, type Kind } from "../lib/activity";

const labels: Record<string, string> = {
  category: "分类", priority: "优先级", complexity: "复杂度", suggested_area: "负责方向",
  risk: "风险", failed_step: "失败步骤", evidence: "错误证据", possible_causes: "可能原因",
  potential_bugs: "潜在缺陷", performance: "性能", code_quality: "代码质量",
  test_suggestions: "测试建议", review_draft: "评审草稿", fix_suggestions: "修复建议",
  action_items: "下一步",
};
const values: Record<string, string> = {
  low: "低", medium: "中", high: "高", bug: "缺陷", feature: "新功能",
  question: "咨询", docs: "文档", other: "其他",
};

function Result({ record }: { record: AnalysisRecord }) {
  const { result, warnings, stale, model, elapsed_ms, total_tokens } = record;
  return (
    <div className="mt-3 space-y-2.5 border-t border-indigo-100 pt-3 text-xs leading-5">
      {stale && <p className="font-medium text-amber-800">已过期 · 本地数据已有变化，请重新分析。</p>}
      {warnings.map(w => <p key={w} className="text-amber-800">{w}</p>)}
      <p className="text-sm font-medium leading-6 text-slate-900">{result.summary}</p>
      <dl className="space-y-2">
        {Object.entries(labels).map(([key, label]) => {
          const value = result[key];
          if (!value || !value.length) return null;
          return (
            <div key={key} className="grid gap-0.5 sm:grid-cols-[5rem_1fr] sm:gap-3">
              <dt className="font-medium text-slate-500">{label}</dt>
              <dd className="min-w-0 whitespace-pre-wrap text-slate-800">
                {Array.isArray(value) ? (
                  <ul className="list-disc space-y-1 pl-4 marker:text-indigo-400">
                    {value.map((v, i) => <li key={i}>{v}</li>)}
                  </ul>
                ) : ["risk", "complexity", "category"].includes(key) ? values[value] ?? value : value}
              </dd>
            </div>
          );
        })}
      </dl>
      <p className="border-t border-slate-100 pt-2 text-slate-500">
        {model} · {(elapsed_ms / 1000).toFixed(2)} 秒 · {total_tokens === null ? "未返回用量" : total_tokens + " tokens"}
      </p>
    </div>
  );
}

interface Props { repoId: string; kind: Kind; detail: Detail; syncing: boolean; failed: boolean }

export function AnalysisPanel({ repoId, kind, detail, syncing, failed }: Props) {
  const [items, setItems] = useState<AnalysisRecord[]>([]);
  const [more, setMore] = useState(false);
  const [index, setIndex] = useState(0);
  const [busy, setBusy] = useState<"history" | "analyze" | null>("history");
  const [error, setError] = useState("");
  const [reload, setReload] = useState(0);
  const version = useRef(0);
  const number = detail.number;
  useEffect(() => {
    const id = ++version.current;
    setBusy("history");
    setError("");
    analysisHistory(repoId, kind, number).then(page => {
      if (id !== version.current) return;
      setItems(page.items);
      setIndex(0);
      setMore(page.has_more);
    }).catch(e => {
      if (id === version.current) setError(e.message);
    }).finally(() => {
      if (id === version.current) setBusy(null);
    });
    return () => { version.current++; };
  }, [repoId, kind, number, detail, reload]);

  async function run(action: "history" | "analyze") {
    if (busy || syncing) return;
    const id = version.current;
    setBusy(action);
    setError("");
    try {
      if (action === "analyze") {
        const row = await analyze(repoId, kind, number);
        if (version.current !== id) return;
        setItems([row, ...items]);
        setIndex(0);
      } else {
        const page = await analysisHistory(repoId, kind, number, items.at(-1)?.id);
        if (version.current !== id) return;
        if (page.items.length) setIndex(items.length);
        setItems([...items, ...page.items]);
        setMore(page.has_more);
      }
    } catch (e) {
      if (version.current === id) setError(e instanceof Error ? e.message : "请求失败，请重试");
    } finally {
      if (version.current === id) setBusy(null);
    }
  }

  const blocked = kind === "ci" && !failed ? "仅诊断失败或中断的运行"
    : kind !== "issues" && !detail.extra ? (kind === "ci" ? "请先同步任务" : "请先同步变更") : "";
  const title = kind === "ci" ? "失败诊断" : kind === "issues" ? "问题分析" : "变更审查";
  return (
    <section aria-label="AI 分析" className="rounded-lg border border-indigo-200 bg-white p-3 [overflow-wrap:anywhere] sm:p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h4 className="inline-flex items-center gap-1.5 font-semibold text-indigo-800">
          <Sparkles size={16} aria-hidden />AI {title}
        </h4>
        <button type="button" disabled={!!blocked || !!busy || syncing} onClick={() => void run("analyze")}
          className="inline-flex items-center gap-1.5 rounded-md bg-indigo-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-indigo-700 disabled:opacity-50">
          {busy === "analyze" && <Loader2 size={14} className="animate-spin" aria-hidden />}
          {busy === "analyze" ? "分析中…" : items.length ? "重新分析" : "开始分析"}
        </button>
      </div>
      <p className="mt-2 text-xs leading-5 text-slate-500" role="status">
        {blocked || (busy === "history" ? "读取分析历史…" :
          "点击分析将把" + (kind === "issues" ? "问题标题、正文与标签" : kind === "ci" ? "运行标题、失败步骤与日志摘要" : "PR 标题、描述、变更片段与评论") + "发送给配置的模型。")}
      </p>
      {error && <p role="alert" className="mt-2 text-xs text-rose-700">{error}
        <button type="button" className="ml-2 underline" onClick={() => setReload(n => n + 1)}>刷新历史</button>
      </p>}
      {items.length > 0 && <div className="mt-3 flex flex-wrap items-center gap-2 text-xs text-slate-600">
        <History size={14} aria-hidden />
        <select aria-label="分析历史" value={index} onChange={e => setIndex(Number(e.target.value))}
          className="min-w-0 max-w-full rounded border border-slate-200 bg-white px-2 py-1">
          {items.map((it, i) => <option key={it.id} value={i}>
            {i === 0 ? "最新 · " : ""}{new Date(it.created_at).toLocaleString("zh-CN")} · #{it.id}{it.stale ? " 已过期" : ""}
          </option>)}
        </select>
        {more && <button type="button" disabled={!!busy || syncing} className="text-indigo-700" onClick={() => void run("history")}>更早记录</button>}
      </div>}
      {items[index] && <Result record={items[index]} />}
    </section>
  );
}
