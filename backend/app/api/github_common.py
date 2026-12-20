from collections.abc import Iterator
from contextlib import contextmanager
from time import time
from typing import Annotated

import httpx
from fastapi import Depends, HTTPException, Request

from app.services.github.client import GitHubClient
from app.services.github.repositories import InvalidGitHubData


def get_github_client(request: Request) -> GitHubClient:
    return request.app.state.github


GitHubDependency = Annotated[GitHubClient, Depends(get_github_client)]


@contextmanager
def github_errors() -> Iterator[None]:
    """查询和接入仓库使用同一套 GitHub 错误响应。"""
    try:
        yield
    except httpx.TimeoutException as exc:
        raise HTTPException(504, "请求 GitHub 超时，请稍后重试") from exc
    except httpx.HTTPStatusError as exc:
        status = exc.response.status_code
        if status == 401:
            raise HTTPException(401, "GitHub 认证失败，请检查后端 GITHUB_TOKEN") from exc
        if status == 404:
            raise HTTPException(404, "仓库不存在或当前账号无权访问") from exc
        headers = exc.response.headers
        retry = headers.get("retry-after")
        if status == 429 or (status == 403 and (
            headers.get("x-ratelimit-remaining") == "0" or retry is not None
            or "secondary rate limit" in exc.response.text.lower()
        )):
            reset = headers.get("x-ratelimit-reset", "")
            if not retry and reset.isdecimal() and len(reset) <= 12:
                retry = str(max(1, int(reset) - int(time())))
            wait = retry if retry and retry.isdecimal() else "60"
            raise HTTPException(
                429, f"GitHub 请求受限，请在 {wait} 秒后重试", headers={"Retry-After": wait}
            ) from exc
        if status == 403:
            raise HTTPException(403, "GitHub 拒绝访问该仓库") from exc
        raise HTTPException(502, "GitHub 服务返回异常状态") from exc
    except httpx.RequestError as exc:
        raise HTTPException(502, "连接 GitHub 失败") from exc
    except InvalidGitHubData as exc:
        raise HTTPException(502, "GitHub 返回的仓库数据格式异常") from exc
