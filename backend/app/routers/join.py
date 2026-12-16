"""邀约加入 / 退出 / 参与者路由（issue #30）。"""

from fastapi import APIRouter, Depends, Header

from app.core.auth import get_current_user_id
from app.schemas.invitation import InvitationOut, InvitationParticipantsOut
from app.services import invitation_service

router = APIRouter(prefix="/api/invitations", tags=["participation"])


def _optional_viewer(
    x_user_id: int | None = Header(default=None, alias="X-User-Id"),
) -> int | None:
    """参与者列表的「我是否已加入」是只读装饰信息，允许匿名访问。"""
    return x_user_id if x_user_id is not None and x_user_id > 0 else None


@router.post("/{invitation_id}/join", response_model=InvitationOut, summary="加入邀约")
def join_invitation(
    invitation_id: int,
    user_id: int = Depends(get_current_user_id),
) -> InvitationOut:
    """加入招募中的邀约：人数 +1，满员自动置为已满。

    错误码：42001 不存在、42002 已满、42003 重复加入、42006 已结束。
    """
    return invitation_service.join(invitation_id, user_id)


@router.delete("/{invitation_id}/join", response_model=InvitationOut, summary="退出邀约")
@router.post("/{invitation_id}/leave", response_model=InvitationOut, summary="退出邀约（兼容写法）")
def leave_invitation(
    invitation_id: int,
    user_id: int = Depends(get_current_user_id),
) -> InvitationOut:
    """退出已加入的邀约：人数 -1，已满的邀约重新回到招募中。

    错误码：42001 不存在、42004 未加入、42006 已结束。
    """
    return invitation_service.leave(invitation_id, user_id)


@router.get(
    "/{invitation_id}/participants",
    response_model=InvitationParticipantsOut,
    summary="查询邀约参与者",
)
def list_participants(
    invitation_id: int,
    viewer_id: int | None = Depends(_optional_viewer),
) -> InvitationParticipantsOut:
    """返回参与者 id 列表；带 ``X-User-Id`` 时额外返回我是否已加入。"""
    user_ids, joined = invitation_service.list_participants(invitation_id, viewer_id)
    return InvitationParticipantsOut(
        invitation_id=invitation_id,
        count=len(user_ids),
        user_ids=user_ids,
        joined=joined,
    )
