import { proxyRepos } from "../../proxy";

export async function POST(request: Request, context: { params: Promise<{ repoId: string }> }) {
  const { repoId } = await context.params;
  if (!/^[1-9]\d{0,18}$/.test(repoId)) {
    return Response.json({ detail: "仓库编号无效" }, { status: 422 });
  }
  return proxyRepos(`/${repoId}/sync`, request);
}
