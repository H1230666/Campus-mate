"""邀约状态机。

状态取值：

- ``recruiting`` 招募中：可报名，人数未满；
- ``full`` 已满：人数达到上限，不能继续报名；
- ``finished`` 已结束：活动已开始 / 已过期 / 发布者手动结束，只读；
- ``canceled`` 已取消：可读取已有记录，只读。

合法流转（issue #69 / #88）：

``recruiting`` → ``full`` | ``finished``
``full`` → ``recruiting`` | ``finished``（``full → recruiting`` 仅在有人退出、人数回落到上限以下时发生）
``finished`` / ``canceled`` → 不允许再流转

人数与状态必须保持一致，由调用方（报名、退出、状态接口、过期任务）在
同一事务内同时更新；这里只负责“状态本身是否允许跳转”。
"""

from app.core.exceptions import BusinessException, ErrorCode
from app.schemas.invitation import InvitationStatus

#: 允许的状态流转；状态接口不提供取消操作。
ALLOWED_TRANSITIONS: dict[InvitationStatus, frozenset[InvitationStatus]] = {
    InvitationStatus.RECRUITING: frozenset(
        {InvitationStatus.FULL, InvitationStatus.FINISHED}
    ),
    InvitationStatus.FULL: frozenset(
        {InvitationStatus.RECRUITING, InvitationStatus.FINISHED}
    ),
    InvitationStatus.FINISHED: frozenset(),
    InvitationStatus.CANCELED: frozenset(),
}

STATUS_LABELS: dict[InvitationStatus, str] = {
    InvitationStatus.RECRUITING: "招募中",
    InvitationStatus.FULL: "已满",
    InvitationStatus.FINISHED: "已结束",
    InvitationStatus.CANCELED: "已取消",
}


def can_transition(current: InvitationStatus, target: InvitationStatus) -> bool:
    """判断状态流转是否合法。"""
    if current == target:
        return False
    return target in ALLOWED_TRANSITIONS.get(current, frozenset())


def ensure_transition(
    current: InvitationStatus, target: InvitationStatus
) -> InvitationStatus:
    """校验状态流转，非法时抛 42005。"""
    if not can_transition(current, target):
        raise BusinessException(
            ErrorCode.ILLEGAL_TRANSITION,
            f"不允许从「{STATUS_LABELS[current]}」流转到「{STATUS_LABELS[target]}」",
            data={"from": current.value, "to": target.value},
        )
    return target


def status_for_count(current_count: int, max_count: int) -> InvitationStatus:
    """按人数推导状态：满员即 full，否则 recruiting。"""
    return (
        InvitationStatus.FULL
        if current_count >= max_count
        else InvitationStatus.RECRUITING
    )


def ensure_joinable(status: InvitationStatus, current_count: int, max_count: int) -> None:
    """校验邀约是否还能报名。"""
    if status == InvitationStatus.CANCELED:
        raise BusinessException(ErrorCode.ILLEGAL_TRANSITION, "邀约已取消，无法加入")
    if status == InvitationStatus.FINISHED:
        raise BusinessException(
            ErrorCode.INVITATION_FINISHED, "邀约已结束，无法加入"
        )
    if status == InvitationStatus.FULL or current_count >= max_count:
        raise BusinessException(ErrorCode.INVITATION_FULL, "名额已满，无法加入")
