"""头像上传：真实格式校验、重编码落盘与旧文件替换。"""

import io
import re
import threading
import uuid
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy.orm import Session

from app.core import avatar as avatar_cfg
from app.core.avatar import ALLOWED_FORMATS, MAX_PIXELS, MAX_SIDE, URL_PREFIX
from app.core.exceptions import BusinessException, ErrorCode
from app.repositories import user_repo

#: 只允许删除本服务生成的文件名，避免历史数据里的任意路径被当成文件删掉。
_STORED_NAME = re.compile(r"[0-9a-f]{32}\.(?:jpg|png|webp)")

#: 同一用户的两次并发上传会各自读到旧的 avatar，导致后写者留孤儿文件。
#: 单进程部署下用一把锁把「落盘 + 更新 + 删旧」串起来，避免孤儿文件。
_WRITE_LOCK = threading.Lock()

_FORMAT_HINT = "图片格式不正确，请选择 JPG/PNG/WEBP 图片"


def _readable_size(limit: int) -> str:
    """把字节数换成用户能看懂的说法。"""

    if limit % (1024 * 1024) == 0:
        return f"{limit // (1024 * 1024)}MB"
    return f"{limit // 1024}KB"


def _decode(raw: bytes) -> tuple[bytes, str]:
    """校验并重编码图片，返回 (新字节, 扩展名)。

    重编码顺带做了三件事：丢掉 EXIF（可能带定位和机型）、去掉尾部追加的
    非图片数据、把超大头像压到 ``MAX_SIDE`` 以内。
    """

    limit = avatar_cfg.max_bytes()
    if not raw:
        raise BusinessException(ErrorCode.BAD_REQUEST, "请选择头像图片")
    if len(raw) > limit:
        raise BusinessException(
            ErrorCode.BAD_REQUEST,
            f"头像图片不能超过 {_readable_size(limit)}",
        )

    try:
        with Image.open(io.BytesIO(raw)) as probe:
            fmt = (probe.format or "").upper()
            width, height = probe.size
            probe.verify()
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError, Image.DecompressionBombError):
        raise BusinessException(ErrorCode.BAD_REQUEST, _FORMAT_HINT) from None

    if fmt not in ALLOWED_FORMATS:
        raise BusinessException(ErrorCode.BAD_REQUEST, _FORMAT_HINT)

    if width <= 0 or height <= 0 or width * height > MAX_PIXELS:
        raise BusinessException(
            ErrorCode.BAD_REQUEST,
            "图片尺寸过大，请选择 4000 万像素以内的图片",
        )

    try:
        with Image.open(io.BytesIO(raw)) as source:
            image = ImageOps.exif_transpose(source)
            image.thumbnail((MAX_SIDE, MAX_SIDE), Image.LANCZOS)
            buffer = io.BytesIO()
            if fmt == "JPEG":
                image.convert("RGB").save(
                    buffer, format="JPEG", quality=85, optimize=True
                )
            elif fmt == "PNG":
                if image.mode not in ("RGB", "RGBA", "L", "LA"):
                    image = image.convert("RGBA")
                image.save(buffer, format="PNG", optimize=True)
            else:
                image.convert("RGB").save(
                    buffer, format="WEBP", quality=85, method=4
                )
    except (UnidentifiedImageError, OSError, ValueError):
        raise BusinessException(ErrorCode.BAD_REQUEST, _FORMAT_HINT) from None

    return buffer.getvalue(), ALLOWED_FORMATS[fmt]


def _remove_previous(url: str | None) -> None:
    """尽量删除被替换掉的旧头像文件；删不掉不影响本次请求结果。"""

    if not url:
        return
    name = url.rstrip("/").rsplit("/", 1)[-1]
    if not _STORED_NAME.fullmatch(name):
        return
    path = Path(avatar_cfg.storage_dir()) / name
    try:
        path.unlink(missing_ok=True)
    except OSError:
        pass


def save_avatar(db: Session, user_id: int, raw: bytes) -> str:
    """保存头像并更新当前用户，返回落库的相对路径。

    库里存 ``/static/avatars/<name>`` 而不是绝对地址：真机访问时 host 是局域网
    IP，换域名后历史记录也不该失效，绝对地址统一在出参时按请求拼。
    """

    user = user_repo.get_user_by_id(db, user_id)
    if user is None:
        raise BusinessException(ErrorCode.NOT_FOUND, "用户不存在")
    if not user.is_active:
        raise BusinessException(ErrorCode.UNAUTHORIZED, "账号已停用")

    data, suffix = _decode(raw)

    # 文件名与用户无关、随机生成：避免猜出他人头像地址，也避免覆盖同名文件。
    filename = f"{uuid.uuid4().hex}{suffix}"
    relative = f"{URL_PREFIX}/{filename}"
    directory = Path(avatar_cfg.storage_dir())
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / filename

    # 先结束前面那次只读查询的事务：并发请求各自持有 SQLite 共享锁时，
    # 写事务会互相等待直到超时；放锁后再排队，锁的持有窗口只剩真正写库那段。
    db.rollback()

    with _WRITE_LOCK:
        # 拿到锁后再读一次旧值：并发上传时另一个请求可能刚改过 avatar，
        # 用会话里的旧快照会把刚写入的文件漏删，留下孤儿文件。
        db.refresh(user)
        path.write_bytes(data)
        previous = user.avatar
        user.avatar = relative
        try:
            user_repo.update_user(db, user)
        except Exception:
            path.unlink(missing_ok=True)
            raise
        _remove_previous(previous)

    return relative


def resolve_stored_file(filename: str) -> Path:
    """读取头像文件名对应的磁盘路径，非法文件名直接当成不存在。"""

    if not _STORED_NAME.fullmatch(filename):
        raise BusinessException(ErrorCode.NOT_FOUND, "头像不存在")
    path = Path(avatar_cfg.storage_dir()) / filename
    if not path.is_file():
        raise BusinessException(ErrorCode.NOT_FOUND, "头像不存在")
    return path
