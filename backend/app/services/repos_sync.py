import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from pydantic import ValidationError
from sqlalchemy import and_, case, func, null, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, load_only
from starlette.concurrency import run_in_threadpool

from app.db.session import SessionLocal
from app.models.activity import Issue, PullRequest, WorkflowRun
from app.models.repository import Repository
from app.schemas.activity import Detail, Item, Page, SyncResult
from app.services.github import actions as github_actions
from app.services.github import issues as github_issues
from app.services.github import pull_requests as github_pull_requests
from app.services.github.client import GitHubClient
from app.services.github.repositories import InvalidGitHubData, parse_repository
from app.services.repos import get_repository

ActivityModel = Issue | PullRequest | WorkflowRun
_ExtraTarget = tuple[int, int, datetime, str | None]
_MAX_INT64 = (1 << 63) - 1
_OWNER_RE = re.compile(r"[a-z0-9-]{1,39}", re.ASCII | re.IGNORECASE)
_REPO_RE = re.compile(r"[a-z0-9_.-]{1,100}", re.ASCII | re.IGNORECASE)


@dataclass(frozen=True)
class _KindSpec:
    kind: str
    model: type[ActivityModel]
    fetch_list: Callable[[GitHubClient, str, str, int], Awaitable[list[dict[str, Any]]]]
    fetch_extra: Callable[[GitHubClient, str, str, int], Awaitable[dict[str, Any]]] | None = None


_SPECS = {
    "issues": _KindSpec("issues", Issue, github_issues.fetch),
    "pull-requests": _KindSpec(
        "pull-requests", PullRequest, github_pull_requests.fetch, github_pull_requests.fetch_extra
    ),
    "ci": _KindSpec("ci", WorkflowRun, github_actions.fetch, github_actions.fetch_extra),
}


def _get_spec(kind: str) -> _KindSpec:
    if (spec := _SPECS.get(kind)) is None:
        raise ValueError("不支持的模块类型")
    return spec


def _check_pos_int64(value: int, label: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or not 0 < value <= _MAX_INT64:
        raise ValueError(f"{label}必须为正整数")


def _require_repo_github_id(repo_id: int) -> int:
    if (repo := get_repository(repo_id)) is None:
        raise LookupError("仓库不存在")
    return repo.github_id


def _ensure_repo_identity(db: Session, repo_id: int, expected_github_id: int) -> None:
    stmt = select(Repository.id).where(
        Repository.id == repo_id, Repository.github_id == expected_github_id
    )
    if db.scalar(stmt) is None:
        raise LookupError("仓库不存在或标识已变更")


def list_items(kind: str, repo_id: int, q: str, state: str, page: int, page_size: int) -> Page:
    spec = _get_spec(kind)
    _check_pos_int64(repo_id, "仓库 ID")
    if len(q) > 100 or page < 1 or not 1 <= page_size <= 100:
        raise ValueError("分页或搜索参数非法")
    _require_repo_github_id(repo_id)
    model = spec.model
    filters = [model.repo_id == repo_id]
    if state_text := state.strip():
        filters.append(model.state == state_text)
    if query_text := q.strip():
        escaped = query_text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        pattern = f"%{escaped}%"
        clauses = [model.title.ilike(pattern, escape="\\"), model.author.ilike(pattern, escape="\\")]
        num_text = query_text.removeprefix("#")
        if num_text.isascii() and num_text.isdigit() and 0 < int(num_text) <= _MAX_INT64:
            clauses.append(model.number == int(num_text))
        filters.append(or_(*clauses))
    item_cols = (
        model.repo_id,
        model.github_id,
        model.number,
        model.title,
        model.state,
        model.author,
        model.created_at,
        model.updated_at,
        model.url,
    )
    with SessionLocal() as db:
        total = db.scalar(select(func.count()).select_from(model).where(*filters)) or 0
        rows = db.scalars(
            select(model)
            .options(load_only(*item_cols))
            .where(*filters)
            .order_by(model.updated_at.desc(), model.number.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
        items = [Item.model_validate(row) for row in rows]
    return Page(items=items, total=total, page=page, page_size=page_size)


def get_item(kind: str, repo_id: int, number: int) -> Detail:
    spec = _get_spec(kind)
    _check_pos_int64(repo_id, "仓库 ID")
    _check_pos_int64(number, "条目编号")
    _require_repo_github_id(repo_id)
    model = spec.model
    with SessionLocal() as db:
        row = db.scalar(select(model).where(model.repo_id == repo_id, model.number == number))
        if row is None:
            raise LookupError("记录不存在")
        return Detail.model_validate(row)


async def sync_items(client: GitHubClient, kind: str, repo_id: int, limit: int) -> SyncResult:
    spec = _get_spec(kind)
    _check_pos_int64(repo_id, "仓库 ID")
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
        raise ValueError("limit 必须在 1 到 100 之间")
    repo_github_id = await run_in_threadpool(_require_repo_github_id, repo_id)
    # 远程请求期间不持有数据库会话，先通过仓库 ID 确认最新 owner/repo。
    owner, repo_name = await _resolve_canonical_repo(client, repo_github_id)
    rows = _prepare_items(repo_id, await spec.fetch_list(client, owner, repo_name, limit))
    return SyncResult(synced=await run_in_threadpool(_upsert_items, spec, repo_id, repo_github_id, rows))


async def sync_extra(client: GitHubClient, kind: str, repo_id: int, number: int) -> Detail:
    spec = _get_spec(kind)
    if spec.fetch_extra is None:
        raise ValueError("该模块不支持同步详情")
    _check_pos_int64(repo_id, "仓库 ID")
    _check_pos_int64(number, "条目编号")
    target = await run_in_threadpool(_load_extra_target, spec, repo_id, number)
    owner, repo_name = await _resolve_canonical_repo(client, target[0])
    extra = await spec.fetch_extra(client, owner, repo_name, number)
    return await run_in_threadpool(_save_extra, spec, repo_id, number, target, extra)


async def _resolve_canonical_repo(client: GitHubClient, expected_github_id: int) -> tuple[str, str]:
    summary = parse_repository(await client.get_repo_by_id(expected_github_id))
    if summary.id != expected_github_id:
        raise InvalidGitHubData("GitHub 仓库 ID 不一致")
    owner, sep, name = summary.full_name.partition("/")
    if (
        not sep
        or "/" in name
        or name != summary.name
        or name in {".", ".."}
        or not _OWNER_RE.fullmatch(owner)
        or not _REPO_RE.fullmatch(name)
    ):
        raise InvalidGitHubData("仓库全名不一致")
    return owner, name


def _prepare_items(repo_id: int, raw_items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for raw in raw_items:
        try:
            detail = Detail.model_validate({**raw, "repo_id": repo_id, "extra": None})
        except (TypeError, ValidationError) as exc:
            raise InvalidGitHubData("上游条目数据校验失败") from exc
        if not (0 < detail.github_id <= _MAX_INT64 and 0 < detail.number <= _MAX_INT64):
            raise InvalidGitHubData("上游条目标识超出 int64 范围")
        rows.append(detail.model_dump())
    # 按编号排序写入，降低并发同步时的死锁概率。
    return sorted(rows, key=lambda item: item["number"])


def _upsert_items(spec: _KindSpec, repo_id: int, repo_github_id: int, rows: list[dict[str, Any]]) -> int:
    model = spec.model
    with SessionLocal.begin() as db:
        _ensure_repo_identity(db, repo_id, repo_github_id)
        if not rows:
            return 0
        stmt = insert(model).values(rows)
        excluded = stmt.excluded
        changed = model.updated_at.is_distinct_from(excluded.updated_at)
        if spec.kind == "pull-requests":
            changed = or_(
                changed, model.meta["sha"].as_string().is_distinct_from(excluded.meta["sha"].as_string())
            )
        extra_expr = model.extra if spec.kind == "issues" else case((changed, null()), else_=model.extra)
        upsert_stmt = stmt.on_conflict_do_update(
            index_elements=[model.repo_id, model.number],
            set_={
                "title": excluded.title,
                "state": excluded.state,
                "author": excluded.author,
                "created_at": excluded.created_at,
                "updated_at": excluded.updated_at,
                "url": excluded.url,
                "body": excluded.body,
                "meta": excluded.meta,
                "extra": extra_expr,
            },
            # 防止旧快照覆盖新数据，并保证同一编号下 github_id 不被替换。
            where=and_(model.github_id == excluded.github_id, excluded.updated_at >= model.updated_at),
        ).returning(model.number)
        return len(db.scalars(upsert_stmt).all())


def _load_extra_target(spec: _KindSpec, repo_id: int, number: int) -> _ExtraTarget:
    repo_github_id = _require_repo_github_id(repo_id)
    model = spec.model
    sha_col = (
        model.meta["sha"].as_string().label("sha")
        if spec.kind == "pull-requests"
        else null().label("sha")
    )
    with SessionLocal() as db:
        row = db.execute(
            select(model.github_id, model.updated_at, sha_col).where(
                model.repo_id == repo_id, model.number == number
            )
        ).first()
        if row is None:
            raise LookupError("记录不存在")
        return repo_github_id, row.github_id, row.updated_at, row.sha


def _save_extra(
    spec: _KindSpec, repo_id: int, number: int, target: _ExtraTarget, extra: dict[str, Any]
) -> Detail:
    repo_github_id, item_github_id, item_updated_at, expected_sha = target
    model = spec.model
    conditions = [
        model.repo_id == repo_id,
        model.number == number,
        model.github_id == item_github_id,
        model.updated_at == item_updated_at,
    ]
    if spec.kind == "pull-requests":
        conditions.append(model.meta["sha"].as_string().is_not_distinct_from(expected_sha))
    with SessionLocal.begin() as db:
        _ensure_repo_identity(db, repo_id, repo_github_id)
        row = db.scalar(update(model).where(*conditions).values(extra=extra).returning(model))
        if row is None:
            if (
                db.scalar(select(model.number).where(model.repo_id == repo_id, model.number == number))
                is None
            ):
                raise LookupError("记录不存在")
            raise InvalidGitHubData("记录在同步期间已更新，请重试")
        return Detail.model_validate(row)
