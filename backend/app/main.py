"""FastAPI 应用入口。

启动时建表（幂等）并拉起「过期邀约自动结束」后台任务（issue #32）。
建表放在模块导入阶段，保证 TestClient 不以上下文管理器启动时也能直接跑。
"""

import asyncio
import contextlib
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.core.exception_handler import register_exception_handler
from app.db import init_db
from app.routers import draft, join, publish, square, status, user
from app.services import invitation_expiry


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """应用生命周期：启动到期扫描任务，关闭时优雅停止。"""
    stop = asyncio.Event()
    task: asyncio.Task[None] | None = None
    if invitation_expiry.is_enabled():
        task = asyncio.create_task(invitation_expiry.run_expiry_loop(stop))
    try:
        yield
    finally:
        stop.set()
        if task is not None:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task


init_db()

app = FastAPI(title="Campus-mate API", version="0.1.0-alpha", lifespan=lifespan)

# 统一错误响应体：业务异常 / 校验异常 / HTTP 异常 / 未捕获异常
register_exception_handler(app)

# 注意注册顺序：/api/invitations/draft 必须先于 /api/invitations/{invitation_id}，
# 否则 "draft" 会被详情接口当成路径参数匹配。
app.include_router(publish.router)
app.include_router(draft.router)
app.include_router(square.router)
app.include_router(join.router)
app.include_router(status.router)
app.include_router(user.router)


@app.get("/health", tags=["meta"])
def health() -> dict:
    return {"status": "ok"}
