from typing import Any

from app.services.github.activity_common import (
    MAX_PATCH_CHARS,
    PER_PAGE,
    as_dict,
    as_list,
    collect_extra,
    collect_items,
    optional_str,
    parse_datetime,
    parse_user_login,
    repo_paths,
    require_bool,
    require_int,
    require_str,
    validate_positive_int,
)
from app.services.github.client import GitHubClient
from app.services.github.repositories import InvalidGitHubData


def _parse_pr(raw: dict[str, Any], web_base: str) -> dict[str, Any]:
    number = require_int(raw, "number", minimum=1)
    raw_state = require_str(raw, "state")
    if raw_state not in ("open", "closed"):
        raise InvalidGitHubData("PR state 字段异常")
    merged_at = (
        parse_datetime(raw, "merged_at").isoformat() if raw.get("merged_at") is not None else None
    )
    head = as_dict(raw.get("head"), "head")
    base = as_dict(raw.get("base"), "base")
    return {
        "github_id": require_int(raw, "id", minimum=1),
        "number": number,
        "title": require_str(raw, "title"),
        "state": "merged" if merged_at is not None else raw_state,
        "author": parse_user_login(raw.get("user")),
        "created_at": parse_datetime(raw, "created_at"),
        "updated_at": parse_datetime(raw, "updated_at"),
        "url": f"{web_base}/pull/{number}",
        "body": optional_str(raw, "body"),
        "meta": {
            "head": require_str(head, "ref"),
            "base": require_str(base, "ref"),
            "sha": require_str(head, "sha"),
            "draft": require_bool(raw, "draft", default=False),
            "merged_at": merged_at,
        },
    }


def _parse_file(raw: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    patch = optional_str(raw, "patch")
    truncated = False
    if patch is not None and len(patch) > MAX_PATCH_CHARS:
        patch = patch[:MAX_PATCH_CHARS]
        truncated = True
    return {
        "filename": require_str(raw, "filename"),
        "status": require_str(raw, "status"),
        "additions": require_int(raw, "additions", minimum=0),
        "deletions": require_int(raw, "deletions", minimum=0),
        "patch": patch,
    }, truncated


def _parse_comment(raw: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    return {
        "author": parse_user_login(raw.get("user")),
        "path": require_str(raw, "path"),
        "body": require_str(raw, "body"),
    }, False


async def fetch(
    client: GitHubClient,
    owner: str,
    repo: str,
    limit: int,
) -> list[dict[str, Any]]:
    """拉取仓库最近更新的前 limit 条 Pull Request。"""
    api_base, web_base = repo_paths(owner, repo)
    params: dict[str, str | int] = {
        "state": "all",
        "sort": "updated",
        "direction": "desc",
        "per_page": PER_PAGE,
    }
    return await collect_items(
        client,
        f"{api_base}/pulls",
        params,
        limit,
        as_list,
        lambda raw: _parse_pr(raw, web_base),
    )


async def fetch_extra(
    client: GitHubClient,
    owner: str,
    repo: str,
    number: int,
) -> dict[str, Any]:
    """拉取 PR 变更文件与评审评论，各自最多保留 100 条。"""
    api_base, _ = repo_paths(owner, repo)
    validate_positive_int(number, "number")
    files, files_truncated = await collect_extra(
        client,
        f"{api_base}/pulls/{number}/files",
        as_list,
        _parse_file,
    )
    comments, comments_truncated = await collect_extra(
        client,
        f"{api_base}/pulls/{number}/comments",
        as_list,
        _parse_comment,
    )
    return {
        "files": files,
        "comments": comments,
        "truncated": files_truncated or comments_truncated,
    }
