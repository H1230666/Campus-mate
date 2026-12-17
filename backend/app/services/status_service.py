"""邀约状态流转业务逻辑（issue #88）。

状态机的“合法性”由 :mod:`app.services.invitation_state` 统一定义，
人数是否自洽由仓储在同一行锁事务内校验，服务层只负责编排。
"""

from app.repositories import invitation_repo
from app.schemas.invitation import InvitationOut, InvitationStatus


def change_status(
    invitation_id: int, target: InvitationStatus, user_id: int
) -> InvitationOut:
    """修改邀约状态；非法流转 / 非发布者 / 不存在都会抛业务异常。"""
    return invitation_repo.transition_status(invitation_id, target, user_id)
