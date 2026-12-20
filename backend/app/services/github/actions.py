from typing import Any

from app.services.github.activity_common import (
    PER_PAGE,
    as_dict,
    as_list,
    as_object_list,
    collect_extra,
    collect_items,
    optional_str,
    parse_datetime,
    parse_user_login,
    repo_paths,
    require_int,
    require_str,
    validate_positive_int,
)
from app.services.github.client import GitHubClient


def _parse_run(raw: dict[str, Any], web_base: str) -> dict[str, Any]:
    # CI 使用稳定的 GitHub run id 作为本地 number，而非 run_number
    run_id = require_int(raw, "id", minimum=1)
    raw_name = optional_str(raw, "name")
    name = raw_name if raw_name and raw_name.strip() else "Workflow"
    display_title = optional_str(raw, "display_title")
    status = require_str(raw, "status")
    conclusion = optional_str(raw, "conclusion")
    title = display_title if display_title and display_title.strip() else name
    return {
        "github_id": run_id,
        "number": run_id,
        "title": title,
        "state": conclusion if conclusion else status,
        "author": parse_user_login(raw.get("actor")),
        "created_at": parse_datetime(raw, "created_at"),
        "updated_at": parse_datetime(raw, "updated_at"),
        "url": f"{web_base}/actions/runs/{run_id}",
        "body": None,
        "meta": {
            "name": name,
            "branch": optional_str(raw, "head_branch"),
            "sha": require_str(raw, "head_sha"),
            "event": require_str(raw, "event"),
            "status": status,
            "conclusion": conclusion,
            "run_number": require_int(raw, "run_number", minimum=0),
        },
    }


def _parse_step(raw: Any) -> dict[str, Any]:
    data = as_dict(raw, "step")
    return {
        "name": require_str(data, "name"),
        "status": require_str(data, "status"),
        "conclusion": optional_str(data, "conclusion"),
    }


def _parse_job(raw: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    raw_steps = raw.get("steps")
    steps = [] if raw_steps is None else [_parse_step(step) for step in as_list(raw_steps, "steps")]
    return {
        "name": require_str(raw, "name"),
        "status": require_str(raw, "status"),
        "conclusion": optional_str(raw, "conclusion"),
        "id": require_int(raw, "id", minimum=1) if "id" in raw else None,
        "steps": steps,
    }, False


async def fetch(
    client: GitHubClient,
    owner: str,
    repo: str,
    limit: int,
) -> list[dict[str, Any]]:
    """拉取仓库最新的前 limit 条 GitHub Actions 运行记录。"""
    api_base, web_base = repo_paths(owner, repo)
    return await collect_items(
        client,
        f"{api_base}/actions/runs",
        {"per_page": PER_PAGE},
        limit,
        lambda data: as_object_list(data, "workflow_runs"),
        lambda raw: _parse_run(raw, web_base),
    )


async def fetch_extra(
    client: GitHubClient,
    owner: str,
    repo: str,
    number: int,
) -> dict[str, Any]:
    """拉取指定运行记录的 job 及步骤，最多保留 100 个 job。"""
    api_base, _ = repo_paths(owner, repo)
    validate_positive_int(number, "number")
    jobs, truncated = await collect_extra(
        client,
        f"{api_base}/actions/runs/{number}/jobs",
        lambda data: as_object_list(data, "jobs"),
        _parse_job,
    )
    return {"jobs": jobs, "truncated": truncated}


async def fetch_job_log(client: GitHubClient, owner: str, repo: str, job_id: int) -> str:
    api_base, _ = repo_paths(owner, repo)
    validate_positive_int(job_id, "job_id")
    return await client.get_log_excerpt(f"{api_base}/actions/jobs/{job_id}/logs")
