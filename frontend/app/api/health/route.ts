import type { Health } from "@/lib/health";

export async function GET() {
  try {
    const res = await fetch("http://127.0.0.1:8000/health", {
      cache: "no-store",
      signal: AbortSignal.timeout(5000),
    });
    const data: Health = await res.json();
    if (data.backend !== true || typeof data.database !== "boolean") {
      throw new Error("Unexpected health response");
    }
    return Response.json(data, { status: res.status });
  } catch {
    // 后端未响应时，前端并不知道数据库是否离线。
    return Response.json({ backend: false, database: null, database_ms: null }, { status: 502 });
  }
}
