export type Repo = {
  id: number;
  github_id: number;
  owner: string;
  name: string;
  description: string | null;
  language: string | null;
  default_branch: string;
  created_at: string;
  updated_at: string;
};

const REPO_ID_RE = /^[1-9]\d{0,18}$/;

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch("/api/repos" + path, { cache: "no-store", ...options })
    .catch(() => { throw new Error("网络连接失败，请稍后重试"); });
  const data = await response.json().catch(() => null);
  if (!response.ok || data === null) {
    if (response.status === 422) {
      throw new Error(path === "/connect" ? "请输入 https://github.com/owner/repo 格式的仓库地址" : "仓库编号无效");
    }
    throw new Error(typeof data?.detail === "string" ? data.detail : "仓库服务异常，请重试");
  }
  return data;
}

export const listRepos = () => request<Repo[]>("");
export async function getRepo(id: string): Promise<Repo> {
  if (!REPO_ID_RE.test(id)) {
    throw new Error("仓库编号无效");
  }
  return request<Repo>(`/${id}`);
}
export const connectRepo = (url: string) => request<{ created: boolean }>("/connect", {
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify({ url }),
});
export const syncRepo = (id: number) => request<Repo>(`/${id}/sync`, { method: "POST" });
