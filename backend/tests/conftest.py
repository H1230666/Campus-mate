"""pytest 全局配置：在任何 app 模块导入前切换到内存 SQLite。

这样测试不会读写开发库，也不会依赖 MySQL 服务。
必须直接赋值，避免继承终端的 DATABASE_URL，导致应用初始化时写入外部库。
MySQL 验收由独立脚本显式执行。
"""

import os
import secrets
from datetime import UTC, datetime, timedelta

os.environ["APP_ENV"] = "test"
os.environ["DATABASE_URL"] = "sqlite://"
os.environ["AUTH_SECRET"] = secrets.token_urlsafe(48)

import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def reset_database():
    """每个用例前恢复种子数据并清空草稿，避免用例互相污染。"""
    from app.repositories import invitation_repo

    invitation_repo.reset_store()
    yield


from sqlalchemy import delete  # noqa: E402

from app.db.base import Base  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.models.invitation import Invitation  # noqa: E402


@pytest.fixture
def dataset():
    """完全受控的数据，不依赖演示种子的过期时间。"""
    now = datetime.now(UTC).replace(tzinfo=None, microsecond=0)
    with SessionLocal() as db:
        # #103 的种子成员使用同一组邀约 ID，替换数据前一并清理。
        members = Base.metadata.tables.get("invitation_participant")
        if members is not None:
            db.execute(delete(members))
        db.execute(delete(Invitation))
        for i in range(1, 13):
            db.add(
                Invitation(
                    id=i,
                    title=f"广场回归邀约{i:02d}",
                    type="study" if i % 2 else "sport",
                    location="图书馆三楼",
                    start_time=now + timedelta(days=i),
                    current_count=3 if i % 3 == 0 else 1,
                    max_count=3,
                    status="full" if i % 3 == 0 else "recruiting",
                    publisher_id=100 + i,
                    description="数据库查询回归",
                    created_at=now - timedelta(hours=i // 3),
                    updated_at=now,
                )
            )
        db.commit()
    return now
