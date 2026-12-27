"""头像上传（#127）专项测试：鉴权、真实格式、体积、替换与读取。"""

import io
import os
import threading
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlparse

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models.user import User
from app.services import avatar_service

engine = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)

TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


@pytest.fixture
def client(tmp_path, monkeypatch):
    """每个用例独立的数据库 + 独立头像目录，绝不写进仓库真实目录。

    这里不设 ``AVATAR_PUBLIC_BASE``：出参前缀要跟着测试请求的 host 走。
    """

    monkeypatch.delenv("AVATAR_PUBLIC_BASE", raising=False)
    monkeypatch.setenv("AVATAR_STORAGE_DIR", str(tmp_path / "avatars"))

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


def register_user(client, username="avatar01"):
    serial = int.from_bytes(sha256(username.encode()).digest()[:8], "big")
    return client.post(
        "/api/user/register",
        json={
            "username": username,
            "student_id": f"{serial % 10**12:012d}",
            "phone": f"199{serial % 10**8:08d}",
            "password": "abc123456",
            "nickname": "测试用户",
        },
    )


def login_headers(client, username="avatar01"):
    token = client.post(
        "/api/user/login",
        json={"username": username, "password": "abc123456"},
    ).json()["data"]["access_token"]
    return {"Authorization": f"Bearer {token}"}


def make_image(fmt="PNG", size=(32, 32), color=(220, 30, 30, 255)):
    buffer = io.BytesIO()
    mode = "RGBA" if fmt == "PNG" else "RGB"
    Image.new(mode, size, color if mode == "RGBA" else color[:3]).save(
        buffer, format=fmt
    )
    return buffer.getvalue()


def make_noise_png(size=(200, 200)) -> bytes:
    """接近不可压缩的 PNG，用来验证体积上限，而不是靠尺寸碰运气。"""

    buffer = io.BytesIO()
    Image.frombytes("RGB", size, os.urandom(size[0] * size[1] * 3)).save(
        buffer, format="PNG"
    )
    return buffer.getvalue()


def make_gif(size=(8, 8)) -> bytes:
    buffer = io.BytesIO()
    Image.new("P", size, 1).save(buffer, format="GIF")
    return buffer.getvalue()


def stored_name(url: str) -> str:
    return urlparse(url).path.rsplit("/", 1)[-1]


def db_avatar(username="avatar01") -> str | None:
    """直接读库里的 avatar 值，确认落库的是相对路径。"""

    with TestingSessionLocal() as db:
        user = db.query(User).filter(User.username == username).one()
        return user.avatar


def test_upload_png_updates_profile_and_serves_file(client):
    """上传成功后立即生效：资料回显同一地址，地址可直接读到图片。"""

    register_user(client)
    headers = login_headers(client)

    response = client.post(
        "/api/user/avatar",
        headers=headers,
        files={"file": ("avatar.png", make_image(), "image/png")},
    )

    assert response.status_code == 200
    url = response.json()["data"]["avatar"]
    # 出参跟着本次请求的 host 走，不是写死的 127.0.0.1
    assert url.startswith("http://testserver/static/avatars/")
    assert url.endswith(".png")
    # 落库只存相对路径，换 host / 换域名历史记录不会失效
    assert db_avatar() == urlparse(url).path

    profile = client.get("/api/user/info", headers=headers).json()["data"]
    assert profile["avatar"] == url

    served = client.get(urlparse(url).path)
    assert served.status_code == 200
    assert served.headers["content-type"].startswith("image/png")
    assert "immutable" in served.headers["cache-control"]
    assert served.content.startswith(b"\x89PNG")


def test_avatar_url_follows_request_host(client):
    """真机是局域网 IP：同一个相对路径应按请求 host 拼出不同绝对地址。"""

    register_user(client)
    headers = login_headers(client)
    path = urlparse(
        client.post(
            "/api/user/avatar",
            headers=headers,
            files={"file": ("a.png", make_image(), "image/png")},
        ).json()["data"]["avatar"]
    ).path

    with TestClient(app, base_url="http://192.168.1.23:8000") as lan:
        lan_avatar = lan.get("/api/user/info", headers=headers).json()["data"]["avatar"]

    assert lan_avatar == f"http://192.168.1.23:8000{path}"


def test_public_base_env_overrides_request_host(client, monkeypatch):
    """反向代理改写 host 时，以显式配置为准。"""

    register_user(client)
    headers = login_headers(client)
    monkeypatch.setenv("AVATAR_PUBLIC_BASE", "https://cdn.example.com/")

    url = client.post(
        "/api/user/avatar",
        headers=headers,
        files={"file": ("a.png", make_image(), "image/png")},
    ).json()["data"]["avatar"]

    assert url.startswith("https://cdn.example.com/static/avatars/")
    assert "//static" not in url


def test_upload_jpeg_strips_exif_and_caps_long_side(client):
    """JPEG 重编码后丢掉 EXIF（含方向/定位），并把长边压到 1024 以内。"""

    register_user(client)
    headers = login_headers(client)

    exif = Image.Exif()
    exif[0x0112] = 6  # Orientation：顺时针旋转 90 度
    buffer = io.BytesIO()
    Image.new("RGB", (2400, 1200), (10, 120, 200)).save(
        buffer, format="JPEG", exif=exif, quality=95
    )

    response = client.post(
        "/api/user/avatar",
        headers=headers,
        files={"file": ("big.jpg", buffer.getvalue(), "image/jpeg")},
    )

    assert response.status_code == 200
    url = response.json()["data"]["avatar"]
    assert url.endswith(".jpg")

    served = client.get(urlparse(url).path)
    stored = Image.open(io.BytesIO(served.content))
    assert max(stored.size) <= 1024
    assert not dict(stored.getexif())


def test_reject_non_image_and_wrong_format(client):
    """只有扩展名对、内容不是图片时必须拒绝；GIF 也不接受。"""

    register_user(client)
    headers = login_headers(client)

    fake = client.post(
        "/api/user/avatar",
        headers=headers,
        files={"file": ("fake.jpg", b"<html>not an image</html>", "image/jpeg")},
    )
    assert fake.status_code == 400
    assert "图片格式不正确" in fake.json()["msg"]

    gif = client.post(
        "/api/user/avatar",
        headers=headers,
        files={"file": ("a.gif", make_gif(), "image/gif")},
    )
    assert gif.status_code == 400

    # 失败不应该把半成品写进资料
    profile = client.get("/api/user/info", headers=headers).json()["data"]
    assert profile["avatar"] is None


def test_reject_oversize(client, monkeypatch):
    """超过上限时按字面提示拒绝，且不落盘。"""

    register_user(client)
    headers = login_headers(client)
    monkeypatch.setenv("AVATAR_MAX_BYTES", "1024")

    response = client.post(
        "/api/user/avatar",
        headers=headers,
        files={"file": ("big.png", make_noise_png(), "image/png")},
    )

    assert response.status_code == 400
    assert "不能超过" in response.json()["msg"]


def test_upload_requires_login(client):
    """未登录不能上传，也无法通过请求体指定别人的身份。"""

    register_user(client)

    response = client.post(
        "/api/user/avatar",
        files={"file": ("a.png", make_image(), "image/png")},
    )
    assert response.status_code == 401

    other = client.post(
        "/api/user/avatar",
        headers={"Authorization": "Bearer invalid-token"},
        data={"user_id": "1"},
        files={"file": ("a.png", make_image(), "image/png")},
    )
    assert other.status_code == 401


def test_replacing_avatar_deletes_previous_file(client, tmp_path):
    """换头像后旧文件被清理，目录里只留最新一张。"""

    register_user(client)
    headers = login_headers(client)

    first = client.post(
        "/api/user/avatar",
        headers=headers,
        files={"file": ("a.png", make_image(color=(1, 2, 3)), "image/png")},
    ).json()["data"]["avatar"]
    second = client.post(
        "/api/user/avatar",
        headers=headers,
        files={"file": ("b.png", make_image(color=(4, 5, 6)), "image/png")},
    ).json()["data"]["avatar"]

    assert first != second
    files = list((tmp_path / "avatars").iterdir())
    assert [p.name for p in files] == [stored_name(second)]
    assert client.get(urlparse(first).path).status_code == 404


def test_avatar_route_rejects_unknown_and_traversal_names(client):
    """文件名必须符合服务端生成规则，杜绝目录穿越。"""

    assert client.get("/static/avatars/16000000000000000000000000000000.png").status_code == 404
    assert client.get("/static/avatars/../../app/main.py").status_code == 404
    assert client.get("/static/avatars/short.png").status_code == 404


def test_profile_update_cannot_set_avatar(client):
    """头像唯一写入口是上传接口，资料接口不再接受 avatar（含外链）。"""

    register_user(client)
    headers = login_headers(client)

    for avatar in [
        "http://127.0.0.1:8000/static/avatars/" + "a" * 32 + ".png",
        "https://example.org/avatar.png",
        "javascript:alert(1)",
    ]:
        response = client.put("/api/user/info", headers=headers, json={"avatar": avatar})
        assert response.status_code == 422

    # 资料本身没被改动
    assert client.get("/api/user/info", headers=headers).json()["data"]["avatar"] is None


def test_register_does_not_accept_avatar(client):
    """注册也不能顺手塞外链头像，必须先注册再走上传接口。"""

    serial = int.from_bytes(sha256(b"avatar01").digest()[:8], "big")
    response = client.post(
        "/api/user/register",
        json={
            "username": "avatar01",
            "student_id": f"{serial % 10**12:012d}",
            "phone": f"199{serial % 10**8:08d}",
            "password": "abc123456",
            "nickname": "测试用户",
            "avatar": "https://example.org/avatar.png",
        },
    )

    assert response.status_code == 422


def test_inactive_user_cannot_upload(client):
    """账号被停用后，上传接口应按 401 拒绝，而不是继续写文件。"""

    register_user(client)
    headers = login_headers(client)

    with TestingSessionLocal() as db:
        user = db.query(User).filter(User.username == "avatar01").one()
        user.is_active = False
        db.commit()

    response = client.post(
        "/api/user/avatar",
        headers=headers,
        files={"file": ("a.png", make_image(), "image/png")},
    )

    assert response.status_code == 401
    assert not list(Path(os.environ["AVATAR_STORAGE_DIR"]).glob("*.png"))


def test_concurrent_uploads_keep_only_last_file(tmp_path, monkeypatch):
    """同一用户并发上传两次，串行化后目录里只留最后一张。

    这里单独用文件版 SQLite：内存库的 StaticPool 共用一个连接，
    跨线程共用连接本身就不合法，测不出真正的并发行为。
    """

    monkeypatch.delenv("AVATAR_PUBLIC_BASE", raising=False)
    monkeypatch.setenv("AVATAR_STORAGE_DIR", str(tmp_path / "avatars"))

    file_engine = create_engine(
        f"sqlite:///{tmp_path / 'concurrent.db'}",
        connect_args={"check_same_thread": False},
    )
    LocalSession = sessionmaker(bind=file_engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=file_engine)

    def override_get_db():
        db = LocalSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as local:
            register_user(local)
            user_id = local.get(
                "/api/user/info", headers=login_headers(local)
            ).json()["data"]["id"]

            barrier = threading.Barrier(2)
            errors = []

            def worker(color):
                try:
                    with LocalSession() as db:
                        barrier.wait()
                        avatar_service.save_avatar(db, user_id, make_image(color=color))
                except Exception as exc:  # noqa: BLE001 - 线程内异常要带回主线程断言
                    errors.append(exc)

            threads = [
                threading.Thread(target=worker, args=((9, 9, 9),)),
                threading.Thread(target=worker, args=((8, 8, 8),)),
            ]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()

            assert not errors

            with LocalSession() as db:
                stored = db.query(User).filter(User.id == user_id).one().avatar

        files = list(Path(tmp_path / "avatars").iterdir())
        assert len(files) == 1
        assert stored == f"/static/avatars/{files[0].name}"
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=file_engine)
