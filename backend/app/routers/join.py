"""报名加入邀约路由。"""

from fastapi import APIRouter, Depends

from app.core.auth import get_current_user_id
from app.schemas.invitation import InvitationOut
from app.services import join_service

router = APIRouter(prefix="/api/invitations", tags=["join"])


@router.post("/{invitation_id}/join", response_model=InvitationOut, summary="报名加入邀约")
def join_invitation(
    invitation_id: int,
    user_id: int = Depends(get_current_user_id),
) -> InvitationOut:
    """报名成功返回更新后的邀约。

    错误码：42001 邀约不存在、42002 名额已满、42003 重复加入、42006 已结束。
    """
    return join_service.join(invitation_id, user_id)
