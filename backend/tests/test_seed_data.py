"""种子演示数据回归（C 评审 #95）。"""

from datetime import UTC, datetime

from sqlalchemy import select

from app.db.session import SessionLocal
from app.models.invitation import Invitation


def test_seed_has_future_recruiting_and_expired_cases():
    now = datetime.now(UTC).replace(tzinfo=None)
    with SessionLocal() as db:
        rows = db.scalars(select(Invitation).order_by(Invitation.id)).all()

    assert len(rows) == 8
    assert all(row.created_at <= now for row in rows), "创建时间必须是历史时间"
    assert any(
        row.status == "recruiting" and row.start_time > now for row in rows
    ), "至少保留一条未来可报名的 recruiting 邀约"
    assert any(
        row.status == "full" and row.start_time > now for row in rows
    ), "full 邀约也应有未来场次"
    assert any(row.start_time < now for row in rows), "保留少量明确的过期案例"
