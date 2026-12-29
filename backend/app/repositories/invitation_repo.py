"""邀约 / 草稿数据访问层（SQLAlchemy 持久化）。

对外仍暴露模块级函数，路由与服务不需要感知 Session 细节；
后续若要换成 Repository 类或异步 ORM，只需保持函数签名不变。
"""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from functools import wraps
from time import sleep
from typing import Any

from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

from app.core.exceptions import BusinessException, ErrorCode
from app.core.time_utils import as_utc, has_started
from app.db.seed import seed_demo_data
from app.db.session import SessionLocal, engine
from app.models.invitation import (
    Draft,
    Invitation,
    InvitationParticipant,
    utcnow,
)
from app.schemas.invitation import (
    InvitationCreate,
    InvitationDetailOut,
    InvitationDraftIn,
    InvitationDraftOut,
    InvitationOut,
    InvitationStatus,
    InvitationType,
    ParticipantOut,
)
from app.services.invitation_state import ensure_transition

DRAFT_EXPIRE_DAYS = 14

#: 遇到数据库锁冲突（MySQL 1205/1213、SQLite database is locked）时的重试次数
_MAX_LOCK_RETRIES = 4
_LOCK_ERROR_HINTS = (
    "locked",
    "deadlock",
    "try restarting transaction",
    "1205",
    "1213",
)


def _is_lock_error(exc: OperationalError) -> bool:
    message = str(getattr(exc, "orig", exc)).lower()
    return any(hint in message for hint in _LOCK_ERROR_HINTS)


def _retry_on_lock(func: Callable[..., Any]) -> Callable[..., Any]:
    """写操作遇到临时锁冲突时退避重试，避免并发报名/退出直接 500。"""

    @wraps(func)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        for attempt in range(_MAX_LOCK_RETRIES):
            try:
                return func(*args, **kwargs)
            except OperationalError as exc:
                if attempt == _MAX_LOCK_RETRIES - 1 or not _is_lock_error(exc):
                    raise
                sleep(0.05 * (2**attempt))
        raise AssertionError("unreachable")

    return wrapper


@contextmanager
def _session() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def _utc(value: datetime | None) -> datetime | None:
    """数据库取出的 naive datetime 统一按 UTC 解释。"""
    if value is None:
        return None
    return as_utc(value)


def _naive_utc(value: datetime | None) -> datetime | None:
    """统一转成“不带时区的 UTC”。

    注意：数据库里存的就是 naive UTC，不能再走 ``astimezone``——
    naive datetime 会被当成服务器本地时区（CST +8），把未来时间算成过去。
    """
    if value is None:
        return None
    return as_utc(value).replace(tzinfo=None)


def _to_out(row: Invitation) -> InvitationOut:
    return InvitationOut(
        id=row.id,
        title=row.title,
        type=InvitationType(row.type),
        location=row.location,
        start_time=_utc(row.start_time),
        current_count=row.current_count,
        max_count=row.max_count,
        status=InvitationStatus(row.status),
        publisher_id=row.publisher_id,
        description=row.description,
        created_at=_utc(row.created_at),
    )


def _to_draft(row: Draft) -> InvitationDraftOut:
    return InvitationDraftOut(
        id=row.id,
        title=row.title,
        type=InvitationType(row.type) if row.type else None,
        location=row.location,
        start_time=_utc(row.start_time),
        max_count=row.max_count,
        description=row.description,
        created_at=_utc(row.created_at),
        updated_at=_utc(row.updated_at),
    )


def _apply_draft_payload(row: Draft, payload: InvitationDraftIn) -> None:
    for field in payload.model_fields_set:
        value = getattr(payload, field)
        if field == "start_time":
            value = _naive_utc(value)
        setattr(row, field, value)
    row.updated_at = utcnow()


def _assert_isolated_test_database() -> None:
    """兜底保护：只有内存 SQLite 才允许执行测试清库。

    即使测试进程没有走 conftest（例如误用开发库），也不会删除 MySQL / 文件库数据。
    """
    database = engine.url.database
    if engine.url.get_backend_name() != "sqlite" or database not in (None, "", ":memory:"):
        safe_url = engine.url.render_as_string(hide_password=True)
        raise RuntimeError(
            "reset_store 仅允许在内存 SQLite 测试库上执行，"
            f"当前数据库为 {safe_url}"
        )


def reset_store() -> None:
    """重置存储（测试专用）：清空邀约、参与者与草稿，并恢复演示数据。"""
    _assert_isolated_test_database()
    with _session() as db:
        db.execute(delete(InvitationParticipant))
        db.execute(delete(Draft))
        db.execute(delete(Invitation))
        seed_demo_data(db)


def list_invitations(
    page: int,
    page_size: int,
    inv_type: InvitationType | None,
    inv_status: InvitationStatus | None = None,
) -> tuple[int, list[InvitationOut]]:
    """分页查询广场可见邀约（招募中 / 已满）。"""
    with _session() as db:
        conditions = [
            Invitation.status.in_(
                [InvitationStatus.RECRUITING.value, InvitationStatus.FULL.value]
            )
        ]
        if inv_type is not None:
            conditions.append(Invitation.type == inv_type.value)
        if inv_status is not None:
            conditions.append(Invitation.status == inv_status.value)

        total = db.scalar(select(func.count()).select_from(Invitation).where(*conditions)) or 0
        rows = db.scalars(
            select(Invitation)
            .where(*conditions)
            .order_by(Invitation.created_at.desc(), Invitation.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
        return total, [_to_out(row) for row in rows]


def get_invitation(invitation_id: int) -> InvitationOut | None:
    with _session() as db:
        row = db.get(Invitation, invitation_id)
        return _to_out(row) if row else None


def create_invitation(
    payload: InvitationCreate,
    publisher_id: int,
    client_request_id: str | None = None,
) -> InvitationOut:
    """写入一条邀约；带 ``client_request_id`` 时保证同一用户幂等。"""
    invitation, _ = create_invitation_idempotent(
        payload, publisher_id, client_request_id=client_request_id
    )
    return invitation


def create_invitation_idempotent(
    payload: InvitationCreate,
    publisher_id: int,
    client_request_id: str | None = None,
) -> tuple[InvitationOut, bool]:
    """写入邀约并返回 ``(邀约, 是否本次新建)``，供幂等重试跳过草稿清理。"""
    with _session() as db:
        if client_request_id:
            existing = db.scalar(
                select(Invitation).where(
                    Invitation.publisher_id == publisher_id,
                    Invitation.client_request_id == client_request_id,
                )
            )
            if existing is not None:
                return _to_out(existing), False

        row = Invitation(
            title=payload.title,
            type=payload.type.value,
            location=payload.location,
            start_time=_naive_utc(payload.start_time),
            current_count=1,
            max_count=payload.max_count,
            status=InvitationStatus.RECRUITING.value,
            publisher_id=publisher_id,
            description=payload.description,
            client_request_id=client_request_id,
            created_at=utcnow(),
            updated_at=utcnow(),
        )
        db.add(row)
        try:
            db.flush()
        except IntegrityError:
            # 并发下同一幂等键可能同时插入，回滚后返回已有记录
            db.rollback()
            if client_request_id:
                existing = db.scalar(
                    select(Invitation).where(
                        Invitation.publisher_id == publisher_id,
                        Invitation.client_request_id == client_request_id,
                    )
                )
                if existing is not None:
                    return _to_out(existing), False
            raise
        return _to_out(row), True


@_retry_on_lock
def join_invitation(
    invitation_id: int, user_id: int
) -> tuple[InvitationOut | None, ErrorCode | None]:
    """报名加入邀约；返回 ``(邀约, 错误码)``。

    并发安全依赖 ``SELECT ... FOR UPDATE`` 行锁（MySQL/InnoDB 下生效）：
    同一邀约的报名请求在同一事务内串行执行，人数与状态一起更新，
    从根上避免“多人同时读到最后一名额”导致的超员（issue #69 / #86）。
    Single SQLite（测试）会退化为整库写锁，语义一致。
    """
    with _session() as db:
        row = db.scalar(
            select(Invitation).where(Invitation.id == invitation_id).with_for_update()
        )
        if row is None:
            return None, ErrorCode.INVITATION_NOT_FOUND

        # 发布者已计入 current_count（发布即为 1 人），不能重复加入
        if row.publisher_id == user_id:
            return _to_out(row), ErrorCode.ALREADY_JOINED

        if row.status == InvitationStatus.CANCELED.value:
            return _to_out(row), ErrorCode.ILLEGAL_TRANSITION

        # 活动时间已到：即使定时任务还没扫到，也在报名时报“已结束”（issue #90）
        if has_started(row.start_time, utcnow()):
            row.status = InvitationStatus.FINISHED.value
            row.updated_at = utcnow()
            db.flush()
            return _to_out(row), ErrorCode.INVITATION_FINISHED

        current_status = InvitationStatus(row.status)
        if current_status == InvitationStatus.FINISHED:
            return _to_out(row), ErrorCode.INVITATION_FINISHED
        if (
            current_status == InvitationStatus.FULL
            or row.current_count >= row.max_count
        ):
            return _to_out(row), ErrorCode.INVITATION_FULL

        joined = db.scalar(
            select(InvitationParticipant).where(
                InvitationParticipant.invitation_id == invitation_id,
                InvitationParticipant.user_id == user_id,
            )
        )
        if joined is not None:
            return _to_out(row), ErrorCode.ALREADY_JOINED

        # 原子占位：只有“仍在招募且未满”时这条 UPDATE 才会命中，
        # 作为行锁之外的最终防线，保证并发下人数不会越过上限（issue #86）。
        placed = db.execute(
            update(Invitation)
            .where(
                Invitation.id == invitation_id,
                Invitation.status == InvitationStatus.RECRUITING.value,
                Invitation.current_count < Invitation.max_count,
            )
            .values(current_count=Invitation.current_count + 1, updated_at=utcnow())
        )
        if placed.rowcount != 1:
            db.refresh(row)
            error = {
                InvitationStatus.FINISHED.value: ErrorCode.INVITATION_FINISHED,
                InvitationStatus.CANCELED.value: ErrorCode.ILLEGAL_TRANSITION,
            }.get(row.status, ErrorCode.INVITATION_FULL)
            return _to_out(row), error

        db.add(
            InvitationParticipant(invitation_id=invitation_id, user_id=user_id)
        )
        try:
            db.flush()
        except IntegrityError:
            # 同一用户并发重复提交：唯一约束兜底，整个事务回滚（含人数 +1）
            raise BusinessException(
                ErrorCode.ALREADY_JOINED, "你已经加入过该邀约"
            ) from None

        db.execute(
            update(Invitation)
            .where(
                Invitation.id == invitation_id,
                Invitation.current_count >= Invitation.max_count,
            )
            .values(status=InvitationStatus.FULL.value, updated_at=utcnow())
        )
        db.flush()
        db.refresh(row)
        return _to_out(row), None


@_retry_on_lock
def leave_invitation(
    invitation_id: int, user_id: int
) -> tuple[InvitationOut | None, ErrorCode | None]:
    """退出邀约；返回 ``(邀约, 错误码)``。

    与报名一样在行锁事务内更新人数与状态；已满的邀约有人退出后会自动回到
    ``recruiting``（issue #70）。
    """
    with _session() as db:
        row = db.scalar(
            select(Invitation).where(Invitation.id == invitation_id).with_for_update()
        )
        if row is None:
            return None, ErrorCode.INVITATION_NOT_FOUND
        if row.publisher_id == user_id:
            return _to_out(row), ErrorCode.NOT_PUBLISHER

        if row.status == InvitationStatus.CANCELED.value:
            return _to_out(row), ErrorCode.ILLEGAL_TRANSITION
        if row.status == InvitationStatus.FINISHED.value or has_started(row.start_time, utcnow()):
            return _to_out(row), ErrorCode.INVITATION_FINISHED

        participant = db.scalar(
            select(InvitationParticipant).where(
                InvitationParticipant.invitation_id == invitation_id,
                InvitationParticipant.user_id == user_id,
            )
        )
        if participant is None:
            return _to_out(row), ErrorCode.NOT_JOINED

        db.delete(participant)
        db.execute(
            update(Invitation)
            .where(
                Invitation.id == invitation_id,
                Invitation.current_count > 1,
            )
            .values(current_count=Invitation.current_count - 1, updated_at=utcnow())
        )
        # 有人退出后若人数回落到上限以下，状态从 full 回到 recruiting
        db.execute(
            update(Invitation)
            .where(
                Invitation.id == invitation_id,
                Invitation.current_count < Invitation.max_count,
            )
            .values(status=InvitationStatus.RECRUITING.value, updated_at=utcnow())
        )
        db.flush()
        db.refresh(row)
        return _to_out(row), None


def list_participants(invitation_id: int) -> list[ParticipantOut] | None:
    """列出邀约的报名成员（不含发布者）；邀约不存在返回 ``None``。"""
    with _session() as db:
        if db.get(Invitation, invitation_id) is None:
            return None
        rows = db.scalars(
            select(InvitationParticipant)
            .where(InvitationParticipant.invitation_id == invitation_id)
            .order_by(
                InvitationParticipant.created_at.asc(),
                InvitationParticipant.id.asc(),
            )
        ).all()
        return [
            ParticipantOut(user_id=row.user_id, joined_at=_utc(row.created_at))
            for row in rows
        ]


def get_invitation_detail(
    invitation_id: int, viewer_id: int | None = None
) -> InvitationDetailOut | None:
    """邀约详情：带上参与者列表与当前查看者是否已加入。"""
    with _session() as db:
        row = db.get(Invitation, invitation_id)
        if row is None:
            return None

        participants = [
            ParticipantOut(user_id=item.user_id, joined_at=_utc(item.created_at))
            for item in db.scalars(
                select(InvitationParticipant)
                .where(InvitationParticipant.invitation_id == invitation_id)
                .order_by(
                    InvitationParticipant.created_at.asc(),
                    InvitationParticipant.id.asc(),
                )
            ).all()
        ]
        joined = viewer_id is not None and (
            viewer_id == row.publisher_id
            or any(item.user_id == viewer_id for item in participants)
        )
        base = _to_out(row)
        return InvitationDetailOut(
            **base.model_dump(),
            participants=participants,
            participant_count=len(participants),
            joined=joined,
        )


@_retry_on_lock
def transition_status(
    invitation_id: int, target: InvitationStatus, user_id: int
) -> InvitationOut:
    """修改邀约状态（issue #88）。

    在同一个行锁事务内完成：存在性 → 发布者权限 → 状态机流转 → 人数一致性，
    任一步不满足直接抛业务异常，数据库记录保持不变。

    Raises:
        BusinessException: 42001 不存在、42007 非发布者、42005 非法流转。
    """
    with _session() as db:
        row = db.scalar(
            select(Invitation).where(Invitation.id == invitation_id).with_for_update()
        )
        if row is None:
            raise BusinessException(
                ErrorCode.INVITATION_NOT_FOUND, "邀约不存在或已被删除"
            )
        if row.publisher_id != user_id:
            raise BusinessException(
                ErrorCode.NOT_PUBLISHER, "只有发布者可以修改邀约状态"
            )

        current = InvitationStatus(row.status)
        ensure_transition(current, target)

        # 人数与状态必须自洽：未满不能手动置为已满，满员也不能改回招募中
        if target == InvitationStatus.FULL and row.current_count < row.max_count:
            raise BusinessException(
                ErrorCode.ILLEGAL_TRANSITION,
                f"当前仅 {row.current_count}/{row.max_count} 人，报名未满不能设为已满",
                data={
                    "from": current.value,
                    "to": target.value,
                    "current_count": row.current_count,
                    "max_count": row.max_count,
                },
            )
        if target == InvitationStatus.RECRUITING and row.current_count >= row.max_count:
            raise BusinessException(
                ErrorCode.ILLEGAL_TRANSITION,
                f"当前已 {row.current_count}/{row.max_count} 人，人满不能改回招募中",
                data={
                    "from": current.value,
                    "to": target.value,
                    "current_count": row.current_count,
                    "max_count": row.max_count,
                },
            )

        row.status = target.value
        row.updated_at = utcnow()
        db.flush()
        return _to_out(row)


# ---------- 过期自动结束 ----------


@_retry_on_lock
def expire_due_invitations(now: datetime | None = None) -> int:
    """把活动时间已到的招募中 / 已满邀约置为已结束，返回更新条数（issue #90）。"""
    cutoff = _naive_utc(now or datetime.now(UTC))
    with _session() as db:
        result = db.execute(
            update(Invitation)
            .where(
                Invitation.status.in_(
                    [
                        InvitationStatus.RECRUITING.value,
                        InvitationStatus.FULL.value,
                    ]
                ),
                Invitation.start_time <= cutoff,
            )
            .values(status=InvitationStatus.FINISHED.value, updated_at=utcnow())
        )
        return int(result.rowcount or 0)


# ---------- 草稿 ----------


def cleanup_expired_drafts(days: int = DRAFT_EXPIRE_DAYS) -> int:
    """清理超过 ``days`` 天未更新的草稿，返回删除条数。"""
    cutoff = utcnow() - timedelta(days=days)
    with _session() as db:
        result = db.execute(delete(Draft).where(Draft.updated_at < cutoff))
        return int(result.rowcount or 0)


def list_drafts(publisher_id: int) -> list[InvitationDraftOut]:
    cleanup_expired_drafts()
    with _session() as db:
        rows = db.scalars(
            select(Draft)
            .where(Draft.publisher_id == publisher_id)
            .order_by(Draft.updated_at.desc(), Draft.id.desc())
        ).all()
        return [_to_draft(row) for row in rows]


def get_draft_by_id(publisher_id: int, draft_id: int) -> InvitationDraftOut | None:
    # 详情接口也要先清过期草稿，避免绕过列表接口直接打开过期草稿
    cleanup_expired_drafts()
    with _session() as db:
        row = db.scalar(
            select(Draft).where(Draft.id == draft_id, Draft.publisher_id == publisher_id)
        )
        return _to_draft(row) if row else None


def _latest_draft(db: Session, publisher_id: int) -> Draft | None:
    return db.scalar(
        select(Draft)
        .where(Draft.publisher_id == publisher_id)
        .order_by(Draft.updated_at.desc(), Draft.id.desc())
        .limit(1)
    )


def save_draft(publisher_id: int, payload: InvitationDraftIn) -> InvitationDraftOut:
    """保存“当前草稿”：存在则增量更新，不存在则新建。"""
    cleanup_expired_drafts()
    with _session() as db:
        row = _latest_draft(db, publisher_id)
        if row is None:
            row = Draft(publisher_id=publisher_id, created_at=utcnow(), updated_at=utcnow())
            db.add(row)
        _apply_draft_payload(row, payload)
        db.flush()
        return _to_draft(row)


def create_draft(publisher_id: int, payload: InvitationDraftIn) -> InvitationDraftOut:
    cleanup_expired_drafts()
    with _session() as db:
        row = Draft(publisher_id=publisher_id, created_at=utcnow(), updated_at=utcnow())
        db.add(row)
        _apply_draft_payload(row, payload)
        db.flush()
        return _to_draft(row)


def update_draft(
    publisher_id: int, draft_id: int, payload: InvitationDraftIn
) -> InvitationDraftOut | None:
    cleanup_expired_drafts()
    with _session() as db:
        row = db.scalar(
            select(Draft).where(Draft.id == draft_id, Draft.publisher_id == publisher_id)
        )
        if row is None:
            return None
        _apply_draft_payload(row, payload)
        db.flush()
        return _to_draft(row)


def get_draft(publisher_id: int) -> InvitationDraftOut | None:
    """查询用户最近一份草稿（兼容 Alpha 的单草稿接口）。"""
    cleanup_expired_drafts()
    with _session() as db:
        row = _latest_draft(db, publisher_id)
        return _to_draft(row) if row else None


def delete_draft(publisher_id: int, draft_id: int) -> bool:
    with _session() as db:
        result = db.execute(
            delete(Draft).where(Draft.id == draft_id, Draft.publisher_id == publisher_id)
        )
        return bool(result.rowcount)


def clear_draft(publisher_id: int) -> bool:
    """删除用户最近一份草稿，返回是否确实存在（幂等语义）。"""
    with _session() as db:
        row = _latest_draft(db, publisher_id)
        if row is None:
            return False
        db.delete(row)
        return True
