"""邀约状态机（issue #29 / #47 / #48）。

状态与允许的流转集中在这里，任何改状态的路径都必须经过
``assert_transition``，避免出现「已结束的邀约被改回招募中」这类脏数据。

    recruiting ──满员──▶ full ──到期/结束──▶ finished
         │                  ▲   │
         │                  │   └─有人退出─▶ recruiting
         └──────到期/结束────┴──▶ finished

``finished`` 是终态，不允许再流转到任何状态。
"""

from app.core.exceptions import BusinessException, ErrorCode
from app.schemas.invitation import InvitationStatus

#: 允许的显式流转（不含「原状态不变」的幂等调用）
ALLOWED_TRANSITIONS: dict[InvitationStatus, frozenset[InvitationStatus]] = {
    InvitationStatus.RECRUITING: frozenset(
        {InvitationStatus.FULL, InvitationStatus.FINISHED}
    ),
    InvitationStatus.FULL: frozenset(
        {InvitationStatus.RECRUITING, InvitationStatus.FINISHED}
    ),
    InvitationStatus.FINISHED: frozenset(),
}

#: 状态中文名，直接用于错误提示与前端展示
STATUS_LABELS: dict[InvitationStatus, str] = {
    InvitationStatus.RECRUITING: "招募中",
    InvitationStatus.FULL: "已满",
    InvitationStatus.FINISHED: "已结束",
}


def can_transition(current: InvitationStatus, target: InvitationStatus) -> bool:
    """判断状态流转是否合法；原状态等于目标状态视为幂等合法。"""
    if current == target:
        return True
    return target in ALLOWED_TRANSITIONS.get(current, frozenset())


def assert_transition(current: InvitationStatus, target: InvitationStatus) -> None:
    """非法流转直接抛业务异常，数据库记录保持不变。"""
    if can_transition(current, target):
        return
    raise BusinessException(
        ErrorCode.INVITATION_ILLEGAL_TRANSITION,
        f"非法状态流转：{STATUS_LABELS[current]} → {STATUS_LABELS[target]}",
    )


def is_joinable(status: InvitationStatus) -> bool:
    """只有招募中的邀约可以加入。"""
    return status == InvitationStatus.RECRUITING
