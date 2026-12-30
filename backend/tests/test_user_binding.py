"""#125 接口绑定与唯一约束回归，测试数据仅用于测试数据库。"""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.exception_handler import register_exception_handler
from app.core.security import verify_access_token
from app.db.session import get_db
from app.models.user import User
from app.routers import user as user_router
from app.services.user_service import password_hash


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
        yield client, factory
    engine.dispose()


def payload(**values):
    return dict(
        student_id="000000000001", phone="19900000001", nickname="测试用户",
        password="test-only-123"
    ) | values


def register(client, **values):
    return client.post("/api/user/register", json=payload(**values))


def login(client, account, password="test-only-123", *, field="account"):
    return client.post("/api/user/login", json={field: account, "password": password})


def token_headers(data):
    return {"Authorization": "Bearer " + data["access_token"]}


def count_users(factory):
    with factory() as db:
        return db.scalar(select(func.count()).select_from(User))


def test_bound_registration_and_dual_login(setup):
    client, factory = setup
    created = register(client)
    assert created.status_code == 200
    profile = created.json()["data"]
    assert profile["student_id"] == "000000000001"
    assert profile["phone_masked"] == "199****0001"
    assert profile["identity_bound"] is True
    assert profile["student_id"] not in profile["username"]
    assert profile["phone"] not in profile["username"]
    assert not {"password", "password_hash", "openid"} & profile.keys()
    with factory() as db:
        user = db.get(User, profile["id"])
        assert user.student_id == profile["student_id"] and user.phone == profile["phone"]
        assert user.password_hash != payload()["password"]
        assert password_hash.verify(payload()["password"], user.password_hash)

    # 两种登录使用同一行记录，并签发相同类型的用户 ID 令牌。
    for identifier in (profile["student_id"], profile["phone"]):
        result = login(client, identifier)
        assert result.status_code == 200
        data = result.json()["data"]
        assert data["user"]["id"] == profile["id"]
        assert verify_access_token(data["access_token"], expected_type="user_id") == str(profile["id"])
        own = client.get("/api/user/info", headers=token_headers(data))
        assert own.status_code == 200
        assert own.json()["data"]["student_id"] == profile["student_id"]
    assert login(client, profile["phone"], "incorrect").status_code == 401
    assert count_users(factory) == 1


@pytest.mark.parametrize(
    "new_values, expected",
    [
        ({"phone": "19900000002"}, "学号已绑定"),
        ({"student_id": "000000000002"}, "手机号已绑定"),
    ],
)
def test_duplicate_bindings_are_rejected(setup, new_values, expected):
    client, factory = setup
    assert register(client).status_code == 200
    duplicate = register(client, **new_values)
    assert duplicate.status_code == 400
    assert duplicate.json()["msg"] == expected
    assert count_users(factory) == 1
    assert login(client, payload()["student_id"]).status_code == 200


@pytest.mark.parametrize("missing", ["student_id", "phone", "nickname", "password"])
def test_required_registration_fields(setup, missing):
    client, factory = setup
    body = payload()
    body.pop(missing)
    result = client.post("/api/user/register", json=body)
    assert result.status_code == 422
    assert ["body", missing] in [item["loc"] for item in result.json()["data"]]
    assert count_users(factory) == 0


@pytest.mark.parametrize(
    "field, invalid",
    [
        ("student_id", 123456789012), ("student_id", "a2345678"),
        ("student_id", "1234567"), ("student_id", "1" * 21),
        ("student_id", "19900000001"), ("student_id", "１２３４５６７８"),
        ("phone", 19900000001), ("phone", "123"),
        ("phone", "199０００００００１"), ("phone", "19900000001 "),
        ("nickname", "   "), ("password", " abc12345"),
        ("is_active", False),
    ],
)
def test_registration_rejects_invalid_identifiers(setup, field, invalid):
    client, factory = setup
    response = register(client, **{field: invalid})
    assert response.status_code == 422
    assert count_users(factory) == 0
    assert payload()["password"] not in response.text


def test_bound_profile_updates_protect_identifiers(setup):
    client, factory = setup
    created = register(client).json()["data"]
    headers = token_headers(login(client, created["student_id"]).json()["data"])
    for body, code in [
        ({"student_id": "000000000002"}, 422),
        ({"phone": "19900000002"}, 400),
        ({"phone": None}, 400),
    ]:
        assert client.put("/api/user/info", headers=headers, json=body).status_code == code
    assert client.put("/api/user/info", headers=headers, json={"nickname": "新昵称"}).status_code == 200
    with factory() as db:
        user = db.get(User, created["id"])
        assert (user.student_id, user.phone, user.nickname) == (
            created["student_id"], created["phone"], "新昵称"
        )
    assert login(client, "19900000002").status_code == 401
    assert login(client, created["phone"]).status_code == 200


def test_legacy_account_and_numeric_username_collision(setup, monkeypatch):
    client, factory = setup
    old_username = payload()["student_id"]
    with factory() as db:
        user = User(username=old_username, nickname="旧用户",
                    password_hash=password_hash.hash("legacy-only-123"), phone="19900000003")
        db.add(user)
        db.commit()
        old_id = user.id
    old = login(client, old_username, "legacy-only-123", field="username")
    assert old.status_code == 200
    assert old.json()["data"]["user"]["identity_bound"] is False
    assert old.json()["data"]["user"]["student_id"] is None
    # 旧用户名与新学号相同，两个字段明确指向不同的身份命名空间。
    assert login(client, old_username, "legacy-only-123").status_code == 401
    assert login(client, "19900000003", "legacy-only-123").status_code == 401
    assert register(client, phone="19900000003").status_code == 400
    created = register(client).json()["data"]
    assert created["id"] != old_id
    assert login(client, old_username).json()["data"]["user"]["id"] == created["id"]
    assert login(client, old_username, "legacy-only-123", field="username").json()["data"]["user"]["id"] == old_id
    # 老账号的联系号码不得绕过唯一约束。
    old_headers = token_headers(old.json()["data"])
    assert client.put("/api/user/info", headers=old_headers, json={"phone": created["phone"]}).status_code == 400

    monkeypatch.setattr(user_router, "MOCK_WX_LOGIN", True)
    wx = client.post("/api/user/wx-login", json={"code": "binding-test-wx"})
    assert wx.status_code == 200
    assert wx.json()["data"]["user"]["student_id"] is None
    assert wx.json()["data"]["user"]["identity_bound"] is False


def test_login_rejects_ambiguous_or_missing_identifiers(setup):
    client, _ = setup
    for extra in [{}, {"username": "legacy", "account": "000000000001"},
                  {"account": "000000000001", "is_active": True}]:
        result = client.post("/api/user/login", json={"password": "test-only-123", **extra})
        assert result.status_code == 422
    assert login(client, "000000000001", " test-only-123").status_code == 422


def test_unique_conflict_after_precheck_rolls_back(setup, monkeypatch):
    """模拟预检后其他请求已抢先提交。数据库最终约束必须拦截冲突。"""
    from app.core.exceptions import BusinessException
    from app.repositories import user_repo
    from app.schemas.user_schema import UserCreate
    from app.services.user_service import register_user

    client, factory = setup
    assert register(client).status_code == 200
    with monkeypatch.context() as mp:
        mp.setattr(user_repo, "get_user_by_phone", lambda *args: None)
        mp.setattr(user_repo, "get_user_by_student_id", lambda *args: None)
        with factory() as db:
            with pytest.raises(BusinessException, match="已绑定"):
                register_user(db, UserCreate(**payload(student_id="000000000002")))
            # 事务已回滚，同一会话仍可正常使用。
            assert db.scalar(select(func.count()).select_from(User)) == 1
    assert register(client, student_id="000000000002", phone="19900000002").status_code == 200
    assert count_users(factory) == 2


@pytest.mark.parametrize("duplicate_field", ["student_id", "phone"])
def test_concurrent_registration_keeps_one_binding(tmp_path, monkeypatch, duplicate_field):
    """两次预检均通过时，由数据库唯一约束决定胜者。"""
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    from app.core.exceptions import BusinessException
    from app.repositories import user_repo
    from app.schemas.user_schema import UserCreate
    from app.services.user_service import register_user

    engine = create_engine(f"sqlite:///{tmp_path / 'binding.db'}")
    User.__table__.create(engine)
    factory = sessionmaker(bind=engine)
    barrier = Barrier(2)
    original_create = user_repo.create_user

    def simultaneous_create(db, user):
        barrier.wait(timeout=10)
        return original_create(db, user)

    monkeypatch.setattr(user_repo, "create_user", simultaneous_create)
    first = payload()
    second = payload(
        student_id="000000000002", phone="19900000002",
    )
    second[duplicate_field] = first[duplicate_field]

    def attempt(values):
        with factory() as db:
            try:
                register_user(db, UserCreate(**values))
                return "created"
            except BusinessException as exc:
                assert exc.status_code == 400 and "已绑定" in exc.msg
                return "conflict"

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(attempt, [first, second])) == ["conflict", "created"]
    assert count_users(factory) == 1
    engine.dispose()


def test_phone_code_login_and_reset(setup, monkeypatch):
    from app.services import phone_auth

    client, factory = setup
    phone_auth.PhoneCode.__table__.create(factory.kw["bind"])
    assert register(client).status_code == 200
    phone = payload()["phone"]
    sent = {}

    def gateway(url, *, json, **kwargs):
        sent[json["purpose"]] = json["code"]
        return phone_auth.httpx.Response(200, request=phone_auth.httpx.Request("POST", url))

    monkeypatch.setenv("SMS_GATEWAY_URL", "https://gateway.invalid/send")
    monkeypatch.setenv("SMS_GATEWAY_TOKEN", "test")
    monkeypatch.setattr(phone_auth.httpx, "post", gateway)
    for purpose in ("login", "reset"):
        request = {"phone": phone, "purpose": purpose}
        reply = client.post("/api/user/phone-code", json=request)
        assert reply.json()["data"] == {}
        assert client.post("/api/user/phone-code", json=request).status_code == 429
        if purpose == "login":
            auth = {"phone": phone, "code": sent["login"]}
            reset = dict(auth, password="new-pass-123")
            assert client.post("/api/user/reset-password", json=reset).status_code == 400
            token = client.post("/api/user/code-login", json=auth).json()["data"]["access_token"]
            assert verify_access_token(token, "user_id")
            assert client.post("/api/user/code-login", json=auth).status_code == 400

    reset["code"] = sent["reset"]
    assert client.post("/api/user/reset-password", json=reset).status_code == 200
    assert client.post("/api/user/reset-password", json=reset).status_code == 400
    assert login(client, phone).status_code != 200
    assert login(client, phone, reset["password"]).status_code == 200
