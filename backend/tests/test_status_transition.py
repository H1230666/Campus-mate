"""邀约状态流转边界测试（issue #88）。

覆盖评审要求的反例：

- 报名未满（2/4）手动改成 ``full`` 必须被拒绝，且数据不变；
- 人已满（4/4）改回 ``recruiting`` 必须被拒绝，且数据不变；
- 非发布者、非法枚举值、已结束终态都不能改状态。
"""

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

PUBLISHER = 7001


@pytest.fixture(autouse=True)
def clean_store():
    invitation_repo.reset_store()
    yield
    invitation_repo.reset_store()


def _publish(max_count: int, publisher_id: int = PUBLISHER) -> int:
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


def _join(invitation_id: int, user_id: int) -> None:
    resp = client.post(
        f"/api/invitations/{invitation_id}/join", headers={"X-User-Id": str(user_id)}
    )
    assert resp.status_code == 200, resp.text


def _patch_status(invitation_id: int, target: str, user_id: int = PUBLISHER):
    return client.patch(
        f"/api/invitations/{invitation_id}/status",
        json={"status": target},
        headers={"X-User-Id": str(user_id)},
    )


def test_publisher_can_finish_invitation():
    invitation_id = _publish(max_count=4)

    resp = _patch_status(invitation_id, "finished")
    assert resp.status_code == 200
    assert resp.json()["status"] == "finished"

    stored = invitation_repo.get_invitation(invitation_id)
    assert stored is not None
    assert stored.status == InvitationStatus.FINISHED

    # 已结束后不能加入
    join_resp = client.post(
        f"/api/invitations/{invitation_id}/join", headers={"X-User-Id": "7002"}
    )
    assert join_resp.status_code == 409
    assert join_resp.json()["code"] == ErrorCode.INVITATION_FINISHED.value


def test_only_publisher_can_change_status():
    invitation_id = _publish(max_count=4)

    resp = _patch_status(invitation_id, "finished", user_id=7999)
    assert resp.status_code == 403
    assert resp.json()["code"] == ErrorCode.NOT_PUBLISHER.value

    stored = invitation_repo.get_invitation(invitation_id)
    assert stored is not None
    assert stored.status == InvitationStatus.RECRUITING


def test_unfilled_invitation_cannot_be_marked_full():
    """2/4 时手动置 full：拒绝且人数、状态都不变（评审 #102 的关注点）。"""
    invitation_id = _publish(max_count=4)
    _join(invitation_id, 7002)

    resp = _patch_status(invitation_id, "full")
    assert resp.status_code == 409
    body = resp.json()
    assert body["code"] == ErrorCode.ILLEGAL_TRANSITION.value
    assert body["data"]["current_count"] == 2
    assert body["data"]["max_count"] == 4

    stored = invitation_repo.get_invitation(invitation_id)
    assert stored is not None
    assert stored.current_count == 2
    assert stored.status == InvitationStatus.RECRUITING


def test_full_invitation_cannot_go_back_to_recruiting():
    """人满（4/4）改回 recruiting：拒绝且数据不变。"""
    invitation_id = _publish(max_count=4)
    for user_id in (7002, 7003, 7004):
        _join(invitation_id, user_id)

    before = invitation_repo.get_invitation(invitation_id)
    assert before is not None
    assert before.status == InvitationStatus.FULL

    resp = _patch_status(invitation_id, "recruiting")
    assert resp.status_code == 409
    assert resp.json()["code"] == ErrorCode.ILLEGAL_TRANSITION.value

    after = invitation_repo.get_invitation(invitation_id)
    assert after is not None
    assert after.status == InvitationStatus.FULL
    assert after.current_count == 4


def test_finished_invitation_is_terminal():
    invitation_id = _publish(max_count=4)
    assert _patch_status(invitation_id, "finished").status_code == 200

    resp = _patch_status(invitation_id, "recruiting")
    assert resp.status_code == 409
    assert resp.json()["code"] == ErrorCode.ILLEGAL_TRANSITION.value

    stored = invitation_repo.get_invitation(invitation_id)
    assert stored is not None
    assert stored.status == InvitationStatus.FINISHED


def test_canceled_invitation_is_readable_and_cannot_be_reopened_or_expired():
    invitation_id = _publish(max_count=4)
    active_start = invitation_repo.get_invitation(invitation_id).start_time
    with SessionLocal() as db:
        db.get(Invitation, invitation_id).status = InvitationStatus.CANCELED.value
        db.commit()

    for status in ("recruiting", "full", "finished", "canceled"):
        response = _patch_status(invitation_id, status)
        assert response.status_code == 409
        assert response.json()["code"] == ErrorCode.ILLEGAL_TRANSITION.value
        assert response.json()["data"] == {"from": "canceled", "to": status}

    invitation_repo.expire_due_invitations(now=active_start + timedelta(hours=1))
    stored = invitation_repo.get_invitation(invitation_id)
    assert stored.status == InvitationStatus.CANCELED
    assert stored.current_count == 1
    detail = client.get(f"/api/invitations/{invitation_id}").json()
    assert detail["display_status"] == "canceled"
    assert all(item["id"] != invitation_id for item in client.get("/api/invitations").json()["list"])


def test_status_endpoint_does_not_create_canceled_records():
    invitation_id = _publish(max_count=4)
    response = _patch_status(invitation_id, "canceled")
    assert response.status_code == 409
    assert response.json()["code"] == ErrorCode.ILLEGAL_TRANSITION.value
    assert invitation_repo.get_invitation(invitation_id).status == InvitationStatus.RECRUITING


def test_invalid_target_status_is_rejected_by_schema():
    invitation_id = _publish(max_count=4)

    resp = _patch_status(invitation_id, "archived")
    assert resp.status_code == 422
    assert resp.json()["code"] == ErrorCode.PARAM_VALIDATE_ERROR.value

    stored = invitation_repo.get_invitation(invitation_id)
    assert stored is not None
    assert stored.status == InvitationStatus.RECRUITING


def test_change_status_of_unknown_invitation_returns_404():
    resp = _patch_status(999999, "finished")
    assert resp.status_code == 404
    assert resp.json()["code"] == ErrorCode.INVITATION_NOT_FOUND.value
