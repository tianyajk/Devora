import { type Check, formatTime } from "@/lib/health";
import { Status } from "./status";

export function HistoryTable({ checks }: { checks: Check[] }) {
  return (
    <div className="panel overflow-x-auto">
      <table className="w-full text-left text-sm whitespace-nowrap">
        <thead>
          <tr><th>检查时间</th><th>后端服务</th><th>数据库</th><th>总耗时</th><th>触发方式</th></tr>
        </thead>
        <tbody>
          {checks.map(check => (
            <tr key={check.time}>
              <td className="font-mono">{formatTime(check.time)}</td>
              <td><Status value={check.backend} /></td>
              <td><Status value={check.database} /></td>
              <td className="font-mono">{check.elapsed} ms</td>
              <td>{check.trigger}</td>
            </tr>
          ))}
          {!checks.length && <tr><td colSpan={5} className="text-center text-slate-500">暂无检查记录</td></tr>}
        </tbody>
      </table>
    </div>
  );
}
