"""Issue、PR 与 CI 接口响应模型。"""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict


class Item(BaseModel):
    """活动列表项。"""

    model_config = ConfigDict(from_attributes=True)

    repo_id: int
    github_id: int
    number: int
    title: str
    state: str
    author: str | None = None
    created_at: datetime
    updated_at: datetime
    url: str


class Detail(Item):
    """活动详情，包含正文、元数据及按需同步的扩展详情。"""

    body: str | None = None
    meta: dict[str, Any]
    extra: dict[str, Any] | None = None


class Page(BaseModel):
    """分页列表响应。"""

    model_config = ConfigDict(from_attributes=True)

    items: list[Item]
    total: int
    page: int
    page_size: int


class SyncResult(BaseModel):
    """列表同步结果。"""

    model_config = ConfigDict(from_attributes=True)

    synced: int
