from typing import Annotated

import httpx
from fastapi import APIRouter, HTTPException, Path
from pydantic import ValidationError

from app.schemas.github import RepositorySummary
from app.services.github import fetch_repository

router = APIRouter(prefix="/api/github", tags=["GitHub"])


@router.get("/repos/{owner}/{repo}", summary="查询公开仓库基本信息")
async def get_repository(
    owner: Annotated[str, Path(pattern=r"^[a-zA-Z0-9-]+$")],
    repo: Annotated[str, Path(pattern=r"^[a-zA-Z0-9_.-]+$")],
) -> RepositorySummary:
    if repo in {".", ".."}:
        raise HTTPException(422, "仓库名无效")
    try:
        return await fetch_repository(owner, repo)
    except httpx.TimeoutException as exc:
        raise HTTPException(504, "请求 GitHub 超时，请稍后重试") from exc
    except httpx.HTTPStatusError as exc:
        status = exc.response.status_code
        if status == 404:
            raise HTTPException(404, "仓库不存在或未公开") from exc
        remaining = exc.response.headers.get("x-ratelimit-remaining")
        if status == 429 or (status == 403 and remaining == "0"):
            raise HTTPException(429, "GitHub 请求次数已达上限，请稍后重试") from exc
        if status == 403:
            raise HTTPException(403, "GitHub 拒绝访问该仓库") from exc
        raise HTTPException(502, "GitHub 服务返回异常状态") from exc
    except httpx.RequestError as exc:
        raise HTTPException(502, "连接 GitHub 失败") from exc
    except ValidationError as exc:
        raise HTTPException(502, "GitHub 返回的仓库数据格式异常") from exc
