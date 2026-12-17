"""报名加入邀约业务逻辑（issue #69 / #70）。"""

from app.core.exceptions import BusinessException, ErrorCode
from app.repositories import invitation_repo
from app.schemas.invitation import InvitationOut

#: 仓储层错误码 → 面向用户的中文提示
_ERROR_MESSAGES: dict[ErrorCode, str] = {
    ErrorCode.INVITATION_NOT_FOUND: "邀约不存在或已被删除",
    ErrorCode.INVITATION_FULL: "名额已满，无法加入",
    ErrorCode.ALREADY_JOINED: "你已经加入过该邀约",
    ErrorCode.INVITATION_FINISHED: "邀约已结束，无法加入",
}


def join(invitation_id: int, user_id: int) -> InvitationOut:
    """加入邀约；业务失败抛 :class:`BusinessException`。"""
    invitation, error = invitation_repo.join_invitation(invitation_id, user_id)
    if error is not None:
        raise BusinessException(error, _ERROR_MESSAGES.get(error, "操作失败"))
    assert invitation is not None  # 无错误时仓储一定返回邀约
    return invitation
