"""#128 个人中心资料契约：脱敏出参、兴趣标签规则、未登录保护。

注册/绑定本身的回归在 test_user_binding.py，这里只覆盖本 PR 新增或收紧的部分，
测试数据全部为虚构值。
"""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.exception_handler import register_exception_handler
from app.db.session import get_db
from app.models.user import User
from app.routers import user as user_router


@pytest.fixture
def setup():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    User.__table__.create(engine)
    factory = sessionmaker(bind=engine)
    app = FastAPI()
    register_exception_handler(app)
    app.include_router(user_router.router)

    def override_db():
        with factory() as db:
            yield db

    app.dependency_overrides[get_db] = override_db
    with TestClient(app) as client:
        # 旧账号场景需要直接往库里塞数据，factory 挂在 client 上供用例取用。
        client.factory = factory
        yield client
    engine.dispose()


def payload(**values):
    return dict(
        student_id="202300000001",
        phone="13800001111",
        nickname="测试用户",
        password="test-only-123",
    ) | values


def register(client, **values):
    return client.post("/api/user/register", json=payload(**values))


def headers_of(client, **values):
    created = register(client, **values)
    assert created.status_code == 200, created.text
    login = client.post(
        "/api/user/login",
        json={"account": created.json()["data"]["student_id"], "password": "test-only-123"},
    )
    assert login.status_code == 200, login.text
    return {"Authorization": "Bearer " + login.json()["data"]["access_token"]}


# ---------- 出参脱敏 ----------


def test_info_returns_masked_phone_and_never_full_phone(setup):
    """个人中心只拿到脱敏号码，完整手机号不出现在响应里。"""

    client = setup
    data = client.get("/api/user/info", headers=headers_of(client)).json()["data"]

    assert "phone" not in data
    assert data["phone_masked"] == "138****1111"
    assert data["identity_bound"] is True
    assert data["student_id"] == "202300000001"
    assert data["interest_tags"] == []


def test_profile_update_response_is_masked_too(setup):
    """PUT 的返回同属本人资料，走同一套脱敏出参。"""

    client = setup
    headers = headers_of(client)
    data = client.put(
        "/api/user/info", headers=headers, json={"nickname": "新昵称"}
    ).json()["data"]

    assert "phone" not in data
    assert data["phone_masked"] == "138****1111"
    assert data["nickname"] == "新昵称"


def test_legacy_account_without_identifiers_reports_unbound(setup):
    """只有用户名的旧账号：能正常登录，本人资料明确显示未绑定且不给完整号码。"""

    from app.services.user_service import password_hash

    client = setup
    with client.factory() as db:
        db.add(
            User(
                username="legacy01",
                nickname="旧用户",
                password_hash=password_hash.hash("legacy-only-123"),
                phone=None,
            )
        )
        db.commit()

    # 旧账号走 username 登录契约，而不是学号/手机号入口
    login = client.post(
        "/api/user/login", json={"username": "legacy01", "password": "legacy-only-123"}
    )
    assert login.status_code == 200, login.text
    token = login.json()["data"]["access_token"]

    data = client.get(
        "/api/user/info", headers={"Authorization": "Bearer " + token}
    ).json()["data"]

    assert data["identity_bound"] is False
    assert data["student_id"] is None
    assert data["phone_masked"] is None
    assert "phone" not in data
    assert data["username"] == "legacy01"


# ---------- 兴趣标签 ----------


def test_interest_tags_round_trip_and_persist(setup):
    """标签写入后再查仍是同一组，说明落到了库里而不是只改了响应。"""

    client = setup
    headers = headers_of(client)
    saved = client.put(
        "/api/user/info", headers=headers, json={"interest_tags": ["篮球", "摄影", "考研"]}
    )
    assert saved.status_code == 200
    assert saved.json()["data"]["interest_tags"] == ["篮球", "摄影", "考研"]

    again = client.get("/api/user/info", headers=headers).json()["data"]
    assert again["interest_tags"] == ["篮球", "摄影", "考研"]


def test_tags_are_trimmed_and_empty_list_clears(setup):
    client = setup
    headers = headers_of(client)
    trimmed = client.put(
        "/api/user/info", headers=headers, json={"interest_tags": [" 篮球 ", "摄影"]}
    )
    assert trimmed.json()["data"]["interest_tags"] == ["篮球", "摄影"]

    cleared = client.put("/api/user/info", headers=headers, json={"interest_tags": []})
    assert cleared.json()["data"]["interest_tags"] == []


@pytest.mark.parametrize(
    "tags",
    [
        ["一", "二", "三", "四", "五", "六"],
        ["超" * 30, "长" * 30, "标" * 30, "签" * 40],
        ["篮球,摄影"],
    ],
    ids=["too-many", "too-long", "comma-inside"],
)
def test_invalid_tags_are_rejected(setup, tags):
    client = setup
    res = client.put(
        "/api/user/info", headers=headers_of(client), json={"interest_tags": tags}
    )
    assert res.status_code == 422
    assert res.json()["code"] == 40001


# ---------- 绑定字段保护 ----------


def test_student_id_cannot_be_edited(setup):
    client = setup
    res = client.put(
        "/api/user/info",
        headers=headers_of(client),
        json={"student_id": "202300000002"},
    )
    assert res.status_code == 422


def test_bound_phone_cannot_be_changed(setup):
    client = setup
    res = client.put(
        "/api/user/info",
        headers=headers_of(client),
        json={"phone": "13800002222"},
    )
    assert res.status_code == 400


def test_profile_requires_login(setup):
    client = setup
    res = client.get("/api/user/info")
    assert res.status_code == 401
    assert res.headers.get("WWW-Authenticate") == "Bearer"
