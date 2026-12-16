"""邀约数据访问层（issue #29 / #30）。

中期版本用内存列表占位，本版把邀约与参与者整体落到数据库
（开发/测试 SQLite，生产 MySQL），对外函数签名保持不变，
广场、发布、草稿三个模块无需感知存储变化。

并发安全（issue #29 / #45）：
1. 先 ``SELECT ... FOR UPDATE`` 拿行锁（MySQL InnoDB 生效，SQLite 退化为写锁）；
2. 再执行 ``UPDATE ... WHERE status='recruiting' AND current_count < max_count``
   的条件更新，即使行锁被绕过，也不可能把人数加到上限之外。

草稿仍保存在进程内字典里，迁库由 issue #21 负责，本版不改动。
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError, OperationalError

from app.db import init_db, session_scope
from app.models.invitation import Invitation, InvitationParticipant
from app.schemas.invitation import (
    InvitationCreate,
    InvitationDraftIn,
    InvitationDraftOut,
    InvitationOut,
    InvitationStatus,
    InvitationType,
)
from app.services.invitation_state import assert_transition

# ---------- 时间工具：库里统一存 UTC naive，对外统一返回 UTC aware ----------


def _now_naive() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def _as_naive(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value
    return value.astimezone(UTC).replace(tzinfo=None)


def _as_utc(value: datetime) -> datetime:
    """数据库读出的时间补回 UTC 时区，避免前端出现 8 小时偏移。"""
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def _to_out(row: Invitation) -> InvitationOut:
    return InvitationOut(
        id=row.id,
        title=row.title,
        type=InvitationType(row.type),
        location=row.location,
        start_time=_as_utc(row.start_time),
        current_count=row.current_count,
        max_count=row.max_count,
        status=InvitationStatus(row.status),
        publisher_id=row.publisher_id,
        description=row.description,
        created_at=_as_utc(row.created_at),
    )


@dataclass(slots=True)
class JoinOutcome:
    """加入/退出结果：``error`` 为 None 表示成功。"""

    invitation: InvitationOut | None
    error: str | None = None


#: SQLite 在「先读后写」事务升级时可能直接返回 busy，最多重试几次
_MAX_BUSY_RETRIES = 5


def _is_busy_error(exc: OperationalError) -> bool:
    message = str(exc).lower()
    return "locked" in message or "busy" in message


def _with_busy_retry[T](action: Callable[[], T]) -> T:
    """对 SQLite 瞬时 busy 做有限重试；其他异常原样抛出。

    MySQL 下行锁是阻塞等待，不会进这个分支，因此不影响生产语义。
    """
    for attempt in range(_MAX_BUSY_RETRIES):
        try:
            return action()
        except OperationalError as exc:
            if not _is_busy_error(exc) or attempt == _MAX_BUSY_RETRIES - 1:
                raise
            time.sleep(0.02 * (attempt + 1))
    raise AssertionError("unreachable")  # pragma: no cover


# ---------- 种子数据 ----------

_SEED: list[dict[str, object]] = [
    {
        "id": 1,
        "title": "图书馆自习搭子",
        "type": "study",
        "location": "图书馆三楼自习区",
        "start_in_hours": 3,
        "current_count": 2,
        "max_count": 4,
        "status": "recruiting",
        "publisher_id": 101,
        "description": "一起备考六级，互相监督。",
        "created_hours_ago": 68,
    },
    {
        "id": 2,
        "title": "羽毛球约球",
        "type": "sport",
        "location": "东区体育馆",
        "start_in_hours": 24,
        "current_count": 4,
        "max_count": 4,
        "status": "full",
        "publisher_id": 102,
        "description": "双打还差一位，水平不限。",
        "created_hours_ago": 66,
    },
    {
        "id": 3,
        "title": "食堂拼饭",
        "type": "food",
        "location": "二食堂二楼",
        "start_in_hours": 5,
        "current_count": 1,
        "max_count": 3,
        "status": "recruiting",
        "publisher_id": 103,
        "description": "新开的麻辣香锅，来两个饭搭子。",
        "created_hours_ago": 45,
    },
    {
        "id": 4,
        "title": "周末爬山",
        "type": "travel",
        "location": "校门口集合",
        "start_in_hours": 48,
        "current_count": 3,
        "max_count": 6,
        "status": "recruiting",
        "publisher_id": 104,
        "description": "周末郊外徒步，AA 拼车。",
        "created_hours_ago": 41,
    },
    {
        "id": 5,
        "title": "算法刷题小组",
        "type": "study",
        "location": "一教 204",
        "start_in_hours": 8,
        "current_count": 5,
        "max_count": 5,
        "status": "full",
        "publisher_id": 105,
        "description": "LeetCode 每日一题。",
        "created_hours_ago": 22,
    },
    {
        "id": 6,
        "title": "夜跑五公里",
        "type": "sport",
        "location": "西操场",
        "start_in_hours": 6,
        "current_count": 2,
        "max_count": 8,
        "status": "recruiting",
        "publisher_id": 106,
        "description": "配速 6 分半，轻松跑。",
        "created_hours_ago": 20,
    },
    {
        "id": 7,
        "title": "奶茶探店",
        "type": "food",
        "location": "北门商业街",
        "start_in_hours": 27,
        "current_count": 2,
        "max_count": 4,
        "status": "recruiting",
        "publisher_id": 107,
        "description": "新店开业，第二杯半价。",
        "created_hours_ago": 18,
    },
    {
        "id": 8,
        "title": "校园摄影扫街",
        "type": "other",
        "location": "樱花大道",
        "start_in_hours": 53,
        "current_count": 1,
        "max_count": 3,
        "status": "recruiting",
        "publisher_id": 108,
        "description": "互相当模特，手机相机皆可。",
        "created_hours_ago": 16,
    },
]

#: 草稿箱：一个用户同时只保留一份草稿（迁库见 issue #21）
_DRAFTS: dict[int, InvitationDraftOut] = {}


def reset_store() -> None:
    """重置数据库（测试专用）：清空邀约与参与者，恢复种子数据与空草稿箱。"""
    init_db()
    now = _now_naive()
    with session_scope() as session:
        session.execute(delete(InvitationParticipant))
        session.execute(delete(Invitation))
        session.add_all(
            [
                Invitation(
                    id=row["id"],
                    title=row["title"],
                    type=row["type"],
                    location=row["location"],
                    start_time=now + timedelta(hours=row["start_in_hours"]),
                    current_count=row["current_count"],
                    max_count=row["max_count"],
                    status=row["status"],
                    publisher_id=row["publisher_id"],
                    description=row["description"],
                    created_at=now - timedelta(hours=row["created_hours_ago"]),
                    updated_at=now - timedelta(hours=row["created_hours_ago"]),
                )
                for row in _SEED
            ]
        )
    _DRAFTS.clear()


# ---------- 广场查询 ----------


def list_invitations(
    page: int,
    page_size: int,
    inv_type: InvitationType | None,
    inv_status: InvitationStatus | None = None,
) -> tuple[int, list[InvitationOut]]:
    """返回广场可见邀约（招募中 / 已满）的分页结果与总数。"""
    conditions = [
        Invitation.status.in_(
            (InvitationStatus.RECRUITING.value, InvitationStatus.FULL.value)
        )
    ]
    if inv_type is not None:
        conditions.append(Invitation.type == inv_type.value)
    if inv_status is not None:
        conditions.append(Invitation.status == inv_status.value)

    with session_scope() as session:
        total = session.scalar(
            select(func.count()).select_from(Invitation).where(*conditions)
        )
        rows = session.scalars(
            select(Invitation)
            .where(*conditions)
            .order_by(Invitation.created_at.desc(), Invitation.id.desc())
            .limit(page_size)
            .offset((page - 1) * page_size)
        ).all()
        return int(total or 0), [_to_out(row) for row in rows]


def get_invitation(invitation_id: int) -> InvitationOut | None:
    """按 id 查询单条邀约，不存在时返回 None。"""
    with session_scope() as session:
        row = session.get(Invitation, invitation_id)
        return _to_out(row) if row is not None else None


def create_invitation(payload: InvitationCreate, publisher_id: int) -> InvitationOut:
    """发布一条新邀约。

    状态、当前人数（发布者本人占 1 个名额）、创建时间全部由服务端赋值，
    客户端即便伪造 status / current_count 也会被忽略。
    """
    now = _now_naive()
    with session_scope() as session:
        row = Invitation(
            title=payload.title,
            type=payload.type.value,
            location=payload.location,
            start_time=_as_naive(payload.start_time),
            current_count=1,
            max_count=payload.max_count,
            status=InvitationStatus.RECRUITING.value,
            publisher_id=publisher_id,
            description=payload.description,
            created_at=now,
            updated_at=now,
        )
        session.add(row)
        session.flush()
        return _to_out(row)


# ---------- 加入 / 退出（issue #29 / #30 / #45） ----------

_JOIN_ERROR_MESSAGES = {
    "not_found": "invitation not found",
    "full": "名额已满",
    "finished": "邀约已结束",
    "duplicate": "你已加入该邀约",
    "not_joined": "你还没有加入该邀约",
}


def try_join(invitation_id: int, user_id: int) -> JoinOutcome:
    """加入邀约。

    返回 ``JoinOutcome(invitation, error)``，``error`` 取值：
    ``not_found`` / ``finished`` / ``full`` / ``duplicate`` / ``None``。
    这几类「拒绝」是业务预期内的，不抛异常，交给上层映射错误码。
    """
    return _with_busy_retry(lambda: _join_once(invitation_id, user_id))


def _join_once(invitation_id: int, user_id: int) -> JoinOutcome:
    """单次加入事务：行锁 + 条件更新，失败由上层重试或映射错误码。"""
    try:
        with session_scope() as session:
            row = session.execute(
                select(Invitation)
                .where(Invitation.id == invitation_id)
                .with_for_update()
            ).scalar_one_or_none()
            if row is None:
                return JoinOutcome(None, "not_found")

            now = _now_naive()
            if row.start_time <= now:
                # 懒过期兜底：定时任务没跑到，也不会让过期邀约继续被加入
                if row.status != InvitationStatus.FINISHED.value:
                    assert_transition(
                        InvitationStatus(row.status), InvitationStatus.FINISHED
                    )
                    row.status = InvitationStatus.FINISHED.value
                    row.updated_at = now
                    session.flush()
                return JoinOutcome(_to_out(row), "finished")

            if row.status == InvitationStatus.FINISHED.value:
                return JoinOutcome(_to_out(row), "finished")
            if row.status == InvitationStatus.FULL.value:
                return JoinOutcome(_to_out(row), "full")

            already = session.scalar(
                select(InvitationParticipant.id).where(
                    InvitationParticipant.invitation_id == invitation_id,
                    InvitationParticipant.user_id == user_id,
                )
            )
            if already is not None:
                return JoinOutcome(_to_out(row), "duplicate")

            # 条件更新：状态必须是招募中且人数未到上限，才会真正 +1
            result = session.execute(
                update(Invitation)
                .where(
                    Invitation.id == invitation_id,
                    Invitation.status == InvitationStatus.RECRUITING.value,
                    Invitation.current_count < Invitation.max_count,
                )
                .values(current_count=Invitation.current_count + 1, updated_at=now)
            )
            if result.rowcount != 1:
                session.refresh(row)
                return JoinOutcome(_to_out(row), "full")

            session.add(
                InvitationParticipant(
                    invitation_id=invitation_id, user_id=user_id, joined_at=now
                )
            )
            session.flush()
            session.refresh(row)

            if (
                row.current_count >= row.max_count
                and row.status == InvitationStatus.RECRUITING.value
            ):
                assert_transition(InvitationStatus.RECRUITING, InvitationStatus.FULL)
                row.status = InvitationStatus.FULL.value
                row.updated_at = now
                session.flush()

            return JoinOutcome(_to_out(row))
    except IntegrityError:
        # 唯一约束兜底：同一个人并发点两次，只有一次能落库
        return JoinOutcome(get_invitation(invitation_id), "duplicate")


def try_leave(invitation_id: int, user_id: int) -> JoinOutcome:
    """退出邀约，人数 -1；已满的邀约退出后自动回到招募中。"""
    return _with_busy_retry(lambda: _leave_once(invitation_id, user_id))


def _leave_once(invitation_id: int, user_id: int) -> JoinOutcome:
    with session_scope() as session:
        row = session.execute(
            select(Invitation).where(Invitation.id == invitation_id).with_for_update()
        ).scalar_one_or_none()
        if row is None:
            return JoinOutcome(None, "not_found")

        participant = session.scalars(
            select(InvitationParticipant).where(
                InvitationParticipant.invitation_id == invitation_id,
                InvitationParticipant.user_id == user_id,
            )
        ).first()
        if row.status == InvitationStatus.FINISHED.value:
            return JoinOutcome(_to_out(row), "finished")
        if participant is None:
            return JoinOutcome(_to_out(row), "not_joined")

        now = _now_naive()
        session.delete(participant)
        session.flush()

        # 发布者始终占 1 个名额，人数不会降到 0
        new_count = max(row.current_count - 1, 1)
        if row.status == InvitationStatus.FULL.value and new_count < row.max_count:
            assert_transition(InvitationStatus.FULL, InvitationStatus.RECRUITING)
            row.status = InvitationStatus.RECRUITING.value
        row.current_count = new_count
        row.updated_at = now
        session.flush()
        return JoinOutcome(_to_out(row))


def join_invitation(
    invitation_id: int, user_id: int
) -> tuple[InvitationOut | None, str | None]:
    """兼容旧调用方的加入接口：返回 ``(邀约, 错误消息)``。"""
    outcome = try_join(invitation_id, user_id)
    message = _JOIN_ERROR_MESSAGES.get(outcome.error) if outcome.error else None
    return outcome.invitation, message


def leave_invitation(
    invitation_id: int, user_id: int
) -> tuple[InvitationOut | None, str | None]:
    """兼容旧调用方的退出接口：返回 ``(邀约, 错误消息)``。"""
    outcome = try_leave(invitation_id, user_id)
    message = _JOIN_ERROR_MESSAGES.get(outcome.error) if outcome.error else None
    return outcome.invitation, message


def list_participants(
    invitation_id: int, viewer_id: int | None = None
) -> tuple[list[int], bool | None] | None:
    """返回参与者 user_id 列表与「当前用户是否已加入」；邀约不存在返回 None。"""
    with session_scope() as session:
        if session.get(Invitation, invitation_id) is None:
            return None
        user_ids = list(
            session.scalars(
                select(InvitationParticipant.user_id)
                .where(InvitationParticipant.invitation_id == invitation_id)
                .order_by(InvitationParticipant.joined_at.asc())
            ).all()
        )
        joined = None if viewer_id is None else viewer_id in user_ids
        return user_ids, joined


# ---------- 状态流转与到期结束（issue #47 / #32） ----------


def change_status(invitation_id: int, target: InvitationStatus) -> InvitationOut | None:
    """按状态机改状态；非法流转抛 ``INVITATION_ILLEGAL_TRANSITION``。"""
    with session_scope() as session:
        row = session.execute(
            select(Invitation).where(Invitation.id == invitation_id).with_for_update()
        ).scalar_one_or_none()
        if row is None:
            return None

        current = InvitationStatus(row.status)
        assert_transition(current, target)
        if current == target:
            return _to_out(row)

        row.status = target.value
        row.updated_at = _now_naive()
        session.flush()
        return _to_out(row)


def expire_overdue(now: datetime | None = None) -> int:
    """把到达活动时间、仍在招募中/已满的邀约批量置为已结束，返回影响行数。"""
    moment = _as_naive(now) if now is not None else _now_naive()
    with session_scope() as session:
        result = session.execute(
            update(Invitation)
            .where(
                Invitation.start_time <= moment,
                Invitation.status.in_(
                    (InvitationStatus.RECRUITING.value, InvitationStatus.FULL.value)
                ),
            )
            .values(status=InvitationStatus.FINISHED.value, updated_at=moment)
        )
        return int(result.rowcount or 0)


# ---------- 草稿（issue #6） ----------


def save_draft(publisher_id: int, payload: InvitationDraftIn) -> InvitationDraftOut:
    """保存草稿：只覆盖本次提交的字段，未提交字段保留原值。"""
    existing = _DRAFTS.get(publisher_id)
    data: dict[str, object] = {}
    if existing is not None:
        data = existing.model_dump(exclude={"updated_at"})
    for field in payload.model_fields_set:
        data[field] = getattr(payload, field)

    draft = InvitationDraftOut(**data, updated_at=datetime.now(UTC))
    _DRAFTS[publisher_id] = draft
    return draft


def get_draft(publisher_id: int) -> InvitationDraftOut | None:
    """查询用户当前草稿，没有则返回 None。"""
    return _DRAFTS.get(publisher_id)


def clear_draft(publisher_id: int) -> bool:
    """删除草稿，返回是否确实存在（用于幂等语义）。"""
    return _DRAFTS.pop(publisher_id, None) is not None
