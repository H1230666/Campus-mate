"""加入 / 退出 / 参与者列表与登录态测试（issue #70，评审 #103）。"""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from jose import jwt

from app.core.exceptions import ErrorCode
from app.core.security import ALGORITHM, SECRET_KEY, create_access_token
from app.main import app
from app.repositories import invitation_repo

client = TestClient(app)


@pytest.fixture(autouse=True)
def clean_store():
    invitation_repo.reset_store()
    yield
    invitation_repo.reset_store()


def _token(user_id: int) -> str:
    return create_access_token(str(user_id), token_type="user_id")


def _bearer(user_id: int) -> dict[str, str]:
    return {"Authorization": f"Bearer {_token(user_id)}"}


def _expired_bearer(user_id: int) -> dict[str, str]:
    payload = {
        "sub": str(user_id),
        "type": "user_id",
        "exp": datetime.now(UTC) - timedelta(minutes=5),
    }
    token = jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)
    return {"Authorization": f"Bearer {token}"}


# ---------- 种子数据口径 ----------


@pytest.mark.parametrize("invitation_id", [1, 2, 3, 4, 5, 6, 7, 8])
def test_seed_participants_match_current_count(invitation_id: int):
    """种子数据必须自洽：participant_count == current_count - 1。"""
    detail = client.get(f"/api/invitations/{invitation_id}").json()
    assert detail["participant_count"] == len(detail["participants"])
    assert detail["current_count"] == detail["participant_count"] + 1


def test_seed_detail_exposes_participants_for_id_1():
    """评审提到的 id=1：人数 2/4 时必须有 1 条参与者记录。"""
    detail = client.get("/api/invitations/1").json()
    assert detail["current_count"] == 2
    assert detail["participant_count"] == 1
    assert detail["participants"][0]["user_id"] == 201


def test_participants_endpoint_excludes_publisher():
    detail = client.get("/api/invitations/1").json()
    participants = client.get("/api/invitations/1/participants").json()
    assert [item["user_id"] for item in participants] == [201]
    assert detail["publisher_id"] not in [item["user_id"] for item in participants]


def test_participants_of_unknown_invitation_returns_404():
    resp = client.get("/api/invitations/999999/participants")
    assert resp.status_code == 404
    assert resp.json()["code"] == ErrorCode.INVITATION_NOT_FOUND.value


# ---------- 加入 / 退出 ----------


def test_join_creates_participant_and_updates_count():
    resp = client.post("/api/invitations/1/join", headers={"X-User-Id": "9002"})
    assert resp.status_code == 200
    assert resp.json()["current_count"] == 3

    detail = client.get("/api/invitations/1").json()
    assert detail["participant_count"] == 2
    assert detail["current_count"] == detail["participant_count"] + 1
    assert 9002 in [item["user_id"] for item in detail["participants"]]


def test_duplicate_join_is_rejected():
    assert (
        client.post("/api/invitations/1/join", headers={"X-User-Id": "9002"}).status_code
        == 200
    )
    resp = client.post("/api/invitations/1/join", headers={"X-User-Id": "9002"})
    assert resp.status_code == 409
    assert resp.json()["code"] == ErrorCode.ALREADY_JOINED.value

    detail = client.get("/api/invitations/1").json()
    assert detail["current_count"] == 3


def test_leave_removes_participant_and_frees_a_seat():
    client.post("/api/invitations/1/join", headers={"X-User-Id": "9002"})

    resp = client.post("/api/invitations/1/leave", headers={"X-User-Id": "9002"})
    assert resp.status_code == 200
    assert resp.json()["current_count"] == 2
    assert resp.json()["status"] == "recruiting"

    detail = client.get("/api/invitations/1").json()
    assert detail["participant_count"] == 1
    assert 9002 not in [item["user_id"] for item in detail["participants"]]


def test_leave_full_invitation_returns_to_recruiting():
    """id=2 已满（4/4），参与者 204 退出后应回到招募中。"""
    resp = client.post("/api/invitations/2/leave", headers={"X-User-Id": "204"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["current_count"] == 3
    assert body["status"] == "recruiting"


def test_leave_without_joining_is_rejected():
    resp = client.post("/api/invitations/1/leave", headers={"X-User-Id": "9999"})
    assert resp.status_code == 400
    assert resp.json()["code"] == ErrorCode.NOT_JOINED.value


def test_publisher_cannot_leave_own_invitation():
    resp = client.post("/api/invitations/1/leave", headers={"X-User-Id": "101"})
    assert resp.status_code == 403
    assert resp.json()["code"] == ErrorCode.NOT_PUBLISHER.value


# ---------- 只带 token 的登录态（#109 / #111 兼容）----------


def test_join_and_view_with_token_only():
    """只有 token、没有 userId/X-User-Id 时也能加入并看到 joined。"""
    headers = _bearer(9501)

    resp = client.post("/api/invitations/1/join", headers=headers)
    assert resp.status_code == 200
    assert resp.json()["current_count"] == 3

    detail = client.get("/api/invitations/1", headers=headers).json()
    assert detail["joined"] is True
    assert 9501 in [item["user_id"] for item in detail["participants"]]


def test_anonymous_detail_is_not_joined():
    detail = client.get("/api/invitations/1").json()
    assert detail["joined"] is False


def test_leave_with_token_only():
    headers = _bearer(9502)
    assert client.post("/api/invitations/1/join", headers=headers).status_code == 200

    resp = client.post("/api/invitations/1/leave", headers=headers)
    assert resp.status_code == 200
    assert resp.json()["current_count"] == 2


def test_expired_token_is_rejected_with_challenge_header():
    resp = client.post(
        "/api/invitations/1/join", headers=_expired_bearer(9503)
    )
    assert resp.status_code == 401
    assert resp.headers.get("www-authenticate") == "Bearer"

    detail = client.get("/api/invitations/1").json()
    assert detail["current_count"] == 2


def test_token_without_user_id_header_works_for_publish():
    """发布接口同样复用 Bearer，证明写接口不再依赖 X-User-Id。"""
    resp = client.post(
        "/api/invitations",
        json={
            "title": "图书馆自习搭子",
            "type": "study",
            "location": "图书馆三楼自习区",
            "start_time": (datetime.now(UTC) + timedelta(days=1)).isoformat(),
            "max_count": 4,
        },
        headers=_bearer(9504),
    )
    assert resp.status_code == 201
    assert resp.json()["publisher_id"] == 9504
    assert resp.json()["current_count"] == 1
