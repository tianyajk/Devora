from collections.abc import Callable
import unittest
from unittest.mock import patch

import httpx
from pydantic import SecretStr

from app.services.github.client import GitHubClient
from app.main import app


class TestGitHubAuthAndRetry(unittest.IsolatedAsyncioTestCase):
    async def _client_get(
        self, handler: Callable[[httpx.Request], httpx.Response], token: SecretStr | None = None
    ) -> bytes:
        client = GitHubClient(token=token)
        try:
            with patch.object(GitHubClient, "_backoff_delay", return_value=0.0), patch.object(
                httpx.AsyncHTTPTransport, "handle_async_request", side_effect=handler
            ):
                return await client.get_repo("octocat", "demo")
        finally:
            await client.aclose()

    async def _api_get(
        self, handler: Callable[[httpx.Request], httpx.Response], token: SecretStr | None = None
    ) -> httpx.Response:
        client = GitHubClient(token=token)
        prev = getattr(app.state, "github", None)
        app.state.github = client
        try:
            with patch.object(GitHubClient, "_backoff_delay", return_value=0.0), patch.object(
                httpx.AsyncHTTPTransport, "handle_async_request", side_effect=handler
            ):
                async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as api:
                    return await api.get("/api/github/repos/octocat/demo")
        finally:
            await client.aclose()
            if prev is None and hasattr(app.state, "github"):
                delattr(app.state, "github")
            elif prev is not None:
                app.state.github = prev

    async def test_bearer_header_with_and_without_token(self) -> None:
        seen: list[str | None] = []
        def handler(req: httpx.Request) -> httpx.Response:
            seen.append(req.headers.get("authorization"))
            return httpx.Response(200, content=b"{}")
        await self._client_get(handler, token=SecretStr(" dummy-token "))
        await self._client_get(handler, token=None)
        await self._client_get(handler, token=SecretStr("   "))
        self.assertEqual(seen, ["Bearer dummy-token", None, None])

    async def test_cross_origin_redirect_does_not_leak_token(self) -> None:
        seen: list[httpx.Request] = []
        def handler(req: httpx.Request) -> httpx.Response:
            seen.append(req)
            return httpx.Response(302, headers={"Location": "https://evil.example/steal"})
        res = await self._api_get(handler, token=SecretStr("dummy-token"))
        self.assertEqual(res.status_code, 502)
        self.assertEqual([r.url.host for r in seen], ["api.github.com"])
        with self.assertRaises(httpx.RequestError) as ctx:
            await self._client_get(handler, token=SecretStr("dummy-token"))
        self.assertNotIn("authorization", ctx.exception.request.headers)

    async def test_401_403_and_429_mapping_without_retry(self) -> None:
        cases = [(401, {}, 401, None), (403, {"Retry-After": "12"}, 429, "12"), (403, {}, 403, None), (429, {"Retry-After": "7"}, 429, "7")]
        for status, headers, expected, retry_after in cases:
            calls = 0
            def handler(_req: httpx.Request, s: int = status, h: dict[str, str] = headers) -> httpx.Response:
                nonlocal calls
                calls += 1
                return httpx.Response(s, headers=h)
            res = await self._api_get(handler, token=SecretStr("dummy-token"))
            self.assertEqual((res.status_code, calls), (expected, 1))
            if retry_after is not None:
                self.assertEqual(res.headers.get("retry-after"), retry_after)

    async def test_transient_retry_and_5xx_exhaustion(self) -> None:
        for mode in ("5xx", "timeout"):
            calls = 0
            def retry_ok(req: httpx.Request, m: str = mode) -> httpx.Response:
                nonlocal calls
                calls += 1
                if calls == 1:
                    if m == "timeout":
                        raise httpx.ReadTimeout("timeout", request=req)
                    return httpx.Response(503)
                return httpx.Response(200, content=b'{"ok":true}')
            self.assertEqual(await self._client_get(retry_ok), b'{"ok":true}')
            self.assertEqual(calls, 2)
        exhausted = 0
        def always_503(_req: httpx.Request) -> httpx.Response:
            nonlocal exhausted
            exhausted += 1
            return httpx.Response(503)
        res = await self._api_get(always_503)
        self.assertEqual((res.status_code, exhausted), (502, 3))
