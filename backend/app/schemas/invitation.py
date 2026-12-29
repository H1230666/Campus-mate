"""邀约（搭子）模块的数据模型与查询参数。"""

from datetime import UTC, datetime, timedelta
from enum import Enum
from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints, field_validator

#: 最多允许提前多少天发布邀约
MAX_AHEAD_DAYS = 30


class InvitationType(str, Enum):
    """搭子类型。"""

    STUDY = "study"
    SPORT = "sport"
    FOOD = "food"
    TRAVEL = "travel"
    OTHER = "other"


class InvitationStatus(str, Enum):
    """邀约状态：招募中 / 已满 / 已结束 / 已取消。

    ``finished`` 和 ``canceled`` 为终态，不允许再报名或恢复招募。
    状态接口可识别已有的已取消记录，当前不提供取消操作。
    """

    RECRUITING = "recruiting"
    FULL = "full"
    FINISHED = "finished"
    CANCELED = "canceled"


class InvitationOut(BaseModel):
    """邀约列表与详情返回结构。"""

    id: int
    title: str
    type: InvitationType
    location: str
    start_time: datetime
    current_count: int = Field(ge=0)
    max_count: int = Field(ge=1)
    status: InvitationStatus
    publisher_id: int
    description: str | None = None
    created_at: datetime


class InvitationListQuery(BaseModel):
    """广场列表查询参数：分页 + 类型筛选。"""

    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=10, ge=1, le=50)
    type: InvitationType | None = None


class InvitationListResponse(BaseModel):
    """广场分页列表响应。"""

    total: int
    page: int
    page_size: int
    list: list[InvitationOut]


class InvitationStatusUpdate(BaseModel):
    """修改邀约状态请求体（issue #88）。

    只允许发布者提交，且目标状态必须落在状态机允许的流转内。
    """

    status: InvitationStatus


class ParticipantOut(BaseModel):
    """参与者记录：只暴露用户 id 与加入时间，不泄露手机号等资料。"""

    user_id: int
    joined_at: datetime


class InvitationDetailOut(InvitationOut):
    """邀约详情（issue #70 / #103）。

    人数口径：

    - ``current_count`` **包含发布者**，发布即为 1；
    - ``participants`` 只列报名加入的成员，不含发布者；
    - 因此恒有 ``current_count == participant_count + 1``，
      ``joined`` 表示当前查看者（含发布者）是否已在邀约中。
    """

    participants: list[ParticipantOut] = Field(default_factory=list)
    participant_count: int = Field(default=0, ge=0)
    joined: bool = False


# ---------- 发布与草稿（issue #5 / #6） ----------

TitleText = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=4, max_length=30)
]
LocationText = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=2, max_length=50)
]
DescriptionText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]

#: 草稿允许字段为空，只限制长度，不做必填校验
DraftTitleText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=30)]
DraftLocationText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=50)]
RequestId = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_-]+$"),
]

_CONTROL_CHARS = {chr(code) for code in range(32)} - {"\n", "\t", "\r"}


def _reject_control_chars(value: str) -> str:
    if any(char in _CONTROL_CHARS for char in value):
        raise ValueError("内容不能包含控制字符")
    return value


class InvitationCreate(BaseModel):
    """发布邀约请求体。

    只接收用户可填字段；status / current_count / publisher_id 由服务端决定，
    避免客户端伪造“已满”状态或冒充他人发布。
    ``client_request_id`` 用于幂等：同一用户重复提交同一个 id 只落一条记录。
    """

    title: TitleText
    type: InvitationType
    location: LocationText
    start_time: datetime
    max_count: int = Field(ge=2, le=20, strict=True, description="招募人数上限，2-20 人")
    description: DescriptionText | None = Field(default=None, description="补充说明，最多 500 字")
    client_request_id: RequestId | None = Field(default=None, description="客户端幂等键")
    draft_id: int | None = Field(default=None, ge=1, description="从哪份草稿发布，发布后删除")

    @field_validator("title", "location")
    @classmethod
    def check_text(cls, value: str) -> str:
        return _reject_control_chars(value)

    @field_validator("description")
    @classmethod
    def check_description(cls, value: str | None) -> str | None:
        return _reject_control_chars(value) if value else value

    @field_validator("start_time")
    @classmethod
    def validate_start_time(cls, value: datetime) -> datetime:
        """开始时间必须带时区、晚于当前时间，且最多提前 30 天。"""
        if value.tzinfo is None:
            raise ValueError("开始时间必须带时区，例如 2026-11-12T19:00:00+08:00")
        start = value.astimezone(UTC)
        now = datetime.now(UTC)
        if start <= now:
            raise ValueError("开始时间必须晚于当前时间")
        if start > now + timedelta(days=MAX_AHEAD_DAYS):
            raise ValueError(f"开始时间最多提前 {MAX_AHEAD_DAYS} 天")
        return start


class InvitationDraftIn(BaseModel):
    """草稿保存请求体：所有字段可选，允许用户只填一半就退出。"""

    title: DraftTitleText | None = None
    type: InvitationType | None = None
    location: DraftLocationText | None = None
    start_time: datetime | None = None
    max_count: int | None = Field(default=None, ge=2, le=20, strict=True)
    description: DescriptionText | None = None

    @field_validator("title", "location")
    @classmethod
    def check_text(cls, value: str | None) -> str | None:
        return _reject_control_chars(value) if value else value

    @field_validator("description")
    @classmethod
    def check_description(cls, value: str | None) -> str | None:
        return _reject_control_chars(value) if value else value

    @field_validator("start_time")
    @classmethod
    def validate_start_time(cls, value: datetime | None) -> datetime | None:
        """草稿可以不填时间，但填了就必须带时区，避免发布时产生 8 小时偏移。"""
        if value is not None and value.tzinfo is None:
            raise ValueError("开始时间必须带时区，例如 2026-11-12T19:00:00+08:00")
        return value


class InvitationDraftOut(InvitationDraftIn):
    """草稿返回结构，额外带上 id、创建/更新时间。"""

    id: int
    created_at: datetime
    updated_at: datetime

