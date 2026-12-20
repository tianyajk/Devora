from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from starlette.concurrency import run_in_threadpool

from app.services.github.client import GitHubClient
from app.db.session import SessionLocal
from app.models.repository import Repository
from app.schemas.github import RepositorySummary
from app.schemas.repos import ConnectResponse, RepositoryRead
from app.services.github.repositories import InvalidGitHubData, fetch_repository, parse_repository


async def connect_repository(client: GitHubClient, url: str) -> ConnectResponse:
    _, owner, repo = url.rsplit("/", 2)
    summary = await fetch_repository(client, owner, repo)
    # 网络请求结束后才打开事务；同步数据库操作在同一个工作线程内完成。
    return await run_in_threadpool(_save_repository, summary)


def _repo_fields(summary: RepositorySummary) -> dict[str, str | None]:
    # 以 GitHub 返回的正式名称为准，兼容大小写差异和仓库改名后的重定向。
    owner, _, name = summary.full_name.partition("/")
    if not owner or not name or "/" in name or name != summary.name:
        raise InvalidGitHubData("仓库全名不一致")

    return {
        "owner": owner,
        "name": name,
        "description": summary.description,
        "language": summary.language,
        "default_branch": summary.default_branch,
    }


def _save_repository(summary: RepositorySummary) -> ConnectResponse:
    statement = (
        insert(Repository)
        .values(github_id=summary.id, **_repo_fields(summary))
        .on_conflict_do_nothing(index_elements=[Repository.github_id])
        .returning(Repository)
    )
    with SessionLocal.begin() as db:
        row = db.scalar(statement)
        created = row is not None
        if row is None:
            # 并发请求可能刚刚写入同一仓库，冲突后另起一条查询读取已提交的记录。
            query = select(Repository).where(Repository.github_id == summary.id)
            row = db.scalars(query).one()
        return ConnectResponse(
            id=row.id,
            github_id=row.github_id,
            owner=row.owner,
            name=row.name,
            language=row.language,
            default_branch=row.default_branch,
            created=created,
        )


def list_repositories() -> list[RepositoryRead]:
    query = select(Repository).order_by(Repository.id.desc())
    with SessionLocal() as db:
        rows = db.scalars(query).all()
        return [RepositoryRead.model_validate(row) for row in rows]


def get_repository(repo_id: int) -> RepositoryRead | None:
    with SessionLocal() as db:
        repo = db.get(Repository, repo_id)
        if repo is None:
            return None
        return RepositoryRead.model_validate(repo)


async def sync_repository(client: GitHubClient, repo_id: int) -> RepositoryRead | None:
    github_id = await run_in_threadpool(_get_repository_github_id, repo_id)
    if github_id is None:
        return None
    payload = await client.get_repo_by_id(github_id)
    summary = parse_repository(payload)
    if summary.id != github_id:
        raise InvalidGitHubData("GitHub 仓库 ID 不一致")
    return await run_in_threadpool(_update_repository, repo_id, summary)


def _get_repository_github_id(repo_id: int) -> int | None:
    query = select(Repository.github_id).where(Repository.id == repo_id)
    with SessionLocal() as db:
        return db.scalar(query)


def _update_repository(repo_id: int, summary: RepositorySummary) -> RepositoryRead | None:
    statement = (
        update(Repository)
        .where(Repository.id == repo_id, Repository.github_id == summary.id)
        .values(updated_at=func.statement_timestamp(), **_repo_fields(summary))
        .returning(Repository)
    )
    with SessionLocal.begin() as db:
        row = db.scalar(statement)
        return None if row is None else RepositoryRead.model_validate(row)
