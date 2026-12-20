export type Kind = "issues" | "pull-requests" | "ci";

export interface ActivityMeta {
  labels?: string[];
  assignees?: string[];
  comments?: number;
  head?: string;
  base?: string;
  sha?: string;
  draft?: boolean;
  merged_at?: string | null;
  name?: string;
  branch?: string | null;
  event?: string;
  status?: string;
  conclusion?: string | null;
  run_number?: number;
}

export interface ActivityFile {
  filename: string;
  status: string;
  additions: number;
  deletions: number;
  patch: string | null;
}

export interface ActivityComment {
  author: string | null;
  path: string;
  body: string;
}

export interface ActivityStep {
  name: string;
  status: string;
  conclusion: string | null;
}

export interface ActivityJob {
  id?: number | null;
  name: string;
  status: string;
  conclusion: string | null;
  steps: ActivityStep[];
}

export interface ActivityExtra {
  files?: ActivityFile[];
  comments?: ActivityComment[];
  jobs?: ActivityJob[];
  truncated: boolean;
}

export interface Item {
  repo_id: number;
  github_id: number;
  number: number;
  title: string;
  state: string;
  author: string | null;
  created_at: string;
  updated_at: string;
  url: string;
}

export interface Detail extends Item {
  body: string | null;
  meta: ActivityMeta;
  extra: ActivityExtra | null;
}

export interface Page {
  items: Item[];
  total: number;
  page: number;
  page_size: number;
}

const INT64_ID_RE = /^[1-9]\d{0,18}$/;
const INT64_MAX = "9223372036854775807";
const PAGE_SIZE = 10;
const SYNC_LIMIT = 30;
const MAX_QUERY_LENGTH = 100;

export function isKind(s: string): s is Kind {
  return s === "issues" || s === "pull-requests" || s === "ci";
}

function isValidRepoId(id: string): boolean {
  return INT64_ID_RE.test(id) && (id.length < 19 || id <= INT64_MAX);
}

function assertRepoAndKind(repoId: string, kind: Kind): void {
  if (!isValidRepoId(repoId)) {
    throw new Error("仓库编号无效");
  }
  if (!isKind(kind)) {
    throw new Error("模块类型无效");
  }
}

function assertItemNumber(number: number): void {
  if (!Number.isSafeInteger(number) || number <= 0) {
    throw new Error("条目编号无效");
  }
}

function extractDetail(data: unknown): string | null {
  if (typeof data === "object" && data !== null && "detail" in data) {
    const detail = data.detail;
    return typeof detail === "string" && detail.trim() ? detail : null;
  }
  return null;
}

function fallbackError(status: number): string {
  if (status === 404) return "未找到对应数据";
  if (status === 422) return "请求参数无效，请检查后重试";
  if (status === 502) return "后端服务未响应，请检查连接后重试";
  if (status === 503) return "服务暂不可用，请稍后重试";
  return "活动数据服务异常，请重试";
}

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch("/api/repos" + path, { cache: "no-store", ...options }).catch(() => {
    throw new Error("网络连接失败，请稍后重试");
  });
  const data: unknown = await response.json().catch(() => null);
  if (!response.ok || data === null) {
    const detail = extractDetail(data);
    if (response.status === 429) {
      const retryAfter = response.headers.get("Retry-After")?.trim();
      const base = detail ?? "请求过于频繁，请稍后重试";
      if (retryAfter && /^\d+$/.test(retryAfter) && !base.includes(retryAfter)) {
        throw new Error(`${base}（约 ${retryAfter} 秒后可重试）`);
      }
      throw new Error(base);
    }
    if (detail) {
      throw new Error(detail);
    }
    throw new Error(fallbackError(response.status));
  }
  return data as T;
}

export async function listItems(
  repoId: string,
  kind: Kind,
  q: string,
  state: string,
  page: number,
): Promise<Page> {
  assertRepoAndKind(repoId, kind);
  if (!Number.isSafeInteger(page) || page < 1) {
    throw new Error("页码必须为正整数");
  }
  const trimmedQ = q.trim();
  if (trimmedQ.length > MAX_QUERY_LENGTH) {
    throw new Error("搜索关键词最多 100 个字符");
  }
  const trimmedState = state.trim();
  const params = new URLSearchParams({
    page: String(page),
    page_size: String(PAGE_SIZE),
  });
  if (trimmedQ) params.set("q", trimmedQ);
  if (trimmedState) params.set("state", trimmedState);
  return request<Page>(`/${repoId}/${kind}?${params.toString()}`);
}

export async function getItem(repoId: string, kind: Kind, number: number): Promise<Detail> {
  assertRepoAndKind(repoId, kind);
  assertItemNumber(number);
  return request<Detail>(`/${repoId}/${kind}/${number}`);
}

export async function syncItems(repoId: string, kind: Kind): Promise<{ synced: number }> {
  assertRepoAndKind(repoId, kind);
  const params = new URLSearchParams({ limit: String(SYNC_LIMIT) });
  return request<{ synced: number }>(`/${repoId}/${kind}/sync?${params.toString()}`, {
    method: "POST",
  });
}

export async function syncExtra(repoId: string, kind: Kind, number: number): Promise<Detail> {
  assertRepoAndKind(repoId, kind);
  if (kind === "issues") {
    throw new Error("Issues 不支持同步详情");
  }
  assertItemNumber(number);
  return request<Detail>(`/${repoId}/${kind}/${number}/sync`, {
    method: "POST",
  });
}

export interface AnalysisRecord {
  id: number;
  model: string;
  created_at: string;
  elapsed_ms: number;
  total_tokens: number | null;
  warnings: string[];
  stale: boolean;
  result: { summary: string; action_items: string[]; [key: string]: string | string[] };
}

export function analyze(repoId: string, kind: Kind, number: number) {
  assertRepoAndKind(repoId, kind);
  assertItemNumber(number);
  return request<AnalysisRecord>(`/${repoId}/${kind}/${number}/analyze`, { method: "POST" });
}

export function analysisHistory(repoId: string, kind: Kind, number: number, before?: number) {
  assertRepoAndKind(repoId, kind);
  assertItemNumber(number);
  return request<{ items: AnalysisRecord[]; has_more: boolean }>(
    `/${repoId}/${kind}/${number}/analyses${before ? "?before=" + before : ""}`,
  );
}
