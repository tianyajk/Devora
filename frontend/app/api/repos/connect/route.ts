import { proxyRepos } from "../proxy";

export function POST(request: Request) {
  return proxyRepos("/connect", request);
}
