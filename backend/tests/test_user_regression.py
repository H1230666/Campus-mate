"""用户模块全量回归（#36）：注册校验、资料编辑、token 鉴权。"""

import asyncio
from datetime import UTC, datetime, timedelta

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from jose import jwt
from pydantic import ValidationError

from app.core import security
from app.core.security import (
    ALGORITHM,
    SECRET_KEY,
    create_access_token,
    get_current_user_openid,
    verify_access_token,
)
from app.main import app
from app.schemas.user_schema import UserCreate, UserUpdate

client = TestClient(app)


def test_register_accepts_valid_payload():
    user = UserCreate(username="student01", password="abc12345", phone="13800138000",
                      student_id="000000000001", nickname="测试用户")
    assert user.username == "student01"
    assert user.phone == "13800138000"


@pytest.mark.parametrize("username", ["ab", "a" * 21, "张三", "student 01", "student!"])
def test_register_rejects_invalid_username(username):
    with pytest.raises(ValidationError):
        UserCreate(username=username, password="abc12345", student_id="000000000001",
                   phone="19900000001", nickname="测试用户")


@pytest.mark.parametrize("phone", ["1234", "23800138000", "1380013800a", "138001380001"])
def test_register_rejects_invalid_phone(phone):
    with pytest.raises(ValidationError):
        UserCreate(username="student01", password="abc12345", phone=phone,
                   student_id="000000000001", nickname="测试用户")


def test_register_rejects_password_with_spaces():
    with pytest.raises(ValidationError):
        UserCreate(username="student01", password=" abc12345", student_id="000000000001",
                   phone="19900000001", nickname="测试用户")


def test_update_does_not_expose_admin_field():
    assert "is_active" not in UserUpdate.model_fields
    update = UserUpdate(nickname="新昵称", is_active=False)
    assert update.nickname == "新昵称"
    assert not hasattr(update, "is_active")


def test_update_phone_validation():
    with pytest.raises(ValidationError):
        UserUpdate(phone="110")


def test_token_roundtrip():
    token = create_access_token("openid-regression")
    assert isinstance(token, str)
    assert token.count(".") == 2
    assert verify_access_token(token) == "openid-regression"


def test_expired_token_is_rejected():
    expired = jwt.encode(
        {"sub": "openid-expired", "exp": datetime.now(UTC) - timedelta(minutes=1)},
        SECRET_KEY,
        algorithm=ALGORITHM,
    )
    assert verify_access_token(expired) is None
    response = client.get("/api/user/info", headers={"Authorization": f"Bearer {expired}"})
    assert response.status_code == 401


def test_profile_rejects_missing_malformed_and_invalid_token():
    assert client.get("/api/user/info").status_code == 401
    assert client.get("/api/user/info", headers={"Authorization": "Token abc"}).status_code == 401
    assert (
        client.get("/api/user/info", headers={"Authorization": "Bearer not-a-jwt"}).status_code
        == 401
    )


def test_profile_with_valid_token_returns_user():
    if hasattr(security, "get_current_user_id"):
        # A 的 #109 合入后，业务接口统一使用数据库 user_id 类型的 token
        register = client.post(
            "/api/user/register",
            json={"username": "profile_regression", "password": "abc12345",
                  "student_id": "000000009999", "phone": "19900009999", "nickname": "回归用户"},
        )
        assert register.status_code == 200
        login = client.post(
            "/api/user/login",
            json={"username": "profile_regression", "password": "abc12345"},
        )
        assert login.status_code == 200
        token = login.json()["data"]["access_token"]
        response = client.get("/api/user/info", headers={"Authorization": f"Bearer {token}"})
        assert response.status_code == 200
        body = response.json()
        assert body["code"] == 200
        assert body["data"]["username"] == "profile_regression"
        return

    # 兼容 #109 合入前的 openid 登录态
    token = create_access_token("openid-regression")
    response = client.get("/api/user/info", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    body = response.json()
    assert body["code"] == 200
    assert body["data"]["openid"] == "openid-regression"


def test_missing_token_raises_401_dependency():
    with pytest.raises(HTTPException) as err:
        asyncio.run(get_current_user_openid(None))
    assert err.value.status_code == 401
