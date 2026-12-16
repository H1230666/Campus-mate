"""草稿完整生命周期：列表、更新、删除、越权与过期清理（#23 / #37 / #40）。"""

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.db.session import SessionLocal
from app.main import app
from app.models.invitation import Draft

client = TestClient(app)

USER_B = {"X-User-Id": "9201"}
USER_C = {"X-User-Id": "9202"}


def future_time(days: int = 1) -> str:
    return (datetime.now(UTC) + timedelta(days=days)).isoformat()


def create_draft(payload=None, headers=None):
    return client.post(
        "/api/invitations/drafts",
        json=payload or {"title": "周五晚上剧本杀"},
        headers=headers or USER_B,
    )


def test_draft_list_create_update_delete():
    created = create_draft()
    assert created.status_code == 201
    draft_id = created.json()["id"]

    listed = client.get("/api/invitations/drafts", headers=USER_B)
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()] == [draft_id]

    updated = client.put(
        f"/api/invitations/drafts/{draft_id}",
        json={"location": "北门剧本杀店", "max_count": 6},
        headers=USER_B,
    )
    assert updated.status_code == 200
    assert updated.json()["title"] == "周五晚上剧本杀"
    assert updated.json()["location"] == "北门剧本杀店"
    assert updated.json()["max_count"] == 6

    deleted = client.delete(f"/api/invitations/drafts/{draft_id}", headers=USER_B)
    assert deleted.status_code == 204
    assert client.get("/api/invitations/drafts", headers=USER_B).json() == []


def test_save_current_draft_keeps_single_latest():
    client.put("/api/invitations/draft", json={"title": "第一版"}, headers=USER_B)
    client.put("/api/invitations/draft", json={"location": "图书馆"}, headers=USER_B)

    current = client.get("/api/invitations/draft", headers=USER_B).json()
    assert current["title"] == "第一版"
    assert current["location"] == "图书馆"
    assert len(client.get("/api/invitations/drafts", headers=USER_B).json()) == 1


def test_cannot_read_or_delete_others_draft():
    draft_id = create_draft(headers=USER_B).json()["id"]

    assert client.get(f"/api/invitations/drafts/{draft_id}", headers=USER_C).status_code == 404
    assert client.delete(f"/api/invitations/drafts/{draft_id}", headers=USER_C).status_code == 404

    assert client.get(f"/api/invitations/drafts/{draft_id}", headers=USER_B).status_code == 200


def test_draft_is_not_visible_in_square():
    title = "只存在草稿箱里的邀约"
    create_draft({"title": title})
    titles = [item["title"] for item in client.get("/api/invitations", params={"page_size": 50}).json()["list"]]
    assert title not in titles


def test_expired_draft_is_cleaned():
    draft_id = create_draft().json()["id"]
    with SessionLocal() as db:
        row = db.get(Draft, draft_id)
        assert row is not None
        row.updated_at = datetime.now(UTC).replace(tzinfo=None) - timedelta(days=15)
        db.commit()

    listed = client.get("/api/invitations/drafts", headers=USER_B)
    assert listed.status_code == 200
    assert listed.json() == []

    with SessionLocal() as db:
        total = db.scalar(select(func.count()).select_from(Draft))
    assert total == 0


def test_expired_draft_detail_and_update_are_rejected():
    first = create_draft({"title": "过期草稿一"}).json()["id"]
    second = create_draft({"title": "过期草稿二"}).json()["id"]
    with SessionLocal() as db:
        for draft_id in (first, second):
            row = db.get(Draft, draft_id)
            assert row is not None
            row.updated_at = datetime.now(UTC).replace(tzinfo=None) - timedelta(days=15)
        db.commit()

    # 详情接口不能绕过列表直接拿到过期草稿
    assert client.get(f"/api/invitations/drafts/{first}", headers=USER_B).status_code == 404
    # 更新接口也不能把过期草稿“复活”
    assert (
        client.put(
            f"/api/invitations/drafts/{second}",
            json={"title": "尝试复活"},
            headers=USER_B,
        ).status_code
        == 404
    )


def test_publish_from_draft_deletes_only_that_draft():
    first = create_draft({"title": "草稿一"}).json()["id"]
    second = create_draft({"title": "草稿二"}).json()["id"]

    response = client.post(
        "/api/invitations",
        json={
            "title": "从草稿发布",
            "type": "study",
            "location": "图书馆",
            "start_time": future_time(),
            "max_count": 4,
            "description": "由草稿发起",
            "draft_id": second,
        },
        headers=USER_B,
    )
    assert response.status_code == 201

    remain = [item["id"] for item in client.get("/api/invitations/drafts", headers=USER_B).json()]
    assert remain == [first]
