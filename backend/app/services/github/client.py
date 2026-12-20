import asyncio
from collections.abc import AsyncIterator

import httpx
from pydantic import SecretStr

_GITHUB_API_HOST = "api.github.com"
_GITHUB_API_BASE_URL = f"https://{_GITHUB_API_HOST}"
_MAX_RETRIES = 2
_BACKOFF_BASE_SECONDS = 0.25
_BACKOFF_MAX_SECONDS = 2.0
_RETRYABLE_NETWORK_ERRORS = (
    httpx.TimeoutException,
    httpx.NetworkError,
    httpx.RemoteProtocolError,
)


class GitHubClient:
    """一个应用实例共用一个 HTTP 客户端和连接池。"""

    def __init__(self, token: SecretStr | None = None) -> None:
        raw_token = token.get_secret_value().strip() if token is not None else ""
        self._token: SecretStr | None = SecretStr(raw_token) if raw_token else None
        self._http = httpx.AsyncClient(
            base_url=_GITHUB_API_BASE_URL,
            timeout=10.0,
            follow_redirects=True,
            event_hooks={"request": [self._prepare_request]},
        )

    @staticmethod
    def _is_allowed_url(url: httpx.URL) -> bool:
        return (
            url.scheme.lower() == "https"
            and url.host.lower() == _GITHUB_API_HOST
            and url.port in (None, 443)
            and not url.userinfo
        )

    async def _prepare_request(self, request: httpx.Request) -> None:
        if not self._is_allowed_url(request.url):
            request.headers.pop("Authorization", None)
            raise httpx.RequestError(
                f"Blocked request to disallowed target: {request.url.scheme}://{request.url.host}",
                request=request,
            )
        if self._token is not None:
            request.headers["Authorization"] = f"Bearer {self._token.get_secret_value()}"
        else:
            request.headers.pop("Authorization", None)

    @staticmethod
    def _should_retry_response(response: httpx.Response) -> bool:
        return (
            500 <= response.status_code < 600
            and "retry-after" not in response.headers
        )

    @staticmethod
    def _backoff_delay(attempt: int) -> float:
        return min(_BACKOFF_BASE_SECONDS * (2**attempt), _BACKOFF_MAX_SECONDS)

    async def _get_response(
        self,
        path: str | httpx.URL,
        params: dict[str, str | int] | None = None,
    ) -> httpx.Response:
        for attempt in range(_MAX_RETRIES + 1):
            try:
                response = await self._http.get(path, params=params)
            except _RETRYABLE_NETWORK_ERRORS:
                if attempt >= _MAX_RETRIES:
                    raise
                await asyncio.sleep(self._backoff_delay(attempt))
                continue

            if self._should_retry_response(response) and attempt < _MAX_RETRIES:
                await asyncio.sleep(self._backoff_delay(attempt))
                continue

            response.raise_for_status()
            return response

        raise AssertionError("unreachable")

    async def _get_bytes(self, path: str) -> bytes:
        response = await self._get_response(path)
        return response.content

    async def get_pages(
        self,
        path: str,
        params: dict[str, str | int] | None = None,
        *,
        max_pages: int = 10,
    ) -> AsyncIterator[bytes]:
        """按 Link 头惰性分页拉取原始响应体，最多返回 max_pages 页。"""
        if isinstance(max_pages, bool) or not isinstance(max_pages, int) or max_pages <= 0:
            raise ValueError("max_pages must be a positive integer")

        next_target: str | httpx.URL = path
        next_params = params
        seen_urls: set[str] = set()
        page_count = 0

        while True:
            response = await self._get_response(next_target, params=next_params)
            page_count += 1
            seen_urls.add(str(response.url.copy_with(fragment=None)))
            for prior in response.history:
                seen_urls.add(str(prior.url.copy_with(fragment=None)))

            yield response.content

            next_link = response.links.get("next")
            if next_link is None:
                return

            raw_next = next_link.get("url")
            if not isinstance(raw_next, str) or not raw_next.strip():
                raise httpx.RequestError(
                    "Invalid pagination next link",
                    request=response.request,
                )

            try:
                next_url = response.url.join(raw_next.strip())
            except httpx.InvalidURL as exc:
                raise httpx.RequestError(
                    "Invalid pagination next URL",
                    request=response.request,
                ) from exc

            if not self._is_allowed_url(next_url):
                raise httpx.RequestError(
                    f"Blocked pagination request to disallowed target: {next_url.scheme}://{next_url.host}",
                    request=response.request,
                )

            canonical_next = str(next_url.copy_with(fragment=None))
            if canonical_next in seen_urls:
                raise httpx.RequestError(
                    "Pagination loop detected: duplicate next URL",
                    request=response.request,
                )

            if page_count >= max_pages:
                raise httpx.RequestError(
                    f"Pagination exceeded max_pages limit ({max_pages})",
                    request=response.request,
                )

            next_target = next_url
            next_params = None

    async def get_repo(self, owner: str, repo: str) -> bytes:
        return await self._get_bytes(f"/repos/{owner}/{repo}")

    async def get_repo_by_id(self, github_id: int) -> bytes:
        return await self._get_bytes(f"/repositories/{github_id}")

    async def aclose(self) -> None:
        await self._http.aclose()

    async def get_log_excerpt(self, path: str) -> str:
        """签名下载地址只跟随一次，不转发 GitHub 认证，不保存原始日志。"""
        async with self._http.stream("GET", path, follow_redirects=False) as response:
            if response.status_code == 200:
                return await _read_log(response)
            if response.status_code != 302 or not response.headers.get("location"):
                raise ValueError("缺少日志下载地址")
            target = httpx.URL(response.headers["location"])
        if (target.scheme != "https" or target.port not in (None, 443)
                or target.userinfo or not target.host.endswith((
                    ".blob.core.windows.net",
                    ".actions.githubusercontent.com",
                ))):
            raise ValueError("日志地址不受信任")
        async with (
            httpx.AsyncClient(timeout=8, follow_redirects=False) as download,
            download.stream("GET", target) as response,
        ):
            response.raise_for_status()
            return await _read_log(response)


async def _read_log(response: httpx.Response) -> str:
    data = bytearray()
    async for chunk in response.aiter_bytes(16384):
        data.extend(chunk)
        if len(data) > 4 * 1024 * 1024:
            raise ValueError("日志超出读取上限")
    return data.decode(errors="replace")
