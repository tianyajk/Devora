from pydantic import ValidationError

from app.services.github.client import GitHubClient
from app.schemas.github import RepositorySummary


class InvalidGitHubData(ValueError):
    """上游返回的数据不符合仓库信息格式。"""


async def fetch_repository(client: GitHubClient, owner: str, repo: str) -> RepositorySummary:
    content = await client.get_repo(owner, repo)
    return parse_repository(content)


def parse_repository(content: bytes) -> RepositorySummary:
    try:
        return RepositorySummary.model_validate_json(content)
    except ValidationError as exc:
        raise InvalidGitHubData("仓库数据格式异常") from exc
