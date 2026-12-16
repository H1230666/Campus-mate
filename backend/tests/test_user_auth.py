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