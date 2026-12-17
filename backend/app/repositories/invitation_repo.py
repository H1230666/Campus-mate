"""邀约 / 草稿数据访问层（SQLAlchemy 持久化）。

对外仍暴露模块级函数，路由与服务不需要感知 Session 细节；
后续若要换成 Repository 类或异步 ORM，只需保持函数签名不变。
"""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.seed import seed_demo_data
from app.db.session import SessionLocal, engine
from app.models.invitation import Draft, Invitation, utcnow
from app.schemas.invitation import (
    InvitationCreate,
    InvitationDraftIn,
    InvitationDraftOut,
    InvitationOut,
    InvitationStatus,
    InvitationType,
)

DRAFT_EXPIRE_DAYS = 14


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
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value


def _naive_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value.astimezone(UTC).replace(tzinfo=None)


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
    """重置存储（测试专用）：清空邀约与草稿，并恢复演示数据。"""
    _assert_isolated_test_database()
    with _session() as db:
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


def join_invitation(
    invitation_id: int, user_id: int
) -> tuple[InvitationOut | None, str | None]:
    """报名加入邀约；返回 ``(邀约, 错误消息)``。"""
    with _session() as db:
        row = db.scalar(
            select(Invitation).where(Invitation.id == invitation_id).with_for_update()
        )
        if row is None:
            return None, "invitation not found"
        if row.status == InvitationStatus.FULL.value or row.current_count >= row.max_count:
            return _to_out(row), "名额已满"

        row.current_count += 1
        if row.current_count >= row.max_count:
            row.status = InvitationStatus.FULL.value
        row.updated_at = utcnow()
        db.flush()
        return _to_out(row), None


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
