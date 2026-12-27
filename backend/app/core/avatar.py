"""头像上传的存储与访问配置。

之所以把配置读成函数而不是模块常量：测试通过 ``monkeypatch.setenv``
把存储目录指到临时目录，若在导入时求值，测试就会写进仓库的真实目录。
"""

import os
from pathlib import Path

#: 头像对外路径前缀，与 ``app.routers.avatar`` 的路由前缀保持一致。
URL_PREFIX = "/static/avatars"

#: 没有请求上下文（脚本、测试直调）时的兜底前缀。
DEFAULT_PUBLIC_BASE = "http://127.0.0.1:8000"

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


def public_base(request=None) -> str:
    """头像对外地址的前缀。

    优先级：``AVATAR_PUBLIC_BASE`` 显式配置 > 本次请求的 host > 本地默认值。

    数据库只存相对路径（``/static/avatars/<name>``），绝对地址在出参时现拼：
    模拟器、真机、局域网、域名换绑都能自动对上，历史记录也不会因为换地址失效。
    显式配置用于反向代理改写 host 的场景，此时以配置为准。
    """

    base = (os.getenv("AVATAR_PUBLIC_BASE") or "").strip()
    if base:
        return base.rstrip("/")
    if request is not None:
        return str(request.base_url).rstrip("/")
    return DEFAULT_PUBLIC_BASE


def public_url(path: str | None, request=None) -> str | None:
    """把库里的头像值转成对外可访问地址。

    相对路径现拼绝对地址；历史绝对地址与外链原样返回，不做改写。
    """

    if not path:
        return path
    if path.startswith("/"):
        return f"{public_base(request)}{path}"
    return path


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
