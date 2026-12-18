"""广场只读查询：复用PR95数据层，稳定游标分页隔离翻页期间的新插入。"""

from datetime import UTC, datetime

from sqlalchemy import and_, func, or_, select

from app.db.base import Base
from app.db.session import SessionLocal
from app.models.invitation import Invitation
from app.schemas.invitation import InvitationOut, InvitationStatus, InvitationType


def as_out(row: Invitation) -> InvitationOut:
    def utc(value: datetime) -> datetime:
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)

    return InvitationOut(
        id=row.id,
        title=row.title,
        type=row.type,
        location=row.location,
        start_time=utc(row.start_time),
        current_count=row.current_count,
        max_count=row.max_count,
        status=row.status,
        publisher_id=row.publisher_id,
        description=row.description,
        created_at=utc(row.created_at),
    )


def query_page(
    page: int,
    page_size: int,
    inv_type: InvitationType | None,
    inv_status: InvitationStatus | None,
    start_from: datetime | None,
    start_to: datetime | None,
    cursor: dict | None,
    now: datetime,
) -> tuple[int, list[InvitationOut], bool, int]:
    """优先按(created_at,id)向后查询；保留旧page接口但前端不再用offset翻页。"""
    with SessionLocal() as db:
        watermark = (
            cursor["watermark"] if cursor else (db.scalar(select(func.max(Invitation.id))) or 0)
        )
        conditions = [
            Invitation.id <= watermark,
            Invitation.status.in_(["recruiting", "full"]),
            Invitation.start_time > now.replace(tzinfo=None),
        ]
        if inv_type is not None:
            conditions.append(Invitation.type == inv_type.value)
        if inv_status is not None:
            if inv_status == InvitationStatus.FULL:
                conditions.append(
                    or_(
                        Invitation.status == "full",
                        Invitation.current_count >= Invitation.max_count,
                    )
                )
            elif inv_status == InvitationStatus.RECRUITING:
                conditions.append(Invitation.status == "recruiting")
                conditions.append(Invitation.current_count < Invitation.max_count)
            else:
                return 0, [], False, watermark
        if start_from is not None:
            conditions.append(
                Invitation.start_time >= start_from.astimezone(UTC).replace(tzinfo=None)
            )
        if start_to is not None:
            conditions.append(
                Invitation.start_time <= start_to.astimezone(UTC).replace(tzinfo=None)
            )
        total = db.scalar(select(func.count()).select_from(Invitation).where(*conditions)) or 0
        query = select(Invitation).where(*conditions)
        if cursor:
            last_time = datetime.fromisoformat(cursor["last_time"]).replace(tzinfo=None)
            query = query.where(
                or_(
                    Invitation.created_at < last_time,
                    and_(Invitation.created_at == last_time, Invitation.id < cursor["last_id"]),
                )
            )
        else:
            query = query.offset((page - 1) * page_size)
        rows = db.scalars(
            query.order_by(Invitation.created_at.desc(), Invitation.id.desc()).limit(page_size + 1)
        ).all()
        return total, [as_out(row) for row in rows[:page_size]], len(rows) > page_size, watermark


def get_detail(invitation_id: int) -> dict | None:
    """详情允许未来状态机写入的finished/canceled，不反向修改持久化状态。"""
    with SessionLocal() as db:
        row = db.get(Invitation, invitation_id)
        if row is None:
            return None

        def utc(value: datetime) -> datetime:
            return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)

        # #103 注册参与者表后，在同一会话读取报名记录；旧版只有总人数，不能推断成员。
        members = Base.metadata.tables.get("invitation_participant")
        participants = []
        if members is not None:
            query = (
                select(members.c.user_id, members.c.created_at)
                .where(members.c.invitation_id == invitation_id)
                .order_by(members.c.created_at, members.c.id)
            )
            participants = [
                {"user_id": user_id, "joined_at": utc(created_at)}
                for user_id, created_at in db.execute(query)
            ]

        return {
            "participants": participants,
            "id": row.id,
            "title": row.title,
            "type": row.type,
            "location": row.location,
            "start_time": utc(row.start_time),
            "current_count": row.current_count,
            "max_count": row.max_count,
            "status": row.status,
            "publisher_id": row.publisher_id,
            "description": row.description,
            "created_at": utc(row.created_at),
        }
