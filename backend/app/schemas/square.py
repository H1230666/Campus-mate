"""广场分页与详情契约，兼容Alpha字段并补游标和展示状态。"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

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


class SquareParticipant(BaseModel):
    user_id: int
    joined_at: datetime


class InvitationDetail(BaseModel):
    id: int
    title: str
    type: str
    location: str
    start_time: datetime
    current_count: int = Field(ge=0)
    max_count: int = Field(ge=1)
    status: DisplayStatus
    stored_status: str
    display_status: DisplayStatus
    is_expired: bool
    can_join: bool
    publisher_id: int
    description: str | None
    created_at: datetime
    state_message: str
    participants: list[SquareParticipant] = Field(default_factory=list)
    participant_count: int = Field(default=0, ge=0)
    joined: bool = False
    is_publisher: bool = False
    can_leave: bool = False
