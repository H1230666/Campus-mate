"""广场分页与详情契约，兼容Alpha字段并补游标和展示状态。"""

from typing import Literal

from pydantic import BaseModel

from app.schemas.invitation import InvitationOut

DisplayStatus = Literal["recruiting", "full", "finished", "canceled"]


class SquareItem(InvitationOut):
    display_status: DisplayStatus
    is_expired: bool
    can_join: bool


class SquarePage(BaseModel):
    total: int
    page: int
    page_size: int
    list: list[SquareItem]
    has_more: bool
    next_cursor: str | None = None
