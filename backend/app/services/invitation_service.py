"""邀约加入 / 退出 / 状态流转业务逻辑（issue #30 / #45 / #47）。

仓库层只回答「发生了什么」（``JoinOutcome``），这里负责把结果翻译成
前端可用的业务错误码，保证接口层不出现 if/else 链。
"""

from datetime import datetime

from app.core.exceptions import BusinessException, ErrorCode
from app.repositories import invitation_repo
from app.repositories.invitation_repo import JoinOutcome
from app.schemas.invitation import InvitationOut, InvitationStatus

#: 仓库错误标记 → (业务错误码, 中文提示)
_ERROR_MAP: dict[str, tuple[ErrorCode, str]] = {
    "not_found": (ErrorCode.INVITATION_NOT_FOUND, "邀约不存在或已下线"),
    "full": (ErrorCode.INVITATION_FULL, "名额已满，无法加入"),
    "finished": (ErrorCode.INVITATION_FINISHED, "邀约已结束，无法继续操作"),
    "duplicate": (ErrorCode.INVITATION_ALREADY_JOINED, "你已经加入过该邀约"),
    "not_joined": (ErrorCode.INVITATION_NOT_JOINED, "你还没有加入该邀约"),
}


def _unwrap(outcome: JoinOutcome) -> InvitationOut:
    """成功返回邀约，失败按错误码抛业务异常。"""
    if outcome.error is None and outcome.invitation is not None:
        return outcome.invitation
    code, msg = _ERROR_MAP.get(
        outcome.error or "not_found", (ErrorCode.INVITATION_NOT_FOUND, "邀约不存在或已下线")
    )
    raise BusinessException(code, msg)


def join(invitation_id: int, user_id: int) -> InvitationOut:
    """加入邀约：满员/已结束/重复报名都会被拒绝并返回对应错误码。"""
    return _unwrap(invitation_repo.try_join(invitation_id, user_id))


def leave(invitation_id: int, user_id: int) -> InvitationOut:
    """退出邀约：未加入、已结束的邀约不允许退出。"""
    return _unwrap(invitation_repo.try_leave(invitation_id, user_id))


def change_status(
    invitation_id: int, operator_id: int, target: InvitationStatus
) -> InvitationOut:
    """发布者手动流转状态，非法流转由状态机拒绝（issue #47）。"""
    current = invitation_repo.get_invitation(invitation_id)
    if current is None:
        raise BusinessException(ErrorCode.INVITATION_NOT_FOUND, "邀约不存在或已下线")
    if current.publisher_id != operator_id:
        raise BusinessException(
            ErrorCode.INVITATION_FORBIDDEN, "只有发布者可以修改邀约状态"
        )

    updated = invitation_repo.change_status(invitation_id, target)
    if updated is None:
        raise BusinessException(ErrorCode.INVITATION_NOT_FOUND, "邀约不存在或已下线")
    return updated


def list_participants(
    invitation_id: int, viewer_id: int | None = None
) -> tuple[list[int], bool | None]:
    """参与者概览；邀约不存在时抛 404 业务码。"""
    result = invitation_repo.list_participants(invitation_id, viewer_id)
    if result is None:
        raise BusinessException(ErrorCode.INVITATION_NOT_FOUND, "邀约不存在或已下线")
    return result


def expire_overdue(now: datetime | None = None) -> int:
    """到期邀约批量置为已结束（issue #32），返回受影响条数。"""
    return invitation_repo.expire_overdue(now)
