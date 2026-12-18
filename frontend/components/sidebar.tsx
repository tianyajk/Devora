import { ArrowUpRight, BookOpen, FolderGit2, History, LayoutGrid, Monitor } from "lucide-react";

export const views = { overview: "系统概览", repos: "仓库管理", history: "检查记录" };
export type View = keyof typeof views;

export function Sidebar({ view, select }: { view: View; select: (view: View) => void }) {
  return (
    <aside className="flex shrink-0 flex-col border-b border-slate-200 bg-white px-4 py-4 md:sticky md:top-0 md:h-screen md:w-56 md:border-r md:border-b-0 md:py-7 lg:w-60">
      <div className="flex items-center gap-2.5 px-2">
        <span className="h-9 w-9 bg-[url('/icon.svg')] bg-contain" aria-hidden />
        <span className="text-[23px] font-bold tracking-tight">DevFlow</span>
        <span className="rounded-md bg-blue-50 px-1.5 py-0.5 text-xs font-bold text-blue-700">AI</span>
      </div>
      <div className="mt-11 mb-3 hidden px-3 text-xs font-medium text-slate-500 md:block">工作台</div>
      <nav className="mt-4 grid grid-cols-2 gap-1.5 text-sm sm:flex md:mt-0 md:flex-col" aria-label="工作台">
        {(["overview", "repos", "history"] as const).map(key => {
          const Icon = { overview: LayoutGrid, repos: FolderGit2, history: History }[key];
          return (
            <button key={key} onClick={() => select(key)} aria-current={view === key ? "page" : undefined}
              className="flex items-center gap-2.5 rounded-lg px-3 py-3 text-slate-600 hover:bg-slate-50 aria-[current=page]:bg-[#edf2ff] aria-[current=page]:font-semibold aria-[current=page]:text-[#3155d9]">
              <Icon size={18} />{views[key]}
            </button>
          );
        })}
        <a className="flex items-center gap-2 rounded-lg px-2 py-3 text-slate-600 hover:bg-slate-50 md:px-3"
          href="http://127.0.0.1:8000/docs" target="_blank" rel="noreferrer">
          <BookOpen size={18} className="block" />API 文档<ArrowUpRight className="ml-auto" size={15} />
        </a>
      </nav>
      <div className="mt-auto hidden items-center gap-3 border-t border-slate-200 px-2 pt-5 md:flex">
        <Monitor size={19} className="text-slate-500" />
        <span className="text-sm font-medium">本地开发环境</span>
        <span className="ml-auto font-mono text-xs text-slate-500">v0.1.0</span>
      </div>
    </aside>
  );
}
