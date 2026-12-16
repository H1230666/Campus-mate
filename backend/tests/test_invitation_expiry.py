"""过期邀约自动结束测试（issue #32）。

覆盖三层：
- 定时任务一次扫描能把到期邀约置为已结束（幂等）；
- 到期后加入请求被拒绝（42006）；
- 广场列表/详情里的状态与活动时间一致，不会出现「过期还在招募」。
"""

import asyncio
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient

from app.core.exceptions import ErrorCode
from app.db import session_scope
from app.main import app
from app.models.invitation import Invitation
from app.services import invitation_expiry

client = TestClient(app)


def _insert_invitation(
    start_offset: timedelta, status: str = "recruiting", max_count: int = 3
) -> int:
    """直接落一条指定开始时间的邀约，用于构造「已到期」场景。"""
    now = datetime.now(UTC).replace(tzinfo=None)
    with session_scope() as session:
        row = Invitation(
            title="过期测试搭子",
            type="study",
            location="图书馆一楼",
            start_time=now + start_offset,
            current_count=1,
            max_count=max_count,
            status=status,
            publisher_id=9500,
            description="定时任务扫描用",
            created_at=now - timedelta(hours=2),
            updated_at=now - timedelta(hours=2),
        )
        session.add(row)
        session.flush()
        return row.id


def _status_of(invitation_id: int) -> str:
    with session_scope() as session:
        row = session.get(Invitation, invitation_id)
        assert row is not None
        return row.status


def test_sweep_marks_overdue_invitation_finished():
    invitation_id = _insert_invitation(timedelta(hours=-1))

    assert invitation_expiry.sweep_once() >= 1
    assert _status_of(invitation_id) == "finished"


def test_sweep_is_idempotent():
    _insert_invitation(timedelta(hours=-1))

    assert invitation_expiry.sweep_once() >= 1
    assert invitation_expiry.sweep_once() == 0


def test_sweep_leaves_future_invitation_untouched():
    invitation_id = _insert_invitation(timedelta(hours=3))

    invitation_expiry.sweep_once()

    assert _status_of(invitation_id) == "recruiting"


def test_overdue_full_invitation_is_finished_too():
    invitation_id = _insert_invitation(
        timedelta(minutes=-5), status="full", max_count=1
    )

    invitation_expiry.sweep_once()

    assert _status_of(invitation_id) == "finished"


def test_join_after_expiry_is_rejected():
    invitation_id = _insert_invitation(timedelta(hours=-1))
    invitation_expiry.sweep_once()

    response = client.post(
        f"/api/invitations/{invitation_id}/join", headers={"X-User-Id": "9002"}
    )

    assert response.status_code == 409
    assert response.json()["code"] == ErrorCode.INVITATION_FINISHED.value


def test_join_on_overdue_invitation_is_rejected_even_before_sweep():
    """定时任务还没跑到时，加入接口自己也要兜底过期（懒过期）。"""
    invitation_id = _insert_invitation(timedelta(minutes=-1))

    response = client.post(
        f"/api/invitations/{invitation_id}/join", headers={"X-User-Id": "9002"}
    )

    assert response.status_code == 409
    assert response.json()["code"] == ErrorCode.INVITATION_FINISHED.value
    assert _status_of(invitation_id) == "finished"


def test_detail_endpoint_reflects_expired_status():
    invitation_id = _insert_invitation(timedelta(minutes=-1))

    body = client.get(f"/api/invitations/{invitation_id}").json()

    assert body["status"] == "finished"


def test_square_list_excludes_finished_invitation():
    invitation_id = _insert_invitation(timedelta(hours=-1))

    body = client.get("/api/invitations", params={"page_size": 50}).json()

    ids = [item["id"] for item in body["list"]]
    assert invitation_id not in ids
    assert all(item["status"] in ("recruiting", "full") for item in body["list"])


def test_expiry_loop_runs_sweep_and_stops():
    """后台循环启动后至少扫一次，收到停止信号能正常退出。"""
    invitation_id = _insert_invitation(timedelta(hours=-1))

    async def scenario() -> None:
        stop = asyncio.Event()
        task = asyncio.create_task(invitation_expiry.run_expiry_loop(stop))
        await asyncio.sleep(0.3)
        stop.set()
        await asyncio.wait_for(task, timeout=5)
        assert task.done()

    asyncio.run(scenario())
    assert _status_of(invitation_id) == "finished"
