"""邀约广场路由。"""


from fastapi import APIRouter, Depends, Query

from app.core.auth import get_optional_user_id
from app.core.exceptions import BusinessException, ErrorCode
from app.schemas.invitation import (
    InvitationDetailOut,
    InvitationListResponse,
    InvitationStatus,
    InvitationType,
)
from app.services import square_service

router = APIRouter(prefix="/api/invitations", tags=["square"])


@router.get("", response_model=InvitationListResponse)
def list_invitations(
    page: int = Query(default=1, ge=1, description="页码，从 1 开始"),
    page_size: int = Query(default=10, ge=1, le=50, description="每页数量，1-50"),
    inv_type: InvitationType | None = Query(default=None, alias="type"),
    inv_status: InvitationStatus | None = Query(default=None, alias="status"),
) -> InvitationListResponse:
    return square_service.list_invitations(page, page_size, inv_type, inv_status)


@router.get("/{invitation_id}", response_model=InvitationDetailOut)
def get_invitation(
    invitation_id: int,
    viewer_id: int | None = Depends(get_optional_user_id),
) -> InvitationDetailOut:
    """详情带参与者列表；携带有效 token 时额外返回 ``joined``。"""
    item = square_service.get_invitation(invitation_id, viewer_id)
    if item is None:
        raise BusinessException(ErrorCode.NOT_FOUND, "邀约不存在")
    return item
