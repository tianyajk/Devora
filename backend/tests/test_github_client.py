import unittest
from unittest.mock import patch

import httpx

from app.main import app


class GitHubClientTests(unittest.IsolatedAsyncioTestCase):
    async def test_queries_share_transport_even_after_error(self):
        # 记录两次请求实际使用的传输层对象，而不是只检查返回值。
        responses = [httpx.Response(404), httpx.Response(429)]
        transport = httpx.ASGITransport(app=app)
        async with (
            app.router.lifespan_context(app),
            httpx.AsyncClient(transport=transport, base_url="http://test") as client,
        ):
            with patch.object(
                httpx.AsyncHTTPTransport,
                "handle_async_request",
                autospec=True,
                side_effect=responses,
            ) as send:
                first = await client.get("/api/github/repos/octocat/absent")
                second = await client.get("/api/github/repos/octocat/Hello-World")
        self.assertEqual((first.status_code, second.status_code), (404, 429))
        first_call, second_call = send.await_args_list
        self.assertIs(first_call.args[0], second_call.args[0])
        self.assertEqual(second_call.args[1].url.path, "/repos/octocat/Hello-World")

    async def test_shutdown_closes_client_even_on_error(self):
        with self.assertRaisesRegex(ValueError, "interrupted"):
            async with app.router.lifespan_context(app):
                github = app.state.github
                raise ValueError("interrupted")
        with patch.object(httpx.AsyncHTTPTransport, "handle_async_request") as send:
            with self.assertRaises(RuntimeError):
                await github.get_repo("octocat", "Hello-World")
            send.assert_not_awaited()
