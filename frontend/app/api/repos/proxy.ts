// 仅由服务端路由调用；后端地址不取自浏览器，且不转发 Cookie 和认证头。
export async function proxyRepos(path: string, request?: Request) {
  if (request?.headers.get("sec-fetch-site") === "cross-site") {
    return Response.json({ detail: "仅支持本站请求" }, { status: 403 });
  }
  try {
    const backend = process.env.DEVORA_BACKEND_URL || process.env.DEVFLOW_BACKEND_URL || "http://127.0.0.1:8000";
    const response = await fetch(backend + "/api/repos" + path, {
      method: request ? "POST" : "GET",
      headers: { "Content-Type": "application/json" },
      body: path === "/connect" ? await request?.text() : undefined,
      cache: "no-store",
      redirect: "error",
      signal: AbortSignal.timeout(path.endsWith("/analyze") ? 90000 : 40000),
    });
    const headers = new Headers({ "Cache-Control": "no-store" });
    const wait = response.headers.get("Retry-After");
    if (wait) headers.set("Retry-After", wait);
    return Response.json(await response.json(), { status: response.status, headers });
  } catch {
    return Response.json({ detail: "仓库服务未响应，请检查后端连接后重试" }, { status: 502 });
  }
}
