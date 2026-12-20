from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Path, Query, Request
from sqlalchemy.exc import SQLAlchemyError

from app.api.github_common import GitHubDependency, github_errors
from app.schemas.activity import Detail, Page, SyncResult
from app.schemas.analysis import AnalysisRecord, History
from app.services import analysis, repos_sync
from app.services.llm.structured_outputs import AnalysisError

MAX_ID = 2**63 - 1
MAX_PAGE = 1_000_000

ActivityKind = Literal["issues", "pull-requests", "ci"]
RepoIdPath = Annotated[int, Path(gt=0, le=MAX_ID)]
ItemNumberPath = Annotated[int, Path(gt=0, le=MAX_ID)]


@contextmanager
def activity_errors(not_found: str, db_error: str) -> Iterator[None]:
    """统一映射活动模块的业务、数据库与 GitHub 异常，避免泄露内部信息。"""
    try:
        with github_errors():
            yield
    except AnalysisError as exc:
        raise HTTPException(exc.status, str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(404, not_found) from exc
    except ValueError as exc:
        raise HTTPException(502, "GitHub 返回的数据格式异常") from exc
    except SQLAlchemyError as exc:
        raise HTTPException(503, db_error) from exc


def create_activity_router(
    slug: ActivityKind,
    *,
    tag: str,
    label: str,
    has_extra: bool = False,
) -> APIRouter:
    """为 issues、pull-requests、ci 创建结构一致的独立路由。"""
    router = APIRouter(prefix=f"/api/repos/{{repo_id}}/{slug}", tags=[tag])
    op = slug.replace("-", "_")

    @router.get("", summary=f"列出仓库 {label}", operation_id=f"list_{op}")
    def list_items(
        repo_id: RepoIdPath,
        q: Annotated[str, Query(max_length=100)] = "",
        state: Annotated[str, Query(max_length=64)] = "",
        page: Annotated[int, Query(ge=1, le=MAX_PAGE)] = 1,
        page_size: Annotated[int, Query(ge=1, le=100)] = 10,
    ) -> Page:
        with activity_errors(
            "本地仓库不存在，请刷新列表",
            f"读取 {label} 列表失败，请稍后重试",
        ):
            return repos_sync.list_items(slug, repo_id, q, state, page, page_size)

    @router.post("/sync", summary=f"同步仓库 {label}", operation_id=f"sync_{op}")
    async def sync_items(
        repo_id: RepoIdPath,
        client: GitHubDependency,
        limit: Annotated[int, Query(ge=1, le=100)] = 30,
    ) -> SyncResult:
        with activity_errors(
            "本地仓库不存在，请刷新列表",
            f"同步 {label} 失败，请稍后重试",
        ):
            return await repos_sync.sync_items(client, slug, repo_id, limit)

    @router.get("/{number}", summary=f"获取 {label} 详情", operation_id=f"get_{op}_detail")
    def get_item(repo_id: RepoIdPath, number: ItemNumberPath) -> Detail:
        with activity_errors(
            f"仓库或 {label} 记录不存在",
            f"读取 {label} 详情失败，请稍后重试",
        ):
            return repos_sync.get_item(slug, repo_id, number)

    if has_extra:

        @router.post(
            "/{number}/sync",
            summary=f"同步 {label} 扩展详情",
            operation_id=f"sync_{op}_detail",
        )
        async def sync_item_extra(
            repo_id: RepoIdPath,
            number: ItemNumberPath,
            client: GitHubDependency,
        ) -> Detail:
            with activity_errors(
                f"仓库或 {label} 记录不存在",
                f"保存 {label} 扩展详情失败，请稍后重试",
            ):
                return await repos_sync.sync_extra(client, slug, repo_id, number)

    @router.post("/{number}/analyze", summary=f"分析 {label}", operation_id=f"analyze_{op}")
    async def analyze(
        repo_id: RepoIdPath, number: ItemNumberPath, request: Request, client: GitHubDependency,
    ) -> AnalysisRecord:
        if request.headers.get("sec-fetch-site") == "cross-site":
            raise HTTPException(403, "仅支持本站请求")
        with activity_errors(f"仓库或 {label} 记录不存在", "读写分析记录失败，请检查数据库迁移"):
            return await analysis.analyze(slug, repo_id, number, request.app.state.llm, client)

    @router.get("/{number}/analyses", summary=f"{label} 分析历史", operation_id=f"history_{op}")
    def analysis_history(
        repo_id: RepoIdPath, number: ItemNumberPath,
        before: Annotated[int | None, Query(gt=0, le=MAX_ID)] = None,
    ) -> History:
        with activity_errors(f"仓库或 {label} 记录不存在", "读取分析历史失败，请检查数据库迁移"):
            return analysis.history(slug, repo_id, number, before)

    return router
