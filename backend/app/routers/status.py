"""邀约状态流转路由（issue #47 / #32）。"""

from fastapi import APIRouter, Depends

from app.core.auth import get_current_user_id
from app.schemas.invitation import InvitationOut, InvitationStatusUpdate
from app.services import invitation_service

router = APIRouter(prefix="/api/invitations", tags=["status"])


@router.patch(
    "/{invitation_id}/status",
    response_model=InvitationOut,
    summary="发布者流转邀约状态",
)
def update_status(
    invitation_id: int,
    payload: InvitationStatusUpdate,
    operator_id: int = Depends(get_current_user_id),
) -> InvitationOut:
    """按状态机流转：非法目标状态返回 42005，数据库记录保持不变。

    只有发布者可以操作，非发布者返回 42007。
    """
    return invitation_service.change_status(invitation_id, operator_id, payload.status)
