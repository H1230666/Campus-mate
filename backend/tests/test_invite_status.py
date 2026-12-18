"""邀约报名：满员自动切换状态、人数上限控制、已结束拒绝加入。"""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.core.exceptions import ErrorCode
from app.db.session import SessionLocal
from app.main import app
from app.models.invitation import Invitation
from app.repositories import invitation_repo
from app.schemas.invitation import InvitationStatus

client = TestClient(app)


@pytest.fixture(autouse=True)
def clean_store():
    invitation_repo.reset_store()
    yield
    invitation_repo.reset_store()


def _publish(max_count: int, publisher_id: int = 9001) -> int:
    """发布一条指定人数上限的邀约，返回其 id。"""
    resp = client.post(
        "/api/invitations",
        json={
            "title": "图书馆自习搭子",
            "type": "study",
            "location": "图书馆三楼自习区",
            "start_time": (datetime.now(UTC) + timedelta(days=1)).isoformat(),
            "max_count": max_count,
        },
        headers={"X-User-Id": str(publisher_id)},
    )
    assert resp.status_code == 201
    return resp.json()["id"]


def test_join_auto_full_and_reject_extra():
    invitation_id = _publish(max_count=3)

    # 第 2 人加入：未达上限，仍为招募中
    resp1 = client.post(
        f"/api/invitations/{invitation_id}/join", headers={"X-User-Id": "9002"}
    )
    assert resp1.status_code == 200
    data1 = resp1.json()
    assert data1["current_count"] == 2
    assert data1["status"] == "recruiting"

    # 第 3 人加入：达到上限，自动置为已满
    resp2 = client.post(
        f"/api/invitations/{invitation_id}/join", headers={"X-User-Id": "9003"}
    )
    assert resp2.status_code == 200
    data2 = resp2.json()
    assert data2["current_count"] == 3
    assert data2["status"] == "full"

    # 第 4 人再加入：409 + 42002，人数不变
    resp3 = client.post(
        f"/api/invitations/{invitation_id}/join", headers={"X-User-Id": "9004"}
    )
    assert resp3.status_code == 409
    body = resp3.json()
    assert body["code"] == ErrorCode.INVITATION_FULL.value
    assert "名额已满" in body["msg"]

    detail = client.get(f"/api/invitations/{invitation_id}").json()
    assert detail["current_count"] == 3
    assert detail["status"] == "full"


def test_full_status_is_persisted():
    """满员状态写库，重新查询（相当于重启后）仍然为 full。"""
    invitation_id = _publish(max_count=2)
    resp = client.post(
        f"/api/invitations/{invitation_id}/join", headers={"X-User-Id": "9002"}
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "full"

    stored = invitation_repo.get_invitation(invitation_id)
    assert stored is not None
    assert stored.status == InvitationStatus.FULL


def test_publisher_cannot_join_own_invitation():
    """发布者已计入人数，重复加入返回 42003。"""
    invitation_id = _publish(max_count=4, publisher_id=9101)
    resp = client.post(
        f"/api/invitations/{invitation_id}/join", headers={"X-User-Id": "9101"}
    )
    assert resp.status_code == 409
    assert resp.json()["code"] == ErrorCode.ALREADY_JOINED.value


def test_finished_invitation_rejects_join():
    """已结束的邀约不允许加入（issue #90 的拦截前置条件）。"""
    invitation = invitation_repo.create_invitation(
        _create_payload(max_count=4), publisher_id=9201
    )
    with SessionLocal() as db:
        row = db.get(Invitation, invitation.id)
        assert row is not None
        row.status = InvitationStatus.FINISHED.value
        db.commit()

    resp = client.post(
        f"/api/invitations/{invitation.id}/join", headers={"X-User-Id": "9202"}
    )
    assert resp.status_code == 409
    body = resp.json()
    assert body["code"] == ErrorCode.INVITATION_FINISHED.value
    assert "已结束" in body["msg"]

    detail = client.get(f"/api/invitations/{invitation.id}").json()
    assert detail["current_count"] == 1
    assert detail["status"] == "finished"


def test_join_unknown_invitation_returns_404():
    resp = client.post("/api/invitations/999999/join", headers={"X-User-Id": "9002"})
    assert resp.status_code == 404
    assert resp.json()["code"] == ErrorCode.INVITATION_NOT_FOUND.value


def _create_payload(max_count: int):
    from app.schemas.invitation import InvitationCreate, InvitationType

    return InvitationCreate(
        title="图书馆自习搭子",
        type=InvitationType.STUDY,
        location="图书馆三楼自习区",
        start_time=datetime.now(UTC) + timedelta(days=1),
        max_count=max_count,
    )
