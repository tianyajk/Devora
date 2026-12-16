export type Health = {
  backend: boolean;
  database: boolean | null;
  database_ms: number | null;
};

export type Check = Health & {
  time: number;
  elapsed: number;
  trigger: "自动" | "手动";
};

export async function readHealth(trigger: Check["trigger"]): Promise<Check> {
  const start = performance.now();
  const res = await fetch("/api/health", { cache: "no-store", signal: AbortSignal.timeout(8000) });
  const health: Health = await res.json();
  if (typeof health.backend !== "boolean") throw new Error("Invalid response");
  return {
    ...health,
    time: Date.now(),
    elapsed: Math.round(performance.now() - start),
    trigger,
  };
}

export function formatTime(time: number) {
  return new Date(time).toLocaleTimeString("zh-CN", { hour12: false });
}
