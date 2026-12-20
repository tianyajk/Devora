from typing import Any

from app.services.github.activity_common import (
    PER_PAGE,
    as_dict,
    as_list,
    collect_items,
    optional_str,
    parse_datetime,
    parse_user_login,
    repo_paths,
    require_int,
    require_str,
)
from app.services.github.client import GitHubClient
from app.services.github.repositories import InvalidGitHubData


def _parse_labels(value: Any) -> list[str]:
    if value is None:
        return []
    labels: list[str] = []
    for entry in as_list(value, "labels"):
        if isinstance(entry, str):
            labels.append(entry)
        else:
            labels.append(require_str(as_dict(entry, "label"), "name"))
    return labels


def _parse_assignees(value: Any) -> list[str]:
    if value is None:
        return []
    return [require_str(as_dict(entry, "assignee"), "login") for entry in as_list(value, "assignees")]


def _parse_issue(raw: dict[str, Any], web_base: str) -> dict[str, Any] | None:
    # GitHub issues 接口会混入 PR，必须在计数和解析前跳过
    if "pull_request" in raw:
        return None
    number = require_int(raw, "number", minimum=1)
    state = require_str(raw, "state")
    if state not in ("open", "closed"):
        raise InvalidGitHubData("Issue state 字段异常")
    return {
        "github_id": require_int(raw, "id", minimum=1),
        "number": number,
        "title": require_str(raw, "title"),
        "state": state,
        "author": parse_user_login(raw.get("user")),
        "created_at": parse_datetime(raw, "created_at"),
        "updated_at": parse_datetime(raw, "updated_at"),
        "url": f"{web_base}/issues/{number}",
        "body": optional_str(raw, "body"),
        "meta": {
            "labels": _parse_labels(raw.get("labels")),
            "assignees": _parse_assignees(raw.get("assignees")),
            "comments": require_int(raw, "comments", minimum=0),
        },
    }


async def fetch(
    client: GitHubClient,
    owner: str,
    repo: str,
    limit: int,
) -> list[dict[str, Any]]:
    """拉取仓库最近更新的前 limit 条 Issue。"""
    api_base, web_base = repo_paths(owner, repo)
    params: dict[str, str | int] = {
        "state": "all",
        "sort": "updated",
        "direction": "desc",
        "per_page": PER_PAGE,
    }
    return await collect_items(
        client,
        f"{api_base}/issues",
        params,
        limit,
        as_list,
        lambda raw: _parse_issue(raw, web_base),
    )
