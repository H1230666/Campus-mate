"""FastAPI 应用入口。"""

import os

from fastapi import FastAPI

from app.core.exception_handler import register_exception_handler
from app.db.seed import seed_demo_data
from app.db.session import APP_ENV, SessionLocal, init_db
from app.repositories.invitation_repo import cleanup_expired_drafts
from app.routers import avatar, community, draft, join, publish, square, status, user
from app.services.expiry_service import (
    expire_due_invitations,
    start_expiry_scheduler,
)

# 启动即建表并写入演示数据：MySQL 下首次启动即可用，SQLite 下零配置
init_db()
with SessionLocal() as _db:
    seed_demo_data(_db)
# 启动时清理超过 14 天未更新的草稿（#23）
cleanup_expired_drafts()
# 启动时先扫描一次到期邀约，再按间隔后台扫描（#90；测试环境不启动线程）
expire_due_invitations()
if APP_ENV != "test":
    start_expiry_scheduler(int(os.getenv("INVITATION_EXPIRY_INTERVAL_SECONDS", "300")))

app = FastAPI(title="Campus-mate API", version="0.2.0-beta")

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
# 头像文件（#127）：只按服务端生成的文件名返回，不接受任意路径
app.include_router(avatar.router)
app.include_router(community.router)


@app.get("/health", tags=["meta"])
def health() -> dict:
    return {"status": "ok"}
