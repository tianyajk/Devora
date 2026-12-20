from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Response, status
from sqlalchemy.exc import SQLAlchemyError

from app.api.github_common import GitHubDependency, github_errors
from app.schemas.repos import ConnectRequest, ConnectResponse, RepositoryRead
from app.services.repos import (
    connect_repository,
    get_repository,
    list_repositories,
    sync_repository,
)

router = APIRouter(prefix="/api/repos", tags=["仓库"])


@router.post(
    "/connect",
    summary="接入 GitHub 仓库",
    status_code=status.HTTP_201_CREATED,
    responses={200: {"model": ConnectResponse, "description": "仓库已接入"}},
)
async def connect(
    payload: ConnectRequest, response: Response, client: GitHubDependency
) -> ConnectResponse:
    try:
        with github_errors():
            result = await connect_repository(client, payload.url)
    except SQLAlchemyError as exc:
        raise HTTPException(503, "保存仓库失败，请稍后重试") from exc

    if not result.created:
        response.status_code = status.HTTP_200_OK
    return result


@router.get("", summary="列出本地已接入的仓库")
def list_repos() -> list[RepositoryRead]:
    try:
        return list_repositories()
    except SQLAlchemyError as exc:
        raise HTTPException(503, "读取仓库列表失败，请稍后重试") from exc


@router.get("/{repo_id}", summary="获取本地已接入仓库详情")
def get_repo(
    repo_id: Annotated[int, Path(gt=0, le=2**63 - 1)],
) -> RepositoryRead:
    try:
        repo = get_repository(repo_id)
    except SQLAlchemyError as exc:
        raise HTTPException(503, "读取仓库详情失败，请稍后重试") from exc
    if repo is None:
        raise HTTPException(404, "仓库不存在或已移除")
    return repo


@router.post("/{repo_id}/sync", summary="从 GitHub 同步仓库信息")
async def sync(
    repo_id: Annotated[int, Path(gt=0, le=2**63 - 1)], client: GitHubDependency
) -> RepositoryRead:
    try:
        with github_errors():
            repo = await sync_repository(client, repo_id)
    except SQLAlchemyError as exc:
        raise HTTPException(503, "更新仓库失败，请稍后重试") from exc
    if repo is None:
        raise HTTPException(404, "本地仓库不存在，请刷新列表")
    return repo
