"""业务接口使用用户 JWT，历史测试夹具仅在 test 下允许。"""

import os

from fastapi import Depends, Header, HTTPException
from sqlalchemy.orm import Session

from app.core.security import get_current_user_id as decode_user_id
from app.db.session import get_db
from app.repositories.user_repo import get_user_by_id

#: 401 必须带 challenge 头，客户端才知道要改用 ``Authorization: Bearer``。
_AUTH_CHALLENGE = {"WWW-Authenticate": "Bearer"}


async def get_current_user_id(
    authorization: str | None = Header(default=None),
    x_user_id: int | None = Header(default=None, alias="X-User-Id"),
    db: Session = Depends(get_db),
) -> int:
    if authorization is None and os.getenv("APP_ENV") == "test" and x_user_id and x_user_id > 0:
        return x_user_id
    if not authorization:
        raise HTTPException(status_code=401, detail="未登录，请先登录", headers=_AUTH_CHALLENGE)
    user_id = await decode_user_id(authorization)
    user = get_user_by_id(db, user_id)
    if user is None or not user.is_active:
        raise HTTPException(status_code=401, detail="请重新登录", headers=_AUTH_CHALLENGE)
    return user_id


async def get_optional_user_id(
    authorization: str | None = Header(default=None),
    x_user_id: int | None = Header(default=None, alias="X-User-Id"),
    db: Session = Depends(get_db),
) -> int | None:
    """公开详情沿用主线账号校验；未登录或账号失效时仍可匿名查看。"""
    try:
        return await get_current_user_id(authorization, x_user_id, db)
    except HTTPException as exc:
        if exc.status_code != 401:
            raise
        return None
