"""详情边界回归：非法ID、结束/取消/满员与只读状态。"""

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app.core.exceptions import ErrorCode
from app.core.security import create_access_token
from app.db.session import SessionLocal
from app.main import app
from app.models.invitation import Invitation, InvitationParticipant
from app.models.user import User

client = TestClient(app)


@pytest.mark.parametrize("raw_id", ["0", "-1", "2147483648", "NaN", "1.2", "1 OR 1=1"])
def test_detail_invalid_id_returns_422(raw_id):
    assert client.get("/api/invitations/" + raw_id).status_code == 422


def test_missing_detail_returns_404_with_message(dataset):
    response = client.get("/api/invitations/999999")
    assert response.status_code == 404 and response.json()["msg"] == "邀约不存在"
    assert response.json()["code"] == 42001


def test_public_detail_exposes_membership_without_requiring_login(dataset):
    detail = client.get("/api/invitations/1").json()
    assert detail["participants"] == []
    assert detail["participant_count"] == 0
    assert not detail["joined"] and detail["can_join"] and not detail["can_leave"]


def test_detail_recognizes_publisher_and_treats_disabled_viewer_as_anonymous(dataset):
    with SessionLocal() as db:
        publisher = User(username="square_owner", nickname="发布者", password_hash="unused")
        db.add(publisher)
        db.flush()
        db.get(Invitation, 1).publisher_id = publisher.id
        db.commit()
        try:
            token = create_access_token(str(publisher.id), token_type="user_id")
            headers = {"Authorization": f"Bearer {token}"}
            owner = client.get("/api/invitations/1", headers=headers).json()
            assert owner["joined"] and not owner["can_join"] and not owner["can_leave"]
            assert owner["participants"] == []
            assert client.post("/api/invitations/1/leave", headers=headers).status_code == 403
            publisher.is_active = False
            db.commit()
            assert not client.get("/api/invitations/1", headers=headers).json()["joined"]
        finally:
            db.delete(publisher)
            db.commit()


@pytest.mark.parametrize(
    "stored,expired,expected",
    [
        ("recruiting", False, "recruiting"),
        ("full", False, "full"),
        ("recruiting", True, "finished"),
        ("full", True, "finished"),
        ("finished", False, "finished"),
        ("canceled", False, "canceled"),
    ],
)
def test_detail_display_state_and_join_capability(dataset, stored, expired, expected):
    with SessionLocal() as db:
        item = db.get(Invitation, 1)
        item.status = stored
        item.start_time = dataset + timedelta(days=-1 if expired else 1)
        db.commit()
    data = client.get("/api/invitations/1").json()
    assert data["status"] == data["display_status"] == expected
    assert data["stored_status"] == stored
    assert data["can_join"] == (expected == "recruiting")
    with SessionLocal() as db:
        assert db.get(Invitation, 1).status == stored  # 只读展示不会改写队友状态机。


def test_unknown_stored_status_is_not_a_server_error(dataset):
    with SessionLocal() as db:
        db.get(Invitation, 1).status = "hidden"
        db.commit()
    assert client.get("/api/invitations/1").status_code == 404


@pytest.mark.parametrize(
    "stored,expired,can_leave,error",
    [
        ("recruiting", False, True, None),
        ("full", False, True, None),
        ("recruiting", True, False, ErrorCode.INVITATION_FINISHED),
        ("finished", False, False, ErrorCode.INVITATION_FINISHED),
        ("canceled", False, False, ErrorCode.ILLEGAL_TRANSITION),
        ("canceled", True, False, ErrorCode.ILLEGAL_TRANSITION),
    ],
)
def test_detail_and_leave_agree_for_members(dataset, stored, expired, can_leave, error):
    with SessionLocal() as db:
        member = User(username="square_member", nickname="成员", password_hash="unused")
        db.add(member)
        db.flush()
        row = db.get(Invitation, 1)
        row.status = stored
        row.start_time = dataset + timedelta(days=-1 if expired else 1)
        row.current_count = row.max_count if stored == "full" else 2
        before_count = row.current_count
        participation = InvitationParticipant(invitation_id=1, user_id=member.id)
        db.add(participation)
        db.commit()
        member_id, participation_id = member.id, participation.id
        token = create_access_token(str(member_id), token_type="user_id")
        headers = {"Authorization": f"Bearer {token}"}
        try:
            detail = client.get("/api/invitations/1", headers=headers).json()
            assert detail["joined"] and not detail["can_join"]
            assert detail["can_leave"] is can_leave
            if stored == "canceled":
                rejected_join = client.post("/api/invitations/1/join", headers=headers)
                assert rejected_join.status_code == 409
                assert rejected_join.json()["code"] == ErrorCode.ILLEGAL_TRANSITION.value
            response = client.post("/api/invitations/1/leave", headers=headers)
            if can_leave:
                assert response.status_code == 200
                assert response.json()["current_count"] == before_count - 1
            else:
                assert response.status_code == 409
                assert response.json()["code"] == error.value
                db.expire_all()
                assert db.get(Invitation, 1).status == stored
                assert db.get(Invitation, 1).current_count == before_count
                assert db.get(InvitationParticipant, participation_id) is not None
        finally:
            db.expire_all()
            remaining = db.get(InvitationParticipant, participation_id)
            if remaining is not None:
                db.delete(remaining)
            db.delete(member)
            db.commit()


def test_full_capacity_is_displayed_full_even_if_stored_status_is_stale(dataset):
    with SessionLocal() as db:
        row = db.get(Invitation, 1)
        row.current_count = row.max_count
        db.commit()
    data = client.get("/api/invitations/1").json()
    assert data["status"] == "full" and not data["can_join"]
    for status in ["recruiting", "full"]:
        listed = client.get("/api/invitations", params={"status": status}).json()["list"]
        assert all(item["display_status"] == status for item in listed)
        assert (1 in [item["id"] for item in listed]) == (status == "full")
