import json
import unittest
from unittest.mock import patch

import httpx
from pydantic import SecretStr

from app.services.github.client import GitHubClient


class GitHubPaginationTests(unittest.IsolatedAsyncioTestCase):
    async def test_get_pages_fetches_65_entries_and_preserves_link_filters(self) -> None:
        client = GitHubClient()
        self.addAsyncCleanup(client.aclose)

        seen_requests: list[httpx.Request] = []
        base = "https://api.github.com/repos/octocat/hello/commits"
        all_items = [{"id": i} for i in range(1, 66)]
        pages_by_num = {
            "1": (
                all_items[0:30],
                f'<{base}?sha=main&per_page=30&page=2&cursor=c2>; rel="next", <{base}?page=3>; rel="last"',
            ),
            "2": (
                all_items[30:60],
                f'<{base}?sha=main&per_page=30&page=3&cursor=c3>; rel="next"',
            ),
            "3": (all_items[60:65], None),
        }

        async def handler(request: httpx.Request) -> httpx.Response:
            seen_requests.append(request)
            page = request.url.params["page"]
            payload, link = pages_by_num[page]
            headers = {"Link": link} if link else {}
            return httpx.Response(200, json=payload, headers=headers)

        with patch.object(
            httpx.AsyncHTTPTransport, "handle_async_request", side_effect=handler
        ):
            raw_pages = [
                page
                async for page in client.get_pages(
                    "/repos/octocat/hello/commits",
                    params={"sha": "main", "per_page": 30, "page": 1},
                )
            ]

        decoded_pages = [json.loads(page) for page in raw_pages]
        self.assertEqual([len(p) for p in decoded_pages], [30, 30, 5])
        self.assertEqual([item for p in decoded_pages for item in p], all_items)
        self.assertEqual(len(seen_requests), 3)
        self.assertEqual(
            dict(seen_requests[0].url.params),
            {"sha": "main", "per_page": "30", "page": "1"},
        )
        self.assertEqual(
            dict(seen_requests[1].url.params),
            {"sha": "main", "per_page": "30", "page": "2", "cursor": "c2"},
        )
        self.assertEqual(
            dict(seen_requests[2].url.params),
            {"sha": "main", "per_page": "30", "page": "3", "cursor": "c3"},
        )

    async def test_get_pages_single_object_and_empty_array(self) -> None:
        client = GitHubClient()
        self.addAsyncCleanup(client.aclose)

        for payload in ({"total_count": 1, "items": [{"id": 1}]}, []):
            with self.subTest(payload=payload):
                async def handler(
                    request: httpx.Request, body: object = payload
                ) -> httpx.Response:
                    return httpx.Response(200, json=body)

                with patch.object(
                    httpx.AsyncHTTPTransport, "handle_async_request", side_effect=handler
                ) as mock_send:
                    pages = [page async for page in client.get_pages("/search/issues")]

                self.assertEqual(mock_send.call_count, 1)
                self.assertEqual(len(pages), 1)
                self.assertIsInstance(pages[0], bytes)
                self.assertEqual(json.loads(pages[0]), payload)

    async def test_get_pages_page_two_429_raises_without_retry(self) -> None:
        client = GitHubClient()
        self.addAsyncCleanup(client.aclose)

        async def handler(request: httpx.Request) -> httpx.Response:
            if request.url.params.get("page") == "2":
                return httpx.Response(429, json={"message": "rate limited"})
            return httpx.Response(
                200,
                json=[{"id": 1}],
                headers={
                    "Link": '<https://api.github.com/repos/o/r/commits?page=2>; rel="next"'
                },
            )

        collected: list[bytes] = []
        with patch.object(
            httpx.AsyncHTTPTransport, "handle_async_request", side_effect=handler
        ) as mock_send:
            with self.assertRaises(httpx.HTTPStatusError) as ctx:
                async for page in client.get_pages("/repos/o/r/commits"):
                    collected.append(page)

        self.assertEqual(len(collected), 1)
        self.assertEqual(ctx.exception.response.status_code, 429)
        self.assertEqual(mock_send.call_count, 2)

    async def test_get_pages_max_pages_exact_without_next_succeeds(self) -> None:
        client = GitHubClient()
        self.addAsyncCleanup(client.aclose)

        async def handler(request: httpx.Request) -> httpx.Response:
            if request.url.params.get("page") == "2":
                return httpx.Response(200, json=[{"id": 2}])
            return httpx.Response(
                200,
                json=[{"id": 1}],
                headers={
                    "Link": '<https://api.github.com/repos/o/r/commits?page=2>; rel="next"'
                },
            )

        with patch.object(
            httpx.AsyncHTTPTransport, "handle_async_request", side_effect=handler
        ) as mock_send:
            pages = [
                page async for page in client.get_pages("/repos/o/r/commits", max_pages=2)
            ]

        self.assertEqual(len(pages), 2)
        self.assertEqual(mock_send.call_count, 2)

    async def test_get_pages_max_pages_with_next_yields_current_then_raises(self) -> None:
        client = GitHubClient()
        self.addAsyncCleanup(client.aclose)

        async def handler(request: httpx.Request) -> httpx.Response:
            page = int(request.url.params.get("page", "1"))
            return httpx.Response(
                200,
                json=[{"id": page}],
                headers={
                    "Link": f'<https://api.github.com/repos/o/r/commits?page={page + 1}>; rel="next"'
                },
            )

        collected: list[bytes] = []
        with patch.object(
            httpx.AsyncHTTPTransport, "handle_async_request", side_effect=handler
        ) as mock_send:
            with self.assertRaises(httpx.RequestError) as ctx:
                async for page in client.get_pages("/repos/o/r/commits", max_pages=2):
                    collected.append(page)

        self.assertEqual([json.loads(p) for p in collected], [[{"id": 1}], [{"id": 2}]])
        self.assertIsNotNone(ctx.exception.request)
        self.assertEqual(mock_send.call_count, 2)

    async def test_get_pages_rejects_invalid_max_pages_before_io(self) -> None:
        client = GitHubClient()
        self.addAsyncCleanup(client.aclose)

        async def fail_if_called(request: httpx.Request) -> httpx.Response:
            raise AssertionError("network should not be called")

        for bad_cap in (0, -1, False, True, 1.5, "2"):
            with self.subTest(max_pages=bad_cap):
                with patch.object(
                    httpx.AsyncHTTPTransport,
                    "handle_async_request",
                    side_effect=fail_if_called,
                ) as mock_send:
                    with self.assertRaises(ValueError):
                        async for _ in client.get_pages(
                            "/repos/o/r/commits", max_pages=bad_cap  # type: ignore[arg-type]
                        ):
                            pass
                self.assertEqual(mock_send.call_count, 0)

    async def test_get_pages_blocks_cross_host_next_without_leaking_token(self) -> None:
        fake_token = "ghp_fake_secret_token_123"
        client = GitHubClient(token=SecretStr(fake_token))
        self.addAsyncCleanup(client.aclose)

        seen_hosts: list[str] = []

        async def handler(request: httpx.Request) -> httpx.Response:
            seen_hosts.append(request.url.host)
            return httpx.Response(
                200,
                json=[{"id": 1}],
                headers={
                    "Link": '<https://user:urlsecret@evil.example/steal?token=qsecret>; rel="next"'
                },
            )

        collected: list[bytes] = []
        with patch.object(
            httpx.AsyncHTTPTransport, "handle_async_request", side_effect=handler
        ) as mock_send:
            with self.assertRaises(httpx.RequestError) as ctx:
                async for page in client.get_pages("/repos/o/r/commits"):
                    collected.append(page)

        error_text = str(ctx.exception)
        self.assertEqual(len(collected), 1)
        self.assertIsNotNone(ctx.exception.request)
        self.assertEqual(mock_send.call_count, 1)
        self.assertEqual(seen_hosts, ["api.github.com"])
        self.assertNotIn(fake_token, error_text)
        self.assertNotIn("urlsecret", error_text)
        self.assertNotIn("qsecret", error_text)

    async def test_get_pages_rejects_empty_and_invalid_next_links(self) -> None:
        client = GitHubClient()
        self.addAsyncCleanup(client.aclose)

        bad_links = [
            '<>; rel="next"',
            '<https://api.github.com:notaport/repos/o/r/commits?page=2>; rel="next"',
        ]
        for link_header in bad_links:
            with self.subTest(link=link_header):
                async def handler(
                    request: httpx.Request, link: str = link_header
                ) -> httpx.Response:
                    return httpx.Response(200, json=[{"id": 1}], headers={"Link": link})

                collected: list[bytes] = []
                with patch.object(
                    httpx.AsyncHTTPTransport, "handle_async_request", side_effect=handler
                ) as mock_send:
                    with self.assertRaises(httpx.RequestError) as ctx:
                        async for page in client.get_pages("/repos/o/r/commits"):
                            collected.append(page)

                self.assertEqual(len(collected), 1)
                self.assertIsNotNone(ctx.exception.request)
                self.assertEqual(mock_send.call_count, 1)

    async def test_get_pages_detects_duplicate_url_cycle(self) -> None:
        client = GitHubClient()
        self.addAsyncCleanup(client.aclose)

        async def handler(request: httpx.Request) -> httpx.Response:
            if request.url.params.get("page") == "2":
                return httpx.Response(
                    200,
                    json=[{"id": 2}],
                    headers={
                        "Link": '<https://api.github.com/repos/o/r/commits?page=1>; rel="next"'
                    },
                )
            return httpx.Response(
                200,
                json=[{"id": 1}],
                headers={
                    "Link": '<https://api.github.com/repos/o/r/commits?page=2>; rel="next"'
                },
            )

        collected: list[bytes] = []
        with patch.object(
            httpx.AsyncHTTPTransport, "handle_async_request", side_effect=handler
        ) as mock_send:
            with self.assertRaises(httpx.RequestError) as ctx:
                async for page in client.get_pages(
                    "/repos/o/r/commits", params={"page": 1}
                ):
                    collected.append(page)

        self.assertEqual(len(collected), 2)
        self.assertIsNotNone(ctx.exception.request)
        self.assertEqual(mock_send.call_count, 2)
