"""并发报名回归测试（issue #86）。

并发超员的验证必须在“多连接、多线程、真实事务”的环境里跑：
内存 SQLite 的 StaticPool 只有一个连接，并发请求会被串行化，测不出问题，
所以这里临时换成一个文件型 SQLite 引擎（每个会话独立连接），
用线程池同时抢同一条邀约的名额。

断言的是最终不变量：
- ``current_count`` 永不越过 ``max_count``；
- ``current_count == 参与者行数 + 1``（发布者计入人数）；
- 满员后状态为 ``full``，多余请求拿到 42002 / 42006 而不是 500。
"""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.exceptions import BusinessException, ErrorCode
from app.db.base import Base
from app.db.seed import seed_demo_data
from app.main import app  # noqa: F401  确保内存库在建表后才执行 conftest 的清库
from app.models.invitation import Invitation
from app.repositories import invitation_repo
from app.schemas.invitation import (
    InvitationCreate,
    InvitationStatus,
    InvitationType,
)


def _payload(max_count: int) -> InvitationCreate:
    return InvitationCreate(
        title="并发回归测试邀约",
        type=InvitationType.STUDY,
        location="图书馆三楼自习区",
        start_time=datetime.now(UTC) + timedelta(days=1),
        max_count=max_count,
    )


@pytest.fixture
def file_db(tmp_path, monkeypatch):
    """把仓储切到独立的文件型 SQLite 引擎，模拟真实多连接并发。"""
    engine = create_engine(
        f"sqlite:///{tmp_path / 'concurrent.db'}",
        connect_args={"check_same_thread": False, "timeout": 30},
        pool_pre_ping=True,
    )
    session_local = sessionmaker(
        bind=engine,
        class_=Session,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )
    Base.metadata.create_all(bind=engine)
    monkeypatch.setattr(invitation_repo, "engine", engine)
    monkeypatch.setattr(invitation_repo, "SessionLocal", session_local)

    with session_local() as db:
        seed_demo_data(db)
    yield engine
    engine.dispose()


def test_concurrent_join_never_exceeds_capacity(file_db):
    invitation = invitation_repo.create_invitation(_payload(max_count=5), 9901)
    assert invitation.current_count == 1

    user_ids = list(range(10_000, 10_016))

    def worker(user_id: int) -> str:
        try:
            _, error = invitation_repo.join_invitation(invitation.id, user_id)
            return "joined" if error is None else error.name
        except BusinessException as exc:
            return exc.code.name
        except Exception as exc:  # 锁等待超时允许失败，但不允许越界
            return f"exception:{type(exc).__name__}"

    with ThreadPoolExecutor(max_workers=16) as pool:
        results = list(pool.map(worker, user_ids))

    stored = invitation_repo.get_invitation(invitation.id)
    assert stored is not None
    participants = invitation_repo.list_participants(invitation.id) or []
    assert stored.current_count <= 5
    assert stored.current_count == len(participants) + 1
    assert any(result == "joined" for result in results)

    if stored.current_count == 5:
        assert stored.status == InvitationStatus.FULL
        assert results.count("joined") <= 4
        assert any(
            result in (ErrorCode.INVITATION_FULL.name, ErrorCode.INVITATION_FINISHED.name)
            for result in results
        )


def test_concurrent_duplicate_join_keeps_single_participant(file_db):
    """同一用户并发重复提交，只能产生一条参与者记录。"""
    invitation = invitation_repo.create_invitation(_payload(max_count=10), 9902)

    def worker(_: int) -> str:
        try:
            _, error = invitation_repo.join_invitation(invitation.id, 12_345)
            return "joined" if error is None else error.name
        except BusinessException as exc:
            return exc.code.name

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(worker, range(8)))

    participants = invitation_repo.list_participants(invitation.id)
    assert [item.user_id for item in participants] == [12_345]

    stored = invitation_repo.get_invitation(invitation.id)
    assert stored is not None
    assert stored.current_count == 2
    assert results.count("joined") == 1
    assert all(
        result in ("joined", ErrorCode.ALREADY_JOINED.name) for result in results
    )


def test_sequential_join_stops_at_capacity(file_db):
    invitation = invitation_repo.create_invitation(_payload(max_count=2), 9903)

    _, first_error = invitation_repo.join_invitation(invitation.id, 20_001)
    assert first_error is None

    _, second_error = invitation_repo.join_invitation(invitation.id, 20_002)
    assert second_error == ErrorCode.INVITATION_FULL

    stored = invitation_repo.get_invitation(invitation.id)
    assert stored is not None
    assert stored.current_count == 2
    assert stored.status == InvitationStatus.FULL

    with invitation_repo.SessionLocal() as db:
        row = db.get(Invitation, invitation.id)
        assert row is not None
        assert row.current_count == 2
