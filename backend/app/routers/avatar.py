"""头像文件读取。只暴露本服务按规则生成的文件名。"""

from fastapi import APIRouter
from fastapi.responses import FileResponse

from app.core.avatar import URL_PREFIX
from app.services import avatar_service

router = APIRouter(prefix=URL_PREFIX, tags=["头像文件"])


@router.get("/{filename}", summary="读取头像文件")
def read_avatar(filename: str) -> FileResponse:
    """按文件名返回头像。文件名由服务端随机生成，内容不会随用户变化。"""

    path = avatar_service.resolve_stored_file(filename)
    return FileResponse(
        path,
        # 文件名随机且内容不可变（换头像换名字），加 immutable 让浏览器不再回源校验。
        headers={"Cache-Control": "public, max-age=86400, immutable"},
    )
