"""邀约状态流转路由（issue #88）。

只接受状态机允许的目标状态；发布者之外的用户返回 403/42007，
非法流转返回 409/42005，且不会改动数据库记录。
"""

from fastapi import APIRouter, Depends

from app.core.auth import get_current_user_id
from app.schemas.invitation import InvitationOut, InvitationStatusUpdate
from app.services import status_service

router = APIRouter(prefix="/api/invitations", tags=["status"])


@router.patch(
    "/{invitation_id}/status",
    response_model=InvitationOut,
    summary="修改邀约状态（仅发布者）",
)
def update_status(
    invitation_id: int,
    payload: InvitationStatusUpdate,
    user_id: int = Depends(get_current_user_id),
) -> InvitationOut:
    """修改邀约状态。

    - ``recruiting`` → ``full``：仅当人数已达上限；
    - ``full`` → ``recruiting``：仅当人数已回落到上限以下（有人退出）；
    - ``recruiting`` / ``full`` → ``finished``：手动结束活动；
    - ``finished`` 为终态，不能再流转。
    """
    return status_service.change_status(invitation_id, payload.status, user_id)
