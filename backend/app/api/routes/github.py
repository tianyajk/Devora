from typing import Annotated

from fastapi import APIRouter, HTTPException, Path

from app.api.github_common import GitHubDependency, github_errors
from app.schemas.github import RepositorySummary
from app.services.github.repositories import fetch_repository

router = APIRouter(prefix="/api/github", tags=["GitHub"])


@router.get("/repos/{owner}/{repo}", summary="查询 GitHub 仓库基本信息")
async def get_repository(
    owner: Annotated[str, Path(pattern=r"^[a-zA-Z0-9-]+$")],
    repo: Annotated[str, Path(pattern=r"^[a-zA-Z0-9_.-]+$")],
    client: GitHubDependency,
) -> RepositorySummary:
    if repo in {".", ".."}:
        raise HTTPException(422, "仓库名无效")
    with github_errors():
        return await fetch_repository(client, owner, repo)
