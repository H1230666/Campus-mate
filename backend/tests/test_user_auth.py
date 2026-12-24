"""用户注册、登录与个人信息鉴权专项测试。"""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from jose import jwt
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.security import ALGORITHM, SECRET_KEY
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.routers import user as user_router

# 使用独立 SQLite 内存数据库
engine = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)

TestingSessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
)


@pytest.fixture
def client():
    """创建独立测试数据库和测试客户端。"""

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


def register_user(client, username="student01"):
    """注册测试用户。"""

    return client.post(
        "/api/user/register",
        json={
            "username": username,
            "password": "abc123456",
            "nickname": "测试用户",
        },
    )


def login_user(client, username="student01"):
    """获取测试用户登录 Token。"""

    return client.post(
        "/api/user/login",
        json={
            "username": username,
            "password": "abc123456",
        },
    )


def wx_login(client, code="test-openid-001"):
    """模拟微信登录。"""

    return client.post(
        "/api/user/wx-login",
        json={"code": code},
    )


def test_register_success(client):
    """正常注册成功。"""

    response = register_user(client)

    assert response.status_code == 200
    assert response.json()["msg"] == "注册成功"
    assert response.json()["data"]["username"] == "student01"
    assert "password_hash" not in response.json()["data"]


def test_duplicate_username_rejected(client):
    """重复用户名不能注册。"""

    first = register_user(client)
    second = register_user(client)

    assert first.status_code == 200
    assert second.status_code == 400
    assert second.json()["msg"] == "用户名已存在"


def test_login_success(client):
    """正确账号密码可以登录。"""

    register_user(client)

    response = login_user(client)

    assert response.status_code == 200
    assert response.json()["data"]["access_token"]
    assert response.json()["data"]["token_type"] == "bearer"


def test_login_wrong_password(client):
    """错误密码不能登录。"""

    register_user(client)

    response = client.post(
        "/api/user/login",
        json={
            "username": "student01",
            "password": "wrong123",
        },
    )

    assert response.status_code == 401


def test_user_info_without_token(client):
    """未登录不能获取个人信息。"""

    response = client.get("/api/user/info")

    assert response.status_code == 401


def test_expired_token_rejected(client):
    """过期 Token 不能访问个人信息。"""

    expired_token = jwt.encode(
        {
            "sub": "1",
            "exp": datetime.now(UTC) - timedelta(minutes=1),
        },
        SECRET_KEY,
        algorithm=ALGORITHM,
    )

    response = client.get(
        "/api/user/info",
        headers={"Authorization": f"Bearer {expired_token}"},
    )

    assert response.status_code == 401


def test_user_can_update_own_profile(client):
    """用户可以修改自己的个人资料。"""

    register_user(client)
    login_response = login_user(client)

    token = login_response.json()["data"]["access_token"]

    response = client.put(
        "/api/user/info",
        headers={"Authorization": f"Bearer {token}"},
        json={"nickname": "修改后的昵称"},
    )

    assert response.status_code == 200
    assert response.json()["data"]["nickname"] == "修改后的昵称"


def test_users_can_only_update_their_own_profile(client):
    """不同用户只能修改自己的资料。"""

    register_user(client, "student01")
    register_user(client, "student02")

    token1 = login_user(client, "student01").json()["data"]["access_token"]
    token2 = login_user(client, "student02").json()["data"]["access_token"]

    client.put(
        "/api/user/info",
        headers={"Authorization": f"Bearer {token1}"},
        json={"nickname": "用户一"},
    )

    client.put(
        "/api/user/info",
        headers={"Authorization": f"Bearer {token2}"},
        json={"nickname": "用户二"},
    )

    user1 = client.get(
        "/api/user/info",
        headers={"Authorization": f"Bearer {token1}"},
    )

    user2 = client.get(
        "/api/user/info",
        headers={"Authorization": f"Bearer {token2}"},
    )

    assert user1.json()["data"]["nickname"] == "用户一"
    assert user2.json()["data"]["nickname"] == "用户二"
    assert user1.json()["data"]["id"] != user2.json()["data"]["id"]


def test_wx_login_creates_user(client, monkeypatch):
    """首次微信登录自动创建数据库用户。"""

    monkeypatch.setattr(user_router, "MOCK_WX_LOGIN", True)

    response = wx_login(client)

    assert response.status_code == 200

    data = response.json()["data"]

    assert data["access_token"]
    assert data["token_type"] == "bearer"
    assert data["user"]["nickname"] == "微信用户"
    assert data["user"]["username"].startswith("wx_")
    assert "password_hash" not in data["user"]


def test_wx_login_reuses_existing_user(client, monkeypatch):
    """重复微信登录复用已有数据库用户。"""

    monkeypatch.setattr(user_router, "MOCK_WX_LOGIN", True)

    first = wx_login(client, "test-openid-002")
    second = wx_login(client, "test-openid-002")

    assert first.status_code == 200
    assert second.status_code == 200

    first_user = first.json()["data"]["user"]
    second_user = second.json()["data"]["user"]

    assert first_user["id"] == second_user["id"]


def test_wx_login_token_can_access_user_info(client, monkeypatch):
    """微信登录 Token 可以访问个人信息接口。"""

    monkeypatch.setattr(user_router, "MOCK_WX_LOGIN", True)

    login_response = wx_login(client, "test-openid-003")

    assert login_response.status_code == 200

    login_user_data = login_response.json()["data"]["user"]
    token = login_response.json()["data"]["access_token"]

    response = client.get(
        "/api/user/info",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    assert response.json()["code"] == 200
    assert response.json()["data"]["id"] == login_user_data["id"]

def test_hash_and_disabled_session(client):
    from app.models.user import User
    from app.services.user_service import password_hash

    register_user(client)
    data = login_user(client).json()["data"]
    assert not {"password_hash", "openid", "is_active"} & data["user"].keys()
    with TestingSessionLocal() as db:
        user = db.query(User).filter_by(username="student01").one()
        assert password_hash.verify("abc123456", user.password_hash)
        user.is_active = False
        db.commit()
    headers = {"Authorization": "Bearer " + data["access_token"]}
    assert client.get("/api/user/info", headers=headers).status_code == 401
    assert client.put("/api/user/info", headers=headers, json={"nickname": "x"}).status_code == 401


def test_reject_missing_expiry(client):
    token = jwt.encode({"sub": "1", "type": "user_id"}, SECRET_KEY, algorithm=ALGORITHM)
    headers = {"Authorization": "Bearer " + token}
    assert client.get("/api/user/info", headers=headers).status_code == 401


@pytest.mark.parametrize("name", ["", "a" * 33, "<script>", "   ", None])
def test_profile_invalid_name(client, name):
    register_user(client)
    token = login_user(client).json()["data"]["access_token"]
    headers = {"Authorization": "Bearer " + token}
    r = client.put("/api/user/info", headers=headers, json={"nickname": name})
    assert r.status_code in (400, 422)
    assert client.get("/api/user/info", headers=headers).json()["data"]["nickname"] == "测试用户"


def test_avatar_roundtrip(client):
    register_user(client)
    token = login_user(client).json()["data"]["access_token"]
    headers = {"Authorization": "Bearer " + token}
    for avatar in ["https://example.org/a.png", None]:
        payload = {"nickname": "校园_01", "avatar": avatar}
        assert client.put("/api/user/info", headers=headers, json=payload).status_code == 200
        data = client.get("/api/user/info", headers=headers).json()["data"]
        assert payload.items() <= data.items()
    r = client.put("/api/user/info", headers=headers, json={"avatar": "javascript:bad"})
    assert r.status_code in (400, 422)


def test_business_route_uses_bearer(client, monkeypatch):
    monkeypatch.setenv("APP_ENV", "dev")
    register_user(client)
    token = login_user(client).json()["data"]["access_token"]
    url = "/api/invitations/draft"
    assert client.get(url, headers={"X-User-Id": "1"}).status_code == 401
    assert client.get(url, headers={"Authorization": "Bearer " + token}).status_code == 200
    assert client.get(url, headers={"Authorization": "Bearer invalid"}).status_code == 401


def test_reject_old_identity_and_private_input(client):
    from app.core.security import create_access_token

    headers = {"Authorization": "Bearer " + create_access_token("1", token_type="openid")}
    assert client.get("/api/user/info", headers=headers).status_code == 401
    r = client.post("/api/user/register", json={"username": "a", "password": "xy123"})
    assert r.status_code == 422 and "xy123" not in r.text


def test_user_input_boundaries(client):
    import secrets

    credentials = {"username": "valid_1", "password": secrets.token_hex(10)}
    for extra in ({"avatar": "invalid"}, {"is_active": True}, {"nickname": "  "}):
        r = client.post("/api/user/register", json={**credentials, **extra})
        assert r.status_code == 422 and credentials["password"] not in r.text
    assert client.post("/api/user/login", json={**credentials, "username": "bad name"}).status_code == 422
    assert wx_login(client, "  ").status_code == 422
    register_user(client)
    headers = {"Authorization": "Bearer " + login_user(client).json()["data"]["access_token"]}
    for fields in ({"is_active": False}, {"interest_tags": [""]}, {"phone": "123"}):
        assert client.put("/api/user/info", headers=headers, json=fields).status_code == 422
    assert client.put("/api/user/info", headers=headers, json={}).status_code == 400
    tags = {"interest_tags": ["阅读", "运动"]}
    assert client.put("/api/user/info", headers=headers, json=tags).status_code == 200
    assert client.get("/api/user/info", headers=headers).json()["data"]["interest_tags"] == tags["interest_tags"]
    from app.models.user import User

    with TestingSessionLocal() as db:
        assert db.query(User).one().interest_tag == "阅读,运动"


def test_secret_configuration(monkeypatch):
    from app.core import security

    monkeypatch.delenv("AUTH_SECRET", raising=False)
    monkeypatch.setattr(security, "APP_ENV", "prod")
    with pytest.raises(RuntimeError):
        security._load_secret_key()
    monkeypatch.setattr(security, "APP_ENV", "dev")
    assert security._load_secret_key() != security._load_secret_key()
