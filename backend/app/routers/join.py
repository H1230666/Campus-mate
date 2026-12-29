"""报名、退出与参与者查询路由（issue #70）。"""

from fastapi import APIRouter, Depends

from app.core.auth import get_current_user_id
from app.schemas.invitation import InvitationOut, ParticipantOut
from app.services import join_service

router = APIRouter(prefix="/api/invitations", tags=["join"])


@router.post("/{invitation_id}/join", response_model=InvitationOut, summary="报名加入邀约")
def join_invitation(
    invitation_id: int,
    user_id: int = Depends(get_current_user_id),
) -> InvitationOut:
    """报名成功返回更新后的邀约。

    错误码：42001 邀约不存在、42002 名额已满、42003 重复加入、42005 已取消、42006 已结束。
    """
    return join_service.join(invitation_id, user_id)


@router.post(
    "/{invitation_id}/leave", response_model=InvitationOut, summary="退出邀约"
)
def leave_invitation(
    invitation_id: int,
    user_id: int = Depends(get_current_user_id),
) -> InvitationOut:
    """退出成功返回更新后的邀约（人数 -1，满员会回到招募中）。

    错误码：42001 不存在、42004 未加入、42005 已取消、42006 已结束、42007 发布者不能退出。
    """
    return join_service.leave(invitation_id, user_id)


@router.get(
    "/{invitation_id}/participants",
    response_model=list[ParticipantOut],
    summary="查询邀约参与者（不含发布者）",
)
def list_participants(invitation_id: int) -> list[ParticipantOut]:
    """返回按加入时间排序的报名成员列表；发布者不在其中。"""
    return join_service.participants(invitation_id)
