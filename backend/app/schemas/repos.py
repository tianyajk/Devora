import re
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ConnectRequest(BaseModel):
    url: str = Field(max_length=512, examples=["https://github.com/spring-projects/spring-boot"])

    @field_validator("url")
    @classmethod
    def validate_url(cls, url: str) -> str:
        url = url.strip().removesuffix("/").removesuffix(".git")
        pattern = r"https://github\.com/([a-z0-9-]{1,39})/([a-z0-9_.-]{1,100})"
        match = re.fullmatch(pattern, url, re.ASCII | re.IGNORECASE)
        if not match or match[2] in {".", ".."}:
            raise ValueError("请输入 https://github.com/owner/repo 格式的仓库地址")
        return url


class ConnectResponse(BaseModel):
    id: int
    github_id: int
    owner: str
    name: str
    language: str | None
    default_branch: str
    created: bool


class RepositoryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    github_id: int
    owner: str
    name: str
    description: str | None
    language: str | None
    default_branch: str
    created_at: datetime
    updated_at: datetime
