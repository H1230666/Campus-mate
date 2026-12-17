"""邀约广场模块单元测试。"""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db.session import SessionLocal
from app.main import app
from app.models.invitation import Invitation

client = TestClient(app)


@pytest.fixture(autouse=True)
def future_demo_dates():
    # Keep this filter suite independent of time-sensitive seed rows.
    with SessionLocal() as db:
        for row in db.scalars(select(Invitation)):
            row.start_time = datetime.now(UTC).replace(tzinfo=None) + timedelta(days=2)
        db.commit()


def test_list_default_pagination():
    resp = client.get("/api/invitations")
    assert resp.status_code == 200
    data = resp.json()
    assert data["page"] == 1
    assert data["page_size"] == 10
    assert data["total"] >= 1
    assert len(data["list"]) <= 10
    assert data["list"] == sorted(data["list"], key=lambda x: x["created_at"], reverse=True)


def test_list_page_size_upper_bound_is_clamped():
    resp = client.get("/api/invitations", params={"page_size": 999})
    assert resp.status_code == 200
    assert resp.json()["page_size"] == 50
    assert len(resp.json()["list"]) <= 50


def test_filter_by_type():
    resp = client.get("/api/invitations", params={"type": "study"})
    assert resp.status_code == 200
    assert all(item["type"] == "study" for item in resp.json()["list"])


def test_filter_invalid_type_is_client_error():
    resp = client.get("/api/invitations", params={"type": "unknown"})
    assert 400 <= resp.status_code < 500


def test_page_out_of_range_returns_empty_list():
    resp = client.get("/api/invitations", params={"page": 1000})
    assert resp.status_code == 200
    assert resp.json()["list"] == []


def test_get_invitation_detail():
    resp = client.get("/api/invitations/1")
    assert resp.status_code == 200
    assert resp.json()["id"] == 1


def test_get_invitation_not_found():
    resp = client.get("/api/invitations/99999")
    assert resp.status_code == 404


def test_filter_by_status():
    resp = client.get("/api/invitations", params={"status": "full"})
    assert resp.status_code == 200
    assert all(item["status"] == "full" for item in resp.json()["list"])


def test_filter_invalid_status_is_client_error():
    resp = client.get("/api/invitations", params={"status": "unknown"})
    assert 400 <= resp.status_code < 500


def test_filter_by_recruiting_status():
    resp = client.get("/api/invitations", params={"status": "recruiting"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] >= 1
    assert all(item["status"] == "recruiting" for item in data["list"])


def test_filter_by_type_and_status_combined():
    resp = client.get("/api/invitations", params={"type": "study", "status": "full"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 1
    assert data["list"][0]["type"] == "study"
    assert data["list"][0]["status"] == "full"


def test_filter_combined_no_match_returns_empty():
    resp = client.get("/api/invitations", params={"type": "travel", "status": "full"})
    assert resp.status_code == 200
    assert resp.json()["list"] == []


def test_list_page_zero_is_rejected():
    resp = client.get("/api/invitations", params={"page": 0})
    assert 400 <= resp.status_code < 500


def test_list_page_size_one_returns_one_item():
    resp = client.get("/api/invitations", params={"page": 1, "page_size": 1})
    assert resp.status_code == 200
    assert len(resp.json()["list"]) == 1


def test_filter_combined_with_pagination():
    resp = client.get("/api/invitations", params={"type": "sport", "page": 1, "page_size": 1})
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["list"]) == 1
    assert data["list"][0]["type"] == "sport"


def test_detail_invalid_id_type_is_client_error():
    resp = client.get("/api/invitations/not-a-number")
    assert 400 <= resp.status_code < 500


def test_detail_returns_valid_status():
    resp = client.get("/api/invitations/1")
    assert resp.status_code == 200
    assert resp.json()["status"] in ("recruiting", "full", "finished", "canceled")
