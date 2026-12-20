"""读取快照 → 释放会话 → 分析 → 验证快照并写入。查看历史绝不调用远程服务。"""

import hashlib
import json

from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.db.session import SessionLocal
from app.models import Analysis, Issue, PullRequest, Repository, WorkflowRun
from app.schemas.activity import Detail
from app.schemas.analysis import AnalysisRecord, History
from app.services.agents.ci_debug_agent import CIDebugAgent
from app.services.agents.issue_agent import IssueAgent
from app.services.agents.pr_review_agent import PRReviewAgent
from app.services.github.client import GitHubClient
from app.services.llm.client import Completion, LLMClient
from app.services.llm.structured_outputs import AnalysisError

_TARGETS = {
    "issues": (Issue, IssueAgent),
    "pull-requests": (PullRequest, PRReviewAgent),
    "ci": (WorkflowRun, CIDebugAgent),
}
PAGE_SIZE = 10


def _snapshot(
    db: Session,
    kind: str,
    repo_id: int,
    number: int,
    *,
    lock: bool = False,
) -> tuple[Detail, str, str, str]:
    model, _ = _TARGETS[kind]
    stmt = (
        select(model, Repository.owner, Repository.name)
        .join(Repository, model.repo_id == Repository.id)
        .where(model.repo_id == repo_id, model.number == number)
    )
    if lock:
        stmt = stmt.with_for_update(of=model)
    row = db.execute(stmt).first()
    if not row:
        raise LookupError("仓库或记录不存在")
    item = Detail.model_validate(row[0])
    raw = json.dumps(item.model_dump(mode="json"), sort_keys=True, ensure_ascii=False)
    return item, row.owner, row.name, hashlib.sha256(raw.encode()).hexdigest()


def _load(kind: str, repo_id: int, number: int) -> tuple[Detail, str, str, str]:
    with SessionLocal() as db:
        return _snapshot(db, kind, repo_id, number)


def _record(row: Analysis, current: str) -> AnalysisRecord:
    return AnalysisRecord(
        id=row.id,
        result=row.result,
        model=row.model,
        total_tokens=row.total_tokens,
        elapsed_ms=row.elapsed_ms,
        created_at=row.created_at,
        warnings=row.warnings,
        stale=row.source_hash != current,
    )


def _save(
    kind: str, item: Detail, fingerprint: str, output: Completion, warnings: list[str]
) -> AnalysisRecord:
    with SessionLocal.begin() as db:
        *_, current = _snapshot(db, kind, item.repo_id, item.number, lock=True)
        if current != fingerprint:
            raise AnalysisError(409, "分析期间原始数据发生变化，请刷新后重新分析")
        row = Analysis(
            repo_id=item.repo_id,
            kind=kind,
            number=item.number,
            source_hash=current,
            result=output.result.model_dump(),
            warnings=warnings,
            model=output.model,
            elapsed_ms=output.elapsed_ms,
            total_tokens=output.total_tokens,
        )
        db.add(row)
        db.flush()
        return _record(row, current)


async def analyze(
    kind: str, repo_id: int, number: int, llm: LLMClient, github: GitHubClient
) -> AnalysisRecord:
    item, owner, repo, fingerprint = await run_in_threadpool(_load, kind, repo_id, number)
    _, agent_type = _TARGETS[kind]
    agent = agent_type(llm, github)
    output = await agent.run(item, owner, repo)
    return await run_in_threadpool(_save, kind, item, fingerprint, output, agent.warnings)


def history(kind: str, repo_id: int, number: int, before: int | None) -> History:
    with SessionLocal() as db:
        *_, current = _snapshot(db, kind, repo_id, number)
        query = select(Analysis).where(
            Analysis.repo_id == repo_id,
            Analysis.kind == kind,
            Analysis.number == number,
        )
        if before is not None:
            query = query.where(Analysis.id < before)
        rows = db.scalars(query.order_by(Analysis.id.desc()).limit(PAGE_SIZE + 1)).all()
        return History(
            items=[_record(r, current) for r in rows[:PAGE_SIZE]], has_more=len(rows) > PAGE_SIZE
        )
