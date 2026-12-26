"""个人中心资料（#128）：兴趣标签保存、手机号脱敏、未绑定提示接口契约。"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.session import get_db
from app.main import app

engine = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


@pytest.fixture
def client():
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)


def register_user(client, username="profile01", phone="13812345678"):
    body = {"username": username, "password": "pass1234", "nickname": "测试用户"}
    if phone:
        body["phone"] = phone
    res = client.post("/api/user/register", json=body)
    assert res.status_code == 200, res.text
    token = client.post(
        "/api/user/login", json={"username": username, "password": "pass1234"}
    ).json()["data"]["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_info_masks_phone_and_returns_bound_state(client):
    """页面只拿得到脱敏号码，同时能判断“已绑定”。"""

    headers = register_user(client)
    data = client.get("/api/user/info", headers=headers).json()["data"]

    assert data["masked_phone"] == "138****5678"
    assert data["phone"] == "13812345678"
    assert data["interest_tags"] == []
    assert data["student_id"] is None


def test_unbound_phone_is_reported_as_none(client):
    """未填写手机号时返回 None，页面据此显示“未绑定”。"""

    headers = register_user(client, username="profile02", phone=None)
    data = client.get("/api/user/info", headers=headers).json()["data"]

    assert data["masked_phone"] is None
    assert data["phone"] is None


def test_interest_tags_round_trip_and_persist(client):
    """标签写入后再次查询仍一致，说明真正落到了库里而不是只改了响应。"""

    headers = register_user(client)
    saved = client.put(
        "/api/user/info",
        headers=headers,
        json={"interest_tags": ["篮球", "摄影", "考研"]},
    )
    assert saved.status_code == 200
    assert saved.json()["data"]["interest_tags"] == ["篮球", "摄影", "考研"]

    again = client.get("/api/user/info", headers=headers).json()["data"]
    assert again["interest_tags"] == ["篮球", "摄影", "考研"]


def test_interest_tags_are_deduplicated_and_trimmed(client):
    headers = register_user(client)
    res = client.put(
        "/api/user/info",
        headers=headers,
        json={"interest_tags": [" 篮球 ", "篮球", "摄影"]},
    )
    assert res.json()["data"]["interest_tags"] == ["篮球", "摄影"]


def test_empty_tag_list_clears_previous_tags(client):
    headers = register_user(client)
    client.put("/api/user/info", headers=headers, json={"interest_tags": ["篮球"]})
    res = client.put("/api/user/info", headers=headers, json={"interest_tags": []})
    assert res.json()["data"]["interest_tags"] == []


def test_more_than_five_tags_is_rejected(client):
    headers = register_user(client)
    res = client.put(
        "/api/user/info",
        headers=headers,
        json={"interest_tags": ["一", "二", "三", "四", "五", "六"]},
    )
    assert res.status_code == 422
    assert res.json()["code"] == 40001


def test_over_long_tag_is_rejected(client):
    headers = register_user(client)
    res = client.put(
        "/api/user/info",
        headers=headers,
        json={"interest_tags": ["超" * 13]},
    )
    assert res.status_code == 422
    assert res.json()["code"] == 40001


def test_profile_update_requires_login(client):
    res = client.put("/api/user/info", json={"interest_tags": ["篮球"]})
    assert res.status_code == 401
    assert res.headers.get("WWW-Authenticate") == "Bearer"
