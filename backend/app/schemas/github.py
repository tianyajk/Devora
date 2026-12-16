from pydantic import BaseModel


class RepositorySummary(BaseModel):
    """只保留本阶段需要的 GitHub 仓库字段。"""

    id: int
    name: str
    full_name: str
    description: str | None
    language: str | None
    stargazers_count: int
    default_branch: str
