"""并发加入邀约回归测试（issue #45 / #29 / #48）。

用多线程模拟「同一瞬间一群人抢最后几个名额」，断言：
- 成功次数恰好等于剩余名额，不会超员；
- 数据库里 current_count 与参与者条数一致；
- 状态在满员的同一事务里置为 full。

注意：为了让多线程真正撞在一起，用 ``threading.Barrier`` 对齐起跑线，
并直接调用 service 层（跳过 HTTP，减少无关耗时）。
"""

import threading
from collections import Counter
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient

from app.core.exceptions import BusinessException, ErrorCode
from app.db import session_scope
from app.main import app
from app.models.invitation import Invitation, InvitationParticipant
from app.services import invitation_service

client = TestClient(app)

THREADS = 12


def _publish(max_count: int) -> int:
    response = client.post(
        "/api/invitations",
        json={
            "title": "并发抢名额搭子",
            "type": "sport",
            "location": "东区体育馆",
            "start_time": (datetime.now(UTC) + timedelta(days=1)).isoformat(),
            "max_count": max_count,
        },
        headers={"X-User-Id": "9001"},
    )
    assert response.status_code == 201
    return response.json()["id"]


def _run_concurrent_join(invitation_id: int, user_ids: list[int]) -> Counter:
    """并发加入，返回每种结果的计数：ok / 各业务错误码。"""
    barrier = threading.Barrier(len(user_ids))
    results: Counter = Counter()
    lock = threading.Lock()

    def worker(user_id: int) -> None:
        barrier.wait()
        try:
            invitation_service.join(invitation_id, user_id)
            outcome = "ok"
        except BusinessException as exc:
            outcome = exc.code.value
        except Exception as exc:  # noqa: BLE001 - 并发问题需要看到真实异常类型
            outcome = f"unexpected:{type(exc).__name__}"
        with lock:
            results[outcome] += 1

    threads = [threading.Thread(target=worker, args=(uid,)) for uid in user_ids]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)

    assert all(not thread.is_alive() for thread in threads), "并发线程超时未结束"
    return results


def _db_snapshot(invitation_id: int) -> tuple[int, str, int]:
    with session_scope() as session:
        row = session.get(Invitation, invitation_id)
        assert row is not None
        participant_count = (
            session.query(InvitationParticipant)
            .filter(InvitationParticipant.invitation_id == invitation_id)
            .count()
        )
        return row.current_count, row.status, participant_count


def test_concurrent_join_never_exceeds_capacity():
    # 上限 5，发布者占 1 个名额，只剩 4 个
    invitation_id = _publish(max_count=5)
    user_ids = [9100 + index for index in range(THREADS)]

    results = _run_concurrent_join(invitation_id, user_ids)

    current_count, status, participant_count = _db_snapshot(invitation_id)
    assert results["ok"] == 4, f"成功次数应等于剩余名额，实际结果：{dict(results)}"
    assert results[ErrorCode.INVITATION_FULL.value] == THREADS - 4
    assert current_count == 5
    assert status == "full"
    assert participant_count == 4


def test_concurrent_join_twice_by_same_user_only_counts_once():
    invitation_id = _publish(max_count=4)
    same_user = [9200] * THREADS

    results = _run_concurrent_join(invitation_id, same_user)

    current_count, _, participant_count = _db_snapshot(invitation_id)
    assert results["ok"] == 1
    assert results[ErrorCode.INVITATION_ALREADY_JOINED.value] == THREADS - 1
    assert current_count == 2
    assert participant_count == 1


def test_sequential_regression_after_concurrency_burst():
    """并发跑完后再走一遍常规路径，确认没有残留脏状态（issue #45）。"""
    invitation_id = _publish(max_count=3)
    _run_concurrent_join(invitation_id, [9300, 9301, 9302, 9303])

    current_count, status, _ = _db_snapshot(invitation_id)
    assert (current_count, status) == (3, "full")

    detail = client.get(f"/api/invitations/{invitation_id}").json()
    assert detail["current_count"] == 3
    assert detail["status"] == "full"

    extra = client.post(
        f"/api/invitations/{invitation_id}/join", headers={"X-User-Id": "9999"}
    )
    assert extra.status_code == 409
    assert extra.json()["code"] == ErrorCode.INVITATION_FULL.value
