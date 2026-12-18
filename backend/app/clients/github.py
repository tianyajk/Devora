import asyncio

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

    async def _get_bytes(self, path: str) -> bytes:
        for attempt in range(_MAX_RETRIES + 1):
            try:
                response = await self._http.get(path)
            except _RETRYABLE_NETWORK_ERRORS:
                if attempt >= _MAX_RETRIES:
                    raise
                await asyncio.sleep(self._backoff_delay(attempt))
                continue

            if self._should_retry_response(response) and attempt < _MAX_RETRIES:
                await asyncio.sleep(self._backoff_delay(attempt))
                continue

            response.raise_for_status()
            return response.content

        raise AssertionError("unreachable")

    async def get_repo(self, owner: str, repo: str) -> bytes:
        return await self._get_bytes(f"/repos/{owner}/{repo}")

    async def get_repo_by_id(self, github_id: int) -> bytes:
        return await self._get_bytes(f"/repositories/{github_id}")

    async def aclose(self) -> None:
        await self._http.aclose()
