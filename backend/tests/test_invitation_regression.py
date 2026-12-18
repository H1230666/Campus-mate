"""邀约状态机 / 加入退出 / 异常场景端到端回归（issue #89）。

这些用例串起 D 组 8 个 issue 的主链路，确保后续改动不会把
“发布 → 报名 → 满员 → 退出 → 再报名 → 结束”这条闭环改坏。
"""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.core.exceptions import ErrorCode
from app.main import app
from app.repositories import invitation_repo

client = TestClient(app)

PUBLISHER = 8801


@pytest.fixture(autouse=True)
def clean_store():
    invitation_repo.reset_store()
    yield
    invitation_repo.reset_store()


def _publish(max_count: int) -> int:
    resp = client.post(
        "/api/invitations",
        json={
            "title": "端到端回归邀约",
            "type": "study",
            "location": "图书馆三楼自习区",
            "start_time": (datetime.now(UTC) + timedelta(days=1)).isoformat(),
            "max_count": max_count,
        },
        headers={"X-User-Id": str(PUBLISHER)},
    )
    assert resp.status_code == 201
    return resp.json()["id"]


def _join(invitation_id: int, user_id: int):
    return client.post(
        f"/api/invitations/{invitation_id}/join", headers={"X-User-Id": str(user_id)}
    )


def _leave(invitation_id: int, user_id: int):
    return client.post(
        f"/api/invitations/{invitation_id}/leave", headers={"X-User-Id": str(user_id)}
    )


def test_full_lifecycle_publish_join_full_leave_rejoin():
    invitation_id = _publish(max_count=3)

    assert _join(invitation_id, 8802).status_code == 200
    full_resp = _join(invitation_id, 8803)
    assert full_resp.status_code == 200
    assert full_resp.json()["status"] == "full"

    overflow = _join(invitation_id, 8804)
    assert overflow.status_code == 409
    assert overflow.json()["code"] == ErrorCode.INVITATION_FULL.value

    leave_resp = _leave(invitation_id, 8803)
    assert leave_resp.status_code == 200
    assert leave_resp.json()["current_count"] == 2
    assert leave_resp.json()["status"] == "recruiting"

    rejoin = _join(invitation_id, 8804)
    assert rejoin.status_code == 200
    assert rejoin.json()["current_count"] == 3
    assert rejoin.json()["status"] == "full"

    detail = client.get(f"/api/invitations/{invitation_id}").json()
    assert detail["current_count"] == 3
    assert detail["participant_count"] == 2
    assert detail["current_count"] == detail["participant_count"] + 1
    assert {item["user_id"] for item in detail["participants"]} == {8802, 8804}


def test_finish_blocks_join_and_is_terminal():
    invitation_id = _publish(max_count=4)

    resp = client.patch(
        f"/api/invitations/{invitation_id}/status",
        json={"status": "finished"},
        headers={"X-User-Id": str(PUBLISHER)},
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "finished"

    blocked = _join(invitation_id, 8805)
    assert blocked.status_code == 409
    assert blocked.json()["code"] == ErrorCode.INVITATION_FINISHED.value

    reopen = client.patch(
        f"/api/invitations/{invitation_id}/status",
        json={"status": "recruiting"},
        headers={"X-User-Id": str(PUBLISHER)},
    )
    assert reopen.status_code == 409
    assert reopen.json()["code"] == ErrorCode.ILLEGAL_TRANSITION.value


def test_error_envelope_is_consistent():
    """404 / 422 / 409 都必须返回 {code,msg,data}，且不泄露堆栈。"""
    cases = [
        client.get("/api/invitations/999999"),
        client.post("/api/invitations", json={}, headers={"X-User-Id": str(PUBLISHER)}),
        client.post("/api/invitations/999999/join", headers={"X-User-Id": "8806"}),
    ]

    for resp in cases:
        body = resp.json()
        assert set(body) == {"code", "msg", "data"}
        assert body["code"] != 0
        assert isinstance(body["msg"], str) and body["msg"]
        assert "Traceback" not in resp.text


def test_unfilled_invitation_cannot_be_marked_full_end_to_end():
    invitation_id = _publish(max_count=4)
    _join(invitation_id, 8807)

    resp = client.patch(
        f"/api/invitations/{invitation_id}/status",
        json={"status": "full"},
        headers={"X-User-Id": str(PUBLISHER)},
    )
    assert resp.status_code == 409
    assert resp.json()["code"] == ErrorCode.ILLEGAL_TRANSITION.value

    detail = client.get(f"/api/invitations/{invitation_id}").json()
    assert detail["current_count"] == 2
    assert detail["status"] == "recruiting"


def test_participant_count_stays_consistent_through_churn():
    invitation_id = _publish(max_count=5)

    for user_id in (8810, 8811, 8812):
        assert _join(invitation_id, user_id).status_code == 200
    assert _leave(invitation_id, 8811).status_code == 200
    assert _join(invitation_id, 8813).status_code == 200

    detail = client.get(f"/api/invitations/{invitation_id}").json()
    participants = client.get(f"/api/invitations/{invitation_id}/participants").json()

    assert detail["current_count"] == len(participants) + 1
    assert detail["participant_count"] == len(participants)
    assert {item["user_id"] for item in participants} == {8810, 8812, 8813}
    assert detail["publisher_id"] not in {item["user_id"] for item in participants}
