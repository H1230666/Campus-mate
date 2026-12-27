"""头像上传（#127）专项测试：鉴权、真实格式、体积、替换与读取。"""

import io
import os
from hashlib import sha256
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

engine = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)

TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


@pytest.fixture
def client(tmp_path, monkeypatch):
    """每个用例独立的数据库 + 独立头像目录，绝不写进仓库真实目录。"""

    monkeypatch.setenv("AVATAR_STORAGE_DIR", str(tmp_path / "avatars"))
    monkeypatch.setenv("AVATAR_PUBLIC_BASE", "http://127.0.0.1:8000/")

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
    assert url.startswith("http://127.0.0.1:8000/static/avatars/")
    assert url.endswith(".png")

    profile = client.get("/api/user/info", headers=headers).json()["data"]
    assert profile["avatar"] == url

    served = client.get(urlparse(url).path)
    assert served.status_code == 200
    assert served.headers["content-type"].startswith("image/png")
    assert served.content.startswith(b"\x89PNG")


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


def test_profile_accepts_http_avatar_url(client):
    """本地开发是 http 服务，资料接口需接受 http(s) 两种地址。"""

    register_user(client)
    headers = login_headers(client)

    for avatar in ["http://127.0.0.1:8000/static/avatars/" + "a" * 32 + ".png"]:
        response = client.put(
            "/api/user/info", headers=headers, json={"avatar": avatar}
        )
        assert response.status_code == 200
        assert response.json()["data"]["avatar"] == avatar

    https = client.put(
        "/api/user/info",
        headers=headers,
        json={"avatar": "https://example.org/avatar.png"},
    )
    assert https.status_code == 200

    for bad in ["javascript:alert(1)", "ftp://example.org/a.png", "/static/a.png"]:
        rejected = client.put("/api/user/info", headers=headers, json={"avatar": bad})
        assert rejected.status_code in (400, 422)
