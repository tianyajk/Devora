import { CircleCheck, CircleAlert, Database, LoaderCircle, Server } from "lucide-react";
import { type Check, formatTime } from "@/lib/health";

export function Status({ value }: { value: boolean | null | undefined }) {
  const style = value == null ? "bg-slate-100 text-slate-600" :
    value ? "bg-emerald-50 text-emerald-700" : "bg-rose-50 text-rose-700";
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-medium ${style}`}>
      <span className="h-1.5 w-1.5 rounded-full bg-current" />
      {value === undefined ? "检查中" : value === null ? "未知" : value ? "在线" : "离线"}
    </span>
  );
}

export function Summary({ check, error }: { check?: Check; error: boolean }) {
  const ready = check?.backend && check.database;
  const waiting = !check && !error;
  const Icon = waiting ? LoaderCircle : ready ? CircleCheck : CircleAlert;
  const title = error ? "检查请求失败" : waiting ? "正在检查服务" : ready ? "所有服务运行正常" :
    check?.backend ? "数据库连接异常" : "后端服务未响应";
  return (
    <section aria-live="polite" className={`summary ${ready ? "healthy" : waiting ? "pending" : "warning"}`}>
      <div className="relative z-10 flex items-center gap-4 md:gap-5">
        <div className="rounded-full bg-white/80 p-2.5 shadow-xs">
          <Icon size={32} className={waiting ? "animate-spin" : ""} />
        </div>
        <div>
          <h2 className="text-lg font-semibold text-slate-900 md:text-xl">{title}</h2>
          <p className="mt-2 text-sm text-slate-600">
            {check ? `上次检查 ${formatTime(check.time)}  ·  每 30 秒自动检查` :
              error ? "请稍后重新检查" : "正在连接本地开发环境…"}
          </p>
        </div>
      </div>
    </section>
  );
}

export function ServiceCard({ kind, check, error }: { kind: "api" | "db"; check?: Check; error: boolean }) {
  const api = kind === "api";
  const Icon = api ? Server : Database;
  const value = error ? null : api ? check?.backend : check?.database;
  const latency = api ? check?.elapsed : check?.database_ms;
  return (
    <article className="panel p-5 lg:p-6">
      <div className="flex items-center gap-3.5">
        <div className={`rounded-xl p-3 ${api ? "bg-blue-50 text-blue-600" : "bg-violet-50 text-violet-600"}`}>
          <Icon size={23} />
        </div>
        <div className="grow">
          <h3 className="font-semibold">{api ? "后端服务" : "数据库"}</h3>
          <p className="mt-0.5 text-sm text-slate-500">{api ? "FastAPI" : "PostgreSQL"}</p>
        </div>
        <Status value={value} />
      </div>
      <div className="mt-5 flex items-center justify-between border-t border-slate-100 pt-4 text-sm text-slate-500">
        <span>{api ? "请求总耗时" : "连接与查询耗时"}</span>
        <span className="font-mono font-medium text-slate-800">{value && latency != null ? `${latency} ms` : "—"}</span>
      </div>
    </article>
  );
}
