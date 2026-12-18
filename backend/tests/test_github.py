import unittest
from unittest.mock import patch

import httpx

from app.main import app

PATH = "/api/github/repos/spring-projects/spring-boot"
GITHUB_URL = "https://api.github.com/repos/spring-projects/spring-boot"


class GitHubTests(unittest.IsolatedAsyncioTestCase):
    async def query(self, upstream, path=PATH, *, expect_request=True):
        # 只模拟 GitHub 的网络响应，保留 FastAPI 生命周期、依赖注入和 URL 拼接。
        attempts = 3 if isinstance(upstream, (httpx.TimeoutException, httpx.NetworkError)) else 1
        transport = httpx.ASGITransport(app=app)
        async with (
            app.router.lifespan_context(app),
            httpx.AsyncClient(transport=transport, base_url="http://test") as client,
        ):
            with patch.object(
                httpx.AsyncHTTPTransport, "handle_async_request", side_effect=[upstream] * attempts
            ) as send:
                response = await client.get(path)
        if expect_request:
            self.assertEqual(send.await_count, attempts)
            request = send.await_args.args[0]
            self.assertEqual(request.method, "GET")
            self.assertEqual(str(request.url), GITHUB_URL)
        else:
            send.assert_not_awaited()
        return response

    def github_response(self, status, payload):
        return httpx.Response(status, json=payload, request=httpx.Request("GET", GITHUB_URL))

    async def test_returns_only_public_summary_fields(self):
        summary = {
            "id": 123,
            "name": "spring-boot",
            "full_name": "spring-projects/spring-boot",
            "description": None,
            "language": None,
            "stargazers_count": 42,
            "default_branch": "main",
        }
        response = await self.query(self.github_response(200, {**summary, "owner": {}}))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), summary)

    async def test_not_found(self):
        response = await self.query(self.github_response(404, {"message": "Not Found"}))
        self.assertEqual(response.status_code, 404)
        self.assertIn("仓库", response.json()["detail"])

    async def test_timeout(self):
        response = await self.query(httpx.ReadTimeout("slow"))
        self.assertEqual(response.status_code, 504)

    async def test_network_failure(self):
        response = await self.query(httpx.ConnectError("offline"))
        self.assertEqual(response.status_code, 502)

    async def test_forbidden_is_not_always_rate_limiting(self):
        for remaining, expected in [("0", 429), ("12", 403)]:
            with self.subTest(remaining=remaining):
                upstream = self.github_response(403, {})
                upstream.headers["x-ratelimit-remaining"] = remaining
                response = await self.query(upstream)
                self.assertEqual(response.status_code, expected)

    async def test_invalid_response(self):
        response = await self.query(self.github_response(200, {"id": 123}))
        self.assertEqual(response.status_code, 502)

    async def test_rate_limit(self):
        response = await self.query(self.github_response(429, {}))
        self.assertEqual(response.status_code, 429)

    async def test_rejects_invalid_repository_before_request(self):
        response = await self.query(
            None, "/api/github/repos/octocat/bad%3Fname", expect_request=False
        )
        self.assertEqual(response.status_code, 422)
