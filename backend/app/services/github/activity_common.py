import json
from collections.abc import Callable
from datetime import datetime, timezone
from typing import Any
from urllib.parse import quote

from app.services.github.client import GitHubClient
from app.services.github.repositories import InvalidGitHubData

PER_PAGE = 100
MAX_PAGES = 10
MAX_EXTRA_ITEMS = 100
MAX_PATCH_CHARS = 4000


def validate_positive_int(value: int, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError(f"{label} 必须为正整数")
    return value


def _repo_segment(value: str, label: str) -> str:
    cleaned = value.strip()
    if (
        not cleaned
        or cleaned in (".", "..")
        or "/" in cleaned
        or "\\" in cleaned
        or any(ch.isspace() for ch in cleaned)
    ):
        raise ValueError(f"{label} 参数非法")
    return quote(cleaned, safe="")


def repo_paths(owner: str, repo: str) -> tuple[str, str]:
    """返回安全的 (GitHub API 路径前缀, 可信 GitHub 网页地址前缀)。"""
    q_owner = _repo_segment(owner, "owner")
    q_repo = _repo_segment(repo, "repo")
    return f"/repos/{q_owner}/{q_repo}", f"https://github.com/{q_owner}/{q_repo}"


def decode_json(content: bytes) -> Any:
    try:
        return json.loads(content)
    except (UnicodeDecodeError, ValueError) as exc:
        raise InvalidGitHubData("GitHub 响应 JSON 格式异常") from exc


def as_dict(value: Any, label: str = "条目") -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InvalidGitHubData(f"GitHub {label}格式异常")
    return value


def as_list(value: Any, label: str = "列表") -> list[Any]:
    if not isinstance(value, list):
        raise InvalidGitHubData(f"GitHub {label}格式异常")
    return value


def as_object_list(data: Any, key: str) -> list[Any]:
    return as_list(as_dict(data, "响应对象").get(key), key)


def require_str(data: dict[str, Any], key: str) -> str:
    value = data.get(key)
    if not isinstance(value, str):
        raise InvalidGitHubData(f"GitHub 字段 {key} 格式异常")
    return value


def optional_str(data: dict[str, Any], key: str) -> str | None:
    value = data.get(key)
    if value is None:
        return None
    if not isinstance(value, str):
        raise InvalidGitHubData(f"GitHub 字段 {key} 格式异常")
    return value


def require_int(data: dict[str, Any], key: str, *, minimum: int = 0) -> int:
    value = data.get(key)
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise InvalidGitHubData(f"GitHub 字段 {key} 格式异常")
    return value


def require_bool(
    data: dict[str, Any],
    key: str,
    *,
    default: bool | None = None,
) -> bool:
    if key not in data or data[key] is None:
        if default is not None:
            return default
        raise InvalidGitHubData(f"GitHub 字段 {key} 缺失")
    value = data[key]
    if not isinstance(value, bool):
        raise InvalidGitHubData(f"GitHub 字段 {key} 格式异常")
    return value


def parse_datetime(data: dict[str, Any], key: str) -> datetime:
    raw = require_str(data, key)
    try:
        parsed = datetime.fromisoformat(raw)
    except ValueError as exc:
        raise InvalidGitHubData(f"GitHub 时间字段 {key} 格式异常") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise InvalidGitHubData(f"GitHub 时间字段 {key} 缺少时区信息")
    return parsed.astimezone(timezone.utc)


def parse_user_login(value: Any) -> str | None:
    if value is None:
        return None
    return optional_str(as_dict(value, "用户"), "login")


async def collect_items(
    client: GitHubClient,
    path: str,
    params: dict[str, str | int],
    limit: int,
    extract_list: Callable[[Any], list[Any]],
    parse_item: Callable[[dict[str, Any]], dict[str, Any] | None],
) -> list[dict[str, Any]]:
    """惰性分页收集前 limit 条唯一且有效的条目，凑满即停。"""
    validate_positive_int(limit, "limit")
    items: list[dict[str, Any]] = []
    seen_numbers: set[int] = set()
    seen_ids: set[int] = set()

    async for content in client.get_pages(path, params, max_pages=MAX_PAGES):
        for raw in extract_list(decode_json(content)):
            item = parse_item(as_dict(raw))
            if item is None:
                continue
            number = item["number"]
            github_id = item["github_id"]
            if number in seen_numbers or github_id in seen_ids:
                continue
            seen_numbers.add(number)
            seen_ids.add(github_id)
            items.append(item)
            if len(items) >= limit:
                return items
    return items


async def collect_extra(
    client: GitHubClient,
    path: str,
    extract_list: Callable[[Any], list[Any]],
    parse_item: Callable[[dict[str, Any]], tuple[dict[str, Any], bool]],
    *,
    limit: int = MAX_EXTRA_ITEMS,
) -> tuple[list[dict[str, Any]], bool]:
    """惰性分页拉取扩展明细，最多保留 limit 条并标记是否发生截断。"""
    items: list[dict[str, Any]] = []
    truncated = False

    async for content in client.get_pages(path, {"per_page": PER_PAGE}, max_pages=MAX_PAGES):
        for raw in extract_list(decode_json(content)):
            if len(items) >= limit:
                return items, True
            parsed, item_truncated = parse_item(as_dict(raw))
            items.append(parsed)
            if item_truncated:
                truncated = True
        if truncated and len(items) >= limit:
            return items, True
    return items, truncated
