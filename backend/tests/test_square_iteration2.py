"""Gyuuu333 第二轮广场任务：稳定分页、组合筛选、安全边界与结束状态。"""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app.db.session import SessionLocal
from app.main import app
from app.models.invitation import Invitation
from app.services import square_service

client = TestClient(app)


@pytest.fixture
def dataset():
    """完全受控的数据，不依赖演示种子的过期时间。"""
    now = datetime.now(UTC).replace(tzinfo=None, microsecond=0)
    with SessionLocal() as db:
        db.execute(delete(Invitation))
        for i in range(1, 13):
            db.add(
                Invitation(
                    id=i,
                    title=f"广场回归邀约{i:02d}",
                    type="study" if i % 2 else "sport",
                    location="图书馆三楼",
                    start_time=now + timedelta(days=i),
                    current_count=3 if i % 3 == 0 else 1,
                    max_count=3,
                    status="full" if i % 3 == 0 else "recruiting",
                    publisher_id=100 + i,
                    description="数据库查询回归",
                    created_at=now - timedelta(hours=i // 3),
                    updated_at=now,
                )
            )
        db.commit()
    return now


def test_cursor_walk_has_no_duplicates_or_missing_tied_timestamps(dataset):
    ids = []
    cursor = None
    while True:
        params = {"page_size": 2}
        if cursor:
            params["cursor"] = cursor
        response = client.get("/api/invitations", params=params)
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 12
        ids.extend(item["id"] for item in data["list"])
        if not data["has_more"]:
            assert data["next_cursor"] is None
            break
        assert data["next_cursor"] and data["next_cursor"] != cursor
        cursor = data["next_cursor"]
    with SessionLocal() as db:
        expected = db.scalars(
            select(Invitation.id).order_by(Invitation.created_at.desc(), Invitation.id.desc())
        ).all()
    assert ids == expected
    assert len(ids) == len(set(ids)) == 12


def test_insert_while_paging_does_not_shift_existing_rows(dataset):
    initial = client.get("/api/invitations", params={"page_size": 3}).json()
    original_ids = [item["id"] for item in initial["list"]]
    with SessionLocal() as db:
        db.add(
            Invitation(
                id=99,
                title="翻页期间新增邀约",
                type="study",
                location="体育馆",
                start_time=dataset + timedelta(days=1),
                current_count=1,
                max_count=4,
                status="recruiting",
                publisher_id=999,
                created_at=dataset + timedelta(seconds=1),
                updated_at=dataset,
            )
        )
        db.commit()
    cursor = initial["next_cursor"]
    while cursor:
        data = client.get("/api/invitations", params={"page_size": 3, "cursor": cursor}).json()
        assert data["total"] == 12
        original_ids.extend(item["id"] for item in data["list"])
        cursor = data["next_cursor"]
    assert set(original_ids) == set(range(1, 13))
    assert len(original_ids) == 12
    refreshed = client.get("/api/invitations", params={"page_size": 3}).json()
    assert refreshed["list"][0]["id"] == 99 and refreshed["total"] == 13


def test_delete_seen_row_does_not_skip_next_page(dataset):
    first = client.get("/api/invitations", params={"page_size": 2}).json()
    with SessionLocal() as db:
        db.execute(delete(Invitation).where(Invitation.id == first["list"][0]["id"]))
        db.commit()
    second = client.get(
        "/api/invitations", params={"page_size": 2, "cursor": first["next_cursor"]}
    ).json()
    first_ids = {item["id"] for item in first["list"]}
    second_ids = {item["id"] for item in second["list"]}
    assert not first_ids & second_ids
    with SessionLocal() as db:
        expected = db.scalars(
            select(Invitation.id)
            .where(Invitation.id.not_in(first_ids))
            .order_by(Invitation.created_at.desc(), Invitation.id.desc())
            .limit(2)
        ).all()
    assert [item["id"] for item in second["list"]] == expected


def test_type_time_status_filters_are_combined_on_all_pages(dataset):
    params = {
        "page_size": 1,
        "type": "study",
        "status": "recruiting",
        "start_from": (dataset + timedelta(days=3)).replace(tzinfo=UTC).isoformat(),
        "start_to": (dataset + timedelta(days=10)).replace(tzinfo=UTC).isoformat(),
    }
    found = []
    while True:
        response = client.get("/api/invitations", params=params)
        assert response.status_code == 200
        data = response.json()
        found += [item["id"] for item in data["list"]]
        if not data["has_more"]:
            break
        params["cursor"] = data["next_cursor"]
    assert set(found) == {5, 7}


def test_time_filter_is_timezone_aware_and_inclusive(dataset):
    moment = (dataset + timedelta(days=5)).replace(tzinfo=UTC)
    response = client.get(
        "/api/invitations",
        params={
            "start_from": moment.astimezone(
                __import__("datetime").timezone(timedelta(hours=8))
            ).isoformat(),
            "start_to": moment.isoformat(),
        },
    )
    assert [x["id"] for x in response.json()["list"]] == [5]


@pytest.mark.parametrize(
    "params",
    [
        {"page": 0},
        {"page": -1},
        {"page": 10001},
        {"page": "1;DROP TABLE invitation"},
        {"page_size": 0},
        {"page_size": -1},
        {"pageSize": "nan"},
        {"page_size": 1.5},
        {"page_size": 2, "pageSize": 3},
        {"type": "study' OR 1=1 --"},
        {"status": "anything"},
        {"cursor": "x" * 2049},
        {"cursor": "forged.cursor"},
        {"start_from": "2026-12-16T00:00:00"},
        {"start_to": "not-a-date"},
        {"start_from": "2027-01-02T00:00:00Z", "start_to": "2027-01-01T00:00:00Z"},
    ],
)
def test_invalid_query_has_safe_422_response(params):
    response = client.get("/api/invitations", params=params)
    assert response.status_code == 422
    assert set(response.json()) == {"code", "msg", "data"}
    assert "Traceback" not in response.text


@pytest.mark.parametrize("name", ["page_size", "pageSize"])
def test_huge_page_size_is_clamped_to_50(dataset, name):
    data = client.get("/api/invitations", params={name: 10000}).json()
    assert data["page_size"] == 50 and len(data["list"]) <= 50


def test_duplicate_query_parameters_are_rejected():
    response = client.get("/api/invitations?page_size=10&page_size=10000")
    assert response.status_code == 422


def test_cursor_is_bound_to_filter_and_page_size(dataset):
    data = client.get("/api/invitations", params={"page_size": 2, "type": "study"}).json()
    for params in [{"page_size": 2, "type": "sport"}, {"page_size": 3, "type": "study"}]:
        params["cursor"] = data["next_cursor"]
        assert client.get("/api/invitations", params=params).status_code == 422


def test_tampered_and_expired_cursor_are_rejected(dataset, monkeypatch):
    data = client.get("/api/invitations", params={"page_size": 2}).json()
    token = data["next_cursor"]
    assert (
        client.get(
            "/api/invitations",
            params={"page_size": 2, "cursor": token[:-1] + ("0" if token[-1] != "0" else "1")},
        ).status_code
        == 422
    )
    real_time = square_service.time.time()
    monkeypatch.setattr(square_service.time, "time", lambda: real_time + 1801)
    assert (
        client.get("/api/invitations", params={"page_size": 2, "cursor": token}).status_code == 422
    )


def test_empty_combination_returns_terminal_page(dataset):
    data = client.get("/api/invitations", params={"type": "travel"}).json()
    assert data["list"] == [] and data["total"] == 0
    assert not data["has_more"] and data["next_cursor"] is None


@pytest.mark.parametrize("raw_id", ["0", "-1", "2147483648", "NaN", "1.2", "1 OR 1=1"])
def test_detail_invalid_id_returns_422(raw_id):
    assert client.get("/api/invitations/" + raw_id).status_code == 422


def test_missing_detail_returns_404_with_message(dataset):
    response = client.get("/api/invitations/999999")
    assert response.status_code == 404 and response.json()["msg"] == "邀约不存在"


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


@pytest.mark.parametrize("status", ["recruiting", "full"])
def test_active_status_filter_does_not_return_expired_cards(dataset, status):
    with SessionLocal() as db:
        row = db.get(Invitation, 1)
        row.status = status
        row.start_time = dataset - timedelta(days=1)
        db.commit()
    response = client.get("/api/invitations", params={"status": status})
    assert response.status_code == 200
    assert all(item["display_status"] == status for item in response.json()["list"])
    assert 1 not in [item["id"] for item in response.json()["list"]]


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
