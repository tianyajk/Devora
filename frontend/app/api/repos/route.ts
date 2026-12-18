import { proxyRepos } from "./proxy";

export function GET() {
  return proxyRepos("");
}
