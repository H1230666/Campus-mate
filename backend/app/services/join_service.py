"""报名加入 / 退出邀约业务逻辑（issue #69 / #70）。"""

from app.core.exceptions import BusinessException, ErrorCode
from app.repositories import invitation_repo
from app.schemas.invitation import InvitationOut, ParticipantOut

#: 仓储层错误码 → 面向用户的中文提示
_JOIN_MESSAGES: dict[ErrorCode, str] = {
    ErrorCode.INVITATION_NOT_FOUND: "邀约不存在或已被删除",
    ErrorCode.INVITATION_FULL: "名额已满，无法加入",
    ErrorCode.ALREADY_JOINED: "你已经加入过该邀约",
    ErrorCode.ILLEGAL_TRANSITION: "邀约已取消，无法加入",
    ErrorCode.INVITATION_FINISHED: "邀约已结束，无法加入",
}

_LEAVE_MESSAGES: dict[ErrorCode, str] = {
    ErrorCode.INVITATION_NOT_FOUND: "邀约不存在或已被删除",
    ErrorCode.NOT_PUBLISHER: "发布者不能退出自己发布的邀约",
    ErrorCode.NOT_JOINED: "你还没有加入该邀约，无需退出",
    ErrorCode.ILLEGAL_TRANSITION: "邀约已取消，无法退出",
    ErrorCode.INVITATION_FINISHED: "邀约已结束，无法退出",
}


def join(invitation_id: int, user_id: int) -> InvitationOut:
    """加入邀约；业务失败抛 :class:`BusinessException`。"""
    invitation, error = invitation_repo.join_invitation(invitation_id, user_id)
    if error is not None:
        raise BusinessException(error, _JOIN_MESSAGES.get(error, "操作失败"))
    assert invitation is not None  # 无错误时仓储一定返回邀约
    return invitation


def leave(invitation_id: int, user_id: int) -> InvitationOut:
    """退出邀约；人数与状态在同事务内回退，满员会回到招募中。"""
    invitation, error = invitation_repo.leave_invitation(invitation_id, user_id)
    if error is not None:
        raise BusinessException(error, _LEAVE_MESSAGES.get(error, "操作失败"))
    assert invitation is not None
    return invitation


def participants(invitation_id: int) -> list[ParticipantOut]:
    """参与者列表；邀约不存在抛 42001。"""
    rows = invitation_repo.list_participants(invitation_id)
    if rows is None:
        raise BusinessException(
            ErrorCode.INVITATION_NOT_FOUND, "邀约不存在或已被删除"
        )
    return rows
