"""邀约状态机测试（issue #47 / #48 / #88）。

覆盖：
- 合法流转矩阵（单元级）
- 非法流转被拒绝且数据库记录不变（接口级）
- 非发布者不能改状态
- 状态改动确实落库，进程内没有再存一份「影子状态」
"""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.core.exceptions import BusinessException, ErrorCode
from app.db import session_scope
from app.main import app
from app.models.invitation import Invitation
from app.schemas.invitation import InvitationStatus
from app.services.invitation_state import assert_transition, can_transition

client = TestClient(app)


def _publish(max_count: int = 4) -> int:
    """以 9001 身份发布一条邀约，返回 id。"""
    response = client.post(
        "/api/invitations",
        json={
            "title": "状态机测试搭子",
            "type": "study",
            "location": "图书馆四楼",
            "start_time": (datetime.now(UTC) + timedelta(days=1)).isoformat(),
            "max_count": max_count,
        },
        headers={"X-User-Id": "9001"},
    )
    assert response.status_code == 201
    return response.json()["id"]


def _db_status(invitation_id: int) -> str:
    """直接读数据库，确认状态真的落盘而不是只改了内存对象。"""
    with session_scope() as session:
        row = session.get(Invitation, invitation_id)
        assert row is not None
        return row.status


def _patch_status(invitation_id: int, target: str, user_id: str = "9001"):
    return client.patch(
        f"/api/invitations/{invitation_id}/status",
        json={"status": target},
        headers={"X-User-Id": user_id},
    )


@pytest.mark.parametrize(
    ("current", "target", "expected"),
    [
        (InvitationStatus.RECRUITING, InvitationStatus.FULL, True),
        (InvitationStatus.RECRUITING, InvitationStatus.FINISHED, True),
        (InvitationStatus.RECRUITING, InvitationStatus.RECRUITING, True),
        (InvitationStatus.FULL, InvitationStatus.RECRUITING, True),
        (InvitationStatus.FULL, InvitationStatus.FINISHED, True),
        (InvitationStatus.FINISHED, InvitationStatus.RECRUITING, False),
        (InvitationStatus.FINISHED, InvitationStatus.FULL, False),
    ],
)
def test_transition_matrix(current, target, expected):
    assert can_transition(current, target) is expected


def test_illegal_transition_raises_business_exception():
    with pytest.raises(BusinessException) as excinfo:
        assert_transition(InvitationStatus.FINISHED, InvitationStatus.RECRUITING)

    assert excinfo.value.code is ErrorCode.INVITATION_ILLEGAL_TRANSITION
    assert excinfo.value.status_code == 409
    assert "非法状态流转" in excinfo.value.msg


def test_publisher_can_finish_invitation_and_status_is_persisted():
    invitation_id = _publish()

    response = _patch_status(invitation_id, "finished")

    assert response.status_code == 200
    assert response.json()["status"] == "finished"
    assert _db_status(invitation_id) == "finished"


def test_illegal_transition_is_rejected_and_record_unchanged():
    invitation_id = _publish()
    assert _patch_status(invitation_id, "finished").status_code == 200

    # 已结束还想改回招募中：必须拒绝
    response = _patch_status(invitation_id, "recruiting")

    assert response.status_code == 409
    body = response.json()
    assert body["code"] == ErrorCode.INVITATION_ILLEGAL_TRANSITION.value
    assert body["data"] is None
    assert _db_status(invitation_id) == "finished"


def test_non_publisher_cannot_change_status():
    invitation_id = _publish()

    response = _patch_status(invitation_id, "finished", user_id="9002")

    assert response.status_code == 403
    assert response.json()["code"] == ErrorCode.INVITATION_FORBIDDEN.value
    assert _db_status(invitation_id) == "recruiting"


def test_status_change_requires_login():
    invitation_id = _publish()

    response = client.patch(
        f"/api/invitations/{invitation_id}/status", json={"status": "finished"}
    )

    assert response.status_code == 401
    assert response.json()["code"] == ErrorCode.UNAUTHORIZED.value


def test_status_change_on_missing_invitation_returns_business_code():
    response = _patch_status(999999, "finished")

    assert response.status_code == 404
    assert response.json()["code"] == ErrorCode.INVITATION_NOT_FOUND.value
