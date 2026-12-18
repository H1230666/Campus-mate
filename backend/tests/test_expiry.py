"""过期邀约自动结束测试（issue #90）。"""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.core.exceptions import ErrorCode
from app.db.session import SessionLocal
from app.main import app
from app.models.invitation import Invitation
from app.repositories import invitation_repo
from app.schemas.invitation import InvitationCreate, InvitationStatus, InvitationType
from app.services.expiry_service import expire_due_invitations

client = TestClient(app)


@pytest.fixture(autouse=True)
def clean_store():
    invitation_repo.reset_store()
    yield
    invitation_repo.reset_store()


def _create(start_time: datetime, max_count: int = 4) -> int:
    payload = InvitationCreate(
        title="过期回归测试邀约",
        type=InvitationType.STUDY,
        location="图书馆三楼自习区",
        start_time=start_time,
        max_count=max_count,
    )
    return invitation_repo.create_invitation(payload, publisher_id=6101).id


def _force_past_start(invitation_id: int, minutes_ago: int = 30) -> None:
    """把活动时间改到过去，模拟“时间已到但定时任务还没扫到”。"""
    with SessionLocal() as db:
        row = db.get(Invitation, invitation_id)
        assert row is not None
        row.start_time = (
            datetime.now(UTC).replace(tzinfo=None) - timedelta(minutes=minutes_ago)
        )
        db.commit()


def test_expiry_sweep_finishes_due_invitation():
    invitation_id = _create(datetime.now(UTC) + timedelta(days=1))
    _force_past_start(invitation_id)

    updated = expire_due_invitations()
    assert updated >= 1

    stored = invitation_repo.get_invitation(invitation_id)
    assert stored is not None
    assert stored.status == InvitationStatus.FINISHED


def test_expiry_sweep_is_idempotent():
    invitation_id = _create(datetime.now(UTC) + timedelta(days=1))
    _force_past_start(invitation_id)

    assert expire_due_invitations() >= 1
    # 再扫一次不会重复更新已结束的邀约
    assert expire_due_invitations() == 0


def test_due_invitation_rejects_join_even_before_sweep():
    """定时任务没跑到时，报名入口也必须拦住（已到期 → 42006）。"""
    invitation_id = _create(datetime.now(UTC) + timedelta(days=1))
    _force_past_start(invitation_id)

    resp = client.post(
        f"/api/invitations/{invitation_id}/join", headers={"X-User-Id": "6102"}
    )
    assert resp.status_code == 409
    assert resp.json()["code"] == ErrorCode.INVITATION_FINISHED.value

    stored = invitation_repo.get_invitation(invitation_id)
    assert stored is not None
    assert stored.status == InvitationStatus.FINISHED
    assert stored.current_count == 1


def test_finished_invitation_disappears_from_plaza():
    invitation_id = _create(datetime.now(UTC) + timedelta(days=1))
    _force_past_start(invitation_id)

    resp = client.get("/api/invitations", params={"page_size": 50})
    assert resp.status_code == 200
    ids = [item["id"] for item in resp.json()["list"]]
    assert invitation_id not in ids

    detail = client.get(f"/api/invitations/{invitation_id}").json()
    assert detail["status"] == "finished"


def test_future_invitation_is_untouched():
    invitation_id = _create(datetime.now(UTC) + timedelta(days=2))
    expire_due_invitations()

    stored = invitation_repo.get_invitation(invitation_id)
    assert stored is not None
    assert stored.status == InvitationStatus.RECRUITING
