"""用户认证与个人信息接口。"""

import os

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.security import (
    create_access_token,
    get_current_user_id,
)
from app.db.session import get_db
from app.schemas.user_auth_schema import LoginRequest, WxLoginRequest
from app.schemas.user_schema import UserCreate, UserResponse, UserUpdate
from app.services import user_service

router = APIRouter(prefix="/api/user", tags=["用户认证模块"])

# 微信 Mock 登录仅在开发环境开放
MOCK_WX_LOGIN = os.getenv("APP_ENV", "dev").strip().lower() == "dev"


@router.post("/register", summary="账号注册")
def register(
    payload: UserCreate,
    db: Session = Depends(get_db),
) -> dict:
    """注册新用户。"""

    user = user_service.register_user(db, payload)

    return {
        "code": 200,
        "msg": "注册成功",
        "data": UserResponse.model_validate(user).model_dump(),
    }


@router.post("/login", summary="账号密码登录")
def login(
    payload: LoginRequest,
    db: Session = Depends(get_db),
) -> dict:
    """账号密码登录。"""

    result = user_service.login_user(
        db,
        payload.username,
        payload.password,
    )

    return {
        "code": 200,
        "msg": "登录成功",
        "data": {
            "access_token": result["access_token"],
            "token_type": result["token_type"],
            "user": UserResponse.model_validate(
                result["user"]
            ).model_dump(),
        },
    }


@router.post("/wx-login", summary="微信小程序授权登录")
async def wx_login(req: WxLoginRequest) -> dict:
    """开发环境 Mock 微信登录。"""

    if not MOCK_WX_LOGIN:
        raise HTTPException(
            status_code=status.HTTP_501_NOT_IMPLEMENTED,
            detail="微信登录尚未接入 jscode2session，暂不可用",
        )

    # TODO(#2): 接入微信 jscode2session
    openid = req.code

    return {
        "code": 200,
        "msg": "登录成功",
        "data": {
            "token": create_access_token(
                subject=openid,
                token_type="openid",
            ),
            "openid": openid,
        },
    }


@router.get("/info", summary="获取个人信息（需登录）")
def get_user_info(
    user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
) -> dict:
    """获取当前登录用户的个人资料。"""

    user = user_service.get_user_profile(db, user_id)

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="用户不存在",
        )

    return {
        "code": 200,
        "msg": "查询成功",
        "data": UserResponse.model_validate(user).model_dump(),
    }


@router.put("/info", summary="修改个人信息（需登录）")
def update_user_info(
    update_data: UserUpdate,
    user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
) -> dict:
    """修改当前登录用户自己的个人资料。"""

    user = user_service.update_user_profile(
        db,
        user_id,
        update_data,
    )

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="用户不存在",
        )

    return {
        "code": 200,
        "msg": "用户信息修改成功",
        "data": UserResponse.model_validate(user).model_dump(),
    }