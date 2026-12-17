"""广场查询接口：有界分页、时间与类型/状态组合、详情ID校验。"""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Request

from app.core.auth import get_optional_user_id
from app.core.exceptions import BusinessException, ErrorCode
from app.schemas.invitation import InvitationStatus, InvitationType
from app.schemas.square import InvitationDetail, SquarePage
from app.services import square_service

router = APIRouter(prefix="/api/invitations", tags=["square"])
MAX_PAGE_SIZE = 50
MAX_PAGE = 10000
MAX_ID = 2147483647
SIZE_DESCRIPTION = "每页条数，默认 10；超过 50 自动截断为 50"


def _invalid_query(message: str) -> BusinessException:
    return BusinessException(ErrorCode.PARAM_VALIDATE_ERROR, message, status_code=422)


@router.get("", response_model=SquarePage)
def list_invitations(
    request: Request,
    page: int = Query(default=1, ge=1, le=MAX_PAGE),
    page_size: int | None = Query(default=None, ge=1, le=2147483647, description=SIZE_DESCRIPTION),
    page_size_alias: int | None = Query(
        default=None, alias="pageSize", ge=1, le=2147483647, description=SIZE_DESCRIPTION
    ),
    inv_type: InvitationType | None = Query(default=None, alias="type"),
    inv_status: InvitationStatus | None = Query(default=None, alias="status"),
    start_from: datetime | None = Query(
        default=None, description="开始时间下界（ISO8601，含时区）"
    ),
    start_to: datetime | None = Query(default=None, description="开始时间上界（ISO8601，含时区）"),
    cursor: str | None = Query(default=None, min_length=1, max_length=2048),
) -> SquarePage:
    for name in (
        "page",
        "page_size",
        "pageSize",
        "type",
        "status",
        "start_from",
        "start_to",
        "cursor",
    ):
        if len(request.query_params.getlist(name)) > 1:
            raise _invalid_query("查询参数不能重复")
    if page_size is not None and page_size_alias is not None and page_size != page_size_alias:
        raise _invalid_query("page_size与pageSize不能冲突")
    for value in (start_from, start_to):
        if value is not None and value.tzinfo is None:
            raise _invalid_query("时间筛选必须带时区")
    if start_from and start_to and start_from > start_to:
        raise _invalid_query("开始日期不能晚于结束日期")
    size = min(
        page_size
        if page_size is not None
        else page_size_alias
        if page_size_alias is not None
        else 10,
        MAX_PAGE_SIZE,
    )
    return square_service.list_invitations(
        page, size, inv_type, inv_status, start_from, start_to, cursor
    )


@router.get("/{invitation_id}", response_model=InvitationDetail)
def get_invitation(
    invitation_id: Annotated[int, Path(ge=1, le=MAX_ID)],
    viewer_id: int | None = Depends(get_optional_user_id),
) -> InvitationDetail:
    item = square_service.get_invitation(invitation_id, viewer_id)
    if item is None:
        raise BusinessException(ErrorCode.INVITATION_NOT_FOUND, "邀约不存在", status_code=404)
    return item
