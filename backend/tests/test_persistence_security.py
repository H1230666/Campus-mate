"""持久化、幂等与安全校验回归（#61 / #62 / #64 / #79 / #81）。"""

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.db.session import SessionLocal
from app.main import app
from app.models.invitation import Invitation

client = TestClient(app)

HEADERS = {"X-User-Id": "9101"}


def future_time(days: int = 1) -> str:
    return (datetime.now(UTC) + timedelta(days=days)).isoformat()


def make_payload(**overrides):
    payload = {
        "title": "周末羽毛球搭子",
        "type": "sport",
        "location": "东区体育馆",
        "start_time": future_time(),
        "max_count": 4,
        "description": "水平不限，主要想活动一下。",
    }
    payload.update(overrides)
    return payload


def count_invitations() -> int:
    with SessionLocal() as db:
        return db.scalar(select(func.count()).select_from(Invitation)) or 0


def test_invitation_is_persisted_in_database():
    response = client.post("/api/invitations", json=make_payload(), headers=HEADERS)
    assert response.status_code == 201
    invitation_id = response.json()["id"]

    # 新开一个 Session 查询，等价于服务重启后重新读库
    with SessionLocal() as db:
        row = db.get(Invitation, invitation_id)
        assert row is not None
        assert row.title == "周末羽毛球搭子"
        assert row.status == "recruiting"
        assert row.current_count == 1

    detail = client.get(f"/api/invitations/{invitation_id}")
    assert detail.status_code == 200
    assert detail.json()["id"] == invitation_id


def test_same_client_request_id_creates_only_one_invitation():
    payload = make_payload(client_request_id="req_idempotent_0001")
    first = client.post("/api/invitations", json=payload, headers=HEADERS)
    second = client.post("/api/invitations", json=payload, headers=HEADERS)

    assert first.status_code == 201
    assert second.status_code == 201
    assert first.json()["id"] == second.json()["id"]

    with SessionLocal() as db:
        total = db.scalar(
            select(func.count())
            .select_from(Invitation)
            .where(Invitation.client_request_id == "req_idempotent_0001")
        )
    assert total == 1
    assert count_invitations() == 9  # 8 条种子 + 1 条新增


def test_xss_payload_is_escaped_before_storage():
    response = client.post(
        "/api/invitations",
        json=make_payload(
            title="<script>alert(1)</script>",
            description="<img src=x onerror=alert(1)>",
        ),
        headers=HEADERS,
    )
    assert response.status_code == 201
    data = response.json()
    assert data["title"] == "&lt;script&gt;alert(1)&lt;/script&gt;"
    assert data["description"] == "&lt;img src=x onerror=alert(1)&gt;"
    assert "<script>" not in data["title"]


def test_control_characters_are_rejected():
    response = client.post(
        "/api/invitations",
        json=make_payload(title="周末\u0001羽毛球"),
        headers=HEADERS,
    )
    assert response.status_code == 422
    fields = {tuple(item["loc"]) for item in response.json()["data"]}
    assert ("body", "title") in fields


def test_max_count_must_be_integer_not_string():
    response = client.post(
        "/api/invitations",
        json=make_payload(max_count="4"),
        headers=HEADERS,
    )
    assert response.status_code == 422
    fields = {tuple(item["loc"]) for item in response.json()["data"]}
    assert ("body", "max_count") in fields


def test_max_count_out_of_range_rejected():
    response = client.post(
        "/api/invitations", json=make_payload(max_count=21), headers=HEADERS
    )
    assert response.status_code == 422


def test_invalid_client_request_id_rejected():
    response = client.post(
        "/api/invitations",
        json=make_payload(client_request_id="含中文的非法 id"),
        headers=HEADERS,
    )
    assert response.status_code == 422


def test_idempotent_replay_does_not_delete_draft_created_later():
    """幂等重放不能清掉首次发布之后新建的草稿。"""
    payload = make_payload(client_request_id="req_replay_0001")
    first = client.post("/api/invitations", json=payload, headers=HEADERS)
    assert first.status_code == 201

    draft = client.post(
        "/api/invitations/drafts",
        json={"title": "后来新建的草稿"},
        headers=HEADERS,
    )
    assert draft.status_code == 201
    draft_id = draft.json()["id"]

    replay = client.post("/api/invitations", json=payload, headers=HEADERS)
    assert replay.status_code == 201
    assert replay.json()["id"] == first.json()["id"]

    remaining = client.get("/api/invitations/drafts", headers=HEADERS).json()
    assert [item["id"] for item in remaining] == [draft_id]
