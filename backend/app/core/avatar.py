"""头像上传的存储与访问配置。

之所以把配置读成函数而不是模块常量：测试通过 ``monkeypatch.setenv``
把存储目录指到临时目录，若在导入时求值，测试就会写进仓库的真实目录。
"""

import os
from pathlib import Path

#: 头像对外路径前缀，与 ``app.routers.avatar`` 的路由前缀保持一致。
URL_PREFIX = "/static/avatars"

#: 默认上限 2MB，与 #127 的验收要求一致；可用 ``AVATAR_MAX_BYTES`` 覆盖。
DEFAULT_MAX_BYTES = 2 * 1024 * 1024

#: 重编码后的最长边，控制头像体积，避免把手机原图直接对外。
MAX_SIDE = 1024

#: 像素总量上限，防解压炸弹（4000 万像素约等于 8000×5000）。
MAX_PIXELS = 40_000_000

#: 只接受这三种真实格式；GIF/SVG 一律拒绝（动图与脚本注入风险）。
ALLOWED_FORMATS = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp"}


def storage_dir() -> Path:
    """头像落盘目录，默认 ``backend/static/avatars``。"""

    raw = (os.getenv("AVATAR_STORAGE_DIR") or "").strip()
    if raw:
        return Path(raw).expanduser().resolve()
    return Path(__file__).resolve().parents[2] / "static" / "avatars"


def public_base() -> str:
    """拼接对外地址的前缀，默认本地后端地址。"""

    base = (os.getenv("AVATAR_PUBLIC_BASE") or "http://127.0.0.1:8000").strip()
    return base.rstrip("/")


def max_bytes() -> int:
    """单张头像的字节上限。"""

    raw = (os.getenv("AVATAR_MAX_BYTES") or "").strip()
    if not raw:
        return DEFAULT_MAX_BYTES
    try:
        value = int(raw)
    except ValueError:
        return DEFAULT_MAX_BYTES
    return value if value > 0 else DEFAULT_MAX_BYTES
