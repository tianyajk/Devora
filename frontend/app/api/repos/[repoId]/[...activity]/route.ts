import { proxyRepos } from "../../proxy";

type RouteContext = {
  params: Promise<{ repoId: string; activity: string[] }>;
};

const INT64_ID_RE = /^[1-9]\d{0,18}$/;
const INT64_MAX = "9223372036854775807";
const MAX_QUERY_LENGTH = 100;
const DEFAULT_SYNC_LIMIT = 30;

function isValidId(value: string): boolean {
  return INT64_ID_RE.test(value) && (value.length < 19 || value <= INT64_MAX);
}

function isKind(value: string): boolean {
  return value === "issues" || value === "pull-requests" || value === "ci";
}

function jsonError(detail: string, status: number): Response {
  return Response.json({ detail }, { status });
}

function parsePositiveInt(raw: string, max?: number): number | null {
  if (!/^[1-9]\d{0,8}$/.test(raw)) {
    return null;
  }
  const num = Number(raw);
  if (max !== undefined && num > max) {
    return null;
  }
  return num;
}

export async function GET(request: Request, context: RouteContext): Promise<Response> {
  const { repoId, activity } = await context.params;
  if (!isValidId(repoId)) {
    return jsonError("仓库编号无效", 422);
  }
  if (!activity || activity.length === 0 || activity.length > 3) {
    return jsonError("接口不存在", 404);
  }

  const kind = activity[0];
  if (!kind || !isKind(kind)) {
    return jsonError("接口不存在", 404);
  }

  if (activity.length === 3) {
    const [, number, action] = activity;
    if (action !== "analyses") return jsonError("接口不存在", 404);
    if (!isValidId(number)) return jsonError("条目编号无效", 422);
    const before = new URL(request.url).searchParams.get("before");
    if (before !== null && !isValidId(before)) return jsonError("历史游标无效", 422);
    return proxyRepos(`/${repoId}/${kind}/${number}/analyses${before ? "?before=" + before : ""}`);
  }

  // 详情：GET /api/repos/{repoId}/{kind}/{number}
  if (activity.length === 2) {
    const itemNumber = activity[1];
    if (!itemNumber) {
      return jsonError("接口不存在", 404);
    }
    if (itemNumber === "sync") {
      return Response.json({ detail: "请使用 POST 方法触发同步" }, { status: 405, headers: { Allow: "POST" } });
    }
    if (!isValidId(itemNumber)) {
      return jsonError("条目编号无效", 422);
    }
    return proxyRepos(`/${repoId}/${kind}/${itemNumber}`);
  }

  // 列表：GET /api/repos/{repoId}/{kind}，仅转发白名单查询参数
  const { searchParams } = new URL(request.url);
  const forward = new URLSearchParams();

  const q = searchParams.get("q")?.trim() ?? "";
  if (q.length > MAX_QUERY_LENGTH) {
    return jsonError("搜索关键词最多 100 个字符", 422);
  }
  if (q) {
    forward.set("q", q);
  }

  const state = searchParams.get("state")?.trim() ?? "";
  if (state) {
    forward.set("state", state);
  }

  const rawPage = searchParams.get("page")?.trim() ?? "";
  if (rawPage) {
    const page = parsePositiveInt(rawPage);
    if (page === null) {
      return jsonError("页码必须为正整数", 422);
    }
    forward.set("page", String(page));
  }

  const rawPageSize = searchParams.get("page_size")?.trim() ?? "";
  if (rawPageSize) {
    const pageSize = parsePositiveInt(rawPageSize, 100);
    if (pageSize === null) {
      return jsonError("每页条数须在 1 到 100 之间", 422);
    }
    forward.set("page_size", String(pageSize));
  }

  const query = forward.toString();
  return proxyRepos(query ? `/${repoId}/${kind}?${query}` : `/${repoId}/${kind}`);
}

export async function POST(request: Request, context: RouteContext): Promise<Response> {
  const { repoId, activity } = await context.params;
  if (!isValidId(repoId)) {
    return jsonError("仓库编号无效", 422);
  }
  if (!activity || (activity.length !== 2 && activity.length !== 3)) {
    return jsonError("接口不存在", 404);
  }

  const kind = activity[0];
  if (!kind || !isKind(kind)) {
    return jsonError("接口不存在", 404);
  }

  // 列表同步：POST /api/repos/{repoId}/{kind}/sync?limit=30
  if (activity.length === 2) {
    if (activity[1] !== "sync") {
      return jsonError("接口不存在", 404);
    }
    const rawLimit = new URL(request.url).searchParams.get("limit")?.trim() ?? "";
    let limit = DEFAULT_SYNC_LIMIT;
    if (rawLimit) {
      const parsed = parsePositiveInt(rawLimit, 100);
      if (parsed === null) {
        return jsonError("同步数量须在 1 到 100 之间", 422);
      }
      limit = parsed;
    }
    const forward = new URLSearchParams({ limit: String(limit) });
    return proxyRepos(`/${repoId}/${kind}/sync?${forward.toString()}`, request);
  }

  // 详情同步：POST /api/repos/{repoId}/{kind}/{number}/sync（不支持 issues）
  const itemNumber = activity[1];
  const action = activity[2];
  if (action === "analyze") {
    if (!isValidId(itemNumber)) return jsonError("条目编号无效", 422);
    return proxyRepos(`/${repoId}/${kind}/${itemNumber}/analyze`, request);
  }
  if (!itemNumber || action !== "sync") {
    return jsonError("接口不存在", 404);
  }
  if (kind === "issues") {
    return jsonError("Issues 不支持同步详情", 404);
  }
  if (!isValidId(itemNumber)) {
    return jsonError("条目编号无效", 422);
  }
  return proxyRepos(`/${repoId}/${kind}/${itemNumber}/sync`, request);
}
