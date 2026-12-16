"""邀约加入 / 退出测试（issue #30 / #48）。

覆盖接口层行为：人数增减、参与者落库、满员后拒绝、重复加入、
退出后状态回收、已结束邀约不可操作，以及各类错误码。
"""

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient

from app.core.exceptions import ErrorCode
from app.main import app

client = TestClient(app)


def _publish(max_count: int = 3) -> int:
    response = client.post(
        "/api/invitations",
        json={
            "title": "加入退出测试搭子",
            "type": "food",
            "location": "二食堂一楼",
            "start_time": (datetime.now(UTC) + timedelta(days=1)).isoformat(),
            "max_count": max_count,
        },
        headers={"X-User-Id": "9001"},
    )
    assert response.status_code == 201
    return response.json()["id"]


def _join(invitation_id: int, user_id: str):
    return client.post(
        f"/api/invitations/{invitation_id}/join", headers={"X-User-Id": user_id}
    )


def _leave(invitation_id: int, user_id: str):
    return client.delete(
        f"/api/invitations/{invitation_id}/join", headers={"X-User-Id": user_id}
    )


def test_join_increases_count_and_records_participant():
    invitation_id = _publish(max_count=3)

    response = _join(invitation_id, "9002")

    assert response.status_code == 200
    body = response.json()
    assert body["current_count"] == 2
    assert body["status"] == "recruiting"

    participants = client.get(
        f"/api/invitations/{invitation_id}/participants", headers={"X-User-Id": "9002"}
    ).json()
    assert participants["count"] == 1
    assert participants["user_ids"] == [9002]
    assert participants["joined"] is True


def test_join_until_full_then_reject_extra_user():
    invitation_id = _publish(max_count=3)

    assert _join(invitation_id, "9002").json()["status"] == "recruiting"
    full = _join(invitation_id, "9003")
    assert full.status_code == 200
    assert full.json()["current_count"] == 3
    assert full.json()["status"] == "full"

    rejected = _join(invitation_id, "9004")
    assert rejected.status_code == 409
    assert rejected.json()["code"] == ErrorCode.INVITATION_FULL.value

    detail = client.get(f"/api/invitations/{invitation_id}").json()
    assert detail["current_count"] == 3
    assert detail["status"] == "full"


def test_join_twice_is_rejected_as_duplicate():
    invitation_id = _publish(max_count=4)
    assert _join(invitation_id, "9002").status_code == 200

    duplicate = _join(invitation_id, "9002")

    assert duplicate.status_code == 409
    assert duplicate.json()["code"] == ErrorCode.INVITATION_ALREADY_JOINED.value
    assert client.get(f"/api/invitations/{invitation_id}").json()["current_count"] == 2


def test_leave_decreases_count():
    invitation_id = _publish(max_count=4)
    _join(invitation_id, "9002")

    response = _leave(invitation_id, "9002")

    assert response.status_code == 200
    body = response.json()
    assert body["current_count"] == 1
    assert body["status"] == "recruiting"
    participants = client.get(
        f"/api/invitations/{invitation_id}/participants"
    ).json()
    assert participants["user_ids"] == []


def test_leave_from_full_invitation_restores_recruiting():
    invitation_id = _publish(max_count=2)
    assert _join(invitation_id, "9002").json()["status"] == "full"

    response = _leave(invitation_id, "9002")

    assert response.status_code == 200
    assert response.json()["current_count"] == 1
    assert response.json()["status"] == "recruiting"


def test_leave_without_joining_is_rejected():
    invitation_id = _publish()

    response = _leave(invitation_id, "9009")

    assert response.status_code == 400
    assert response.json()["code"] == ErrorCode.INVITATION_NOT_JOINED.value


def test_join_missing_invitation_returns_business_code():
    response = _join(999999, "9002")

    assert response.status_code == 404
    assert response.json()["code"] == ErrorCode.INVITATION_NOT_FOUND.value


def test_leave_missing_invitation_returns_business_code():
    response = _leave(999999, "9002")

    assert response.status_code == 404
    assert response.json()["code"] == ErrorCode.INVITATION_NOT_FOUND.value


def test_participants_of_missing_invitation_returns_business_code():
    response = client.get("/api/invitations/999999/participants")

    assert response.status_code == 404
    assert response.json()["code"] == ErrorCode.INVITATION_NOT_FOUND.value


def test_participants_anonymous_returns_null_joined():
    invitation_id = _publish()

    body = client.get(f"/api/invitations/{invitation_id}/participants").json()

    assert body["joined"] is None
    assert body["count"] == 0


def test_finished_invitation_rejects_join_and_leave():
    invitation_id = _publish(max_count=4)
    _join(invitation_id, "9002")
    finished = client.patch(
        f"/api/invitations/{invitation_id}/status",
        json={"status": "finished"},
        headers={"X-User-Id": "9001"},
    )
    assert finished.status_code == 200

    join_response = _join(invitation_id, "9003")
    assert join_response.status_code == 409
    assert join_response.json()["code"] == ErrorCode.INVITATION_FINISHED.value

    leave_response = _leave(invitation_id, "9002")
    assert leave_response.status_code == 409
    assert leave_response.json()["code"] == ErrorCode.INVITATION_FINISHED.value


def test_join_requires_login():
    invitation_id = _publish()

    response = client.post(f"/api/invitations/{invitation_id}/join")

    assert response.status_code == 401
    assert response.json()["code"] == ErrorCode.UNAUTHORIZED.value
