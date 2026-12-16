"""邀约广场路由。"""

from fastapi import APIRouter, Query

from app.core.exceptions import BusinessException, ErrorCode
from app.schemas.invitation import (
    InvitationListResponse,
    InvitationOut,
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


@router.get("/{invitation_id}", response_model=InvitationOut)
def get_invitation(invitation_id: int) -> InvitationOut:
    item = square_service.get_invitation(invitation_id)
    if item is None:
        raise BusinessException(ErrorCode.INVITATION_NOT_FOUND, "邀约不存在或已下线")
    return item
