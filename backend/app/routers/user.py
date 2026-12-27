"""用户认证与个人信息接口。"""

import os

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.core.avatar import max_bytes
from app.core.security import get_current_user_id
from app.db.session import get_db
from app.schemas.user_auth_schema import LoginRequest, WxLoginRequest
from app.schemas.user_schema import ProfileUpdateRequest, UserCreate, UserResponse
from app.services import avatar_service, user_service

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
        payload.account or payload.username,
        payload.password,
        use_bound_account=payload.account is not None,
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
async def wx_login(
    req: WxLoginRequest,
    db: Session = Depends(get_db),
) -> dict:
    """开发环境 Mock 微信登录。"""

    if not MOCK_WX_LOGIN:
        raise HTTPException(
            status_code=status.HTTP_501_NOT_IMPLEMENTED,
            detail="微信登录尚未接入 jscode2session，暂不可用",
        )

    # TODO(#2): 后续接入微信 jscode2session 获取真实 openid
    openid = req.code

    # 查询或创建微信用户，统一使用数据库用户 ID 登录
    result = user_service.login_or_register_wx_user(db, openid)

    return {
        "code": 200,
        "msg": "登录成功",
        "data": {
            "access_token": result["access_token"],
            "token_type": result["token_type"],
            "user": result["user"].model_dump(),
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
    update_data: ProfileUpdateRequest,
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


@router.post("/avatar", summary="上传头像（需登录）")
async def upload_avatar(
    file: UploadFile = File(..., description="JPG/PNG/WEBP，不超过 2MB"),
    user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
) -> dict:
    """上传并立即生效：只允许改自己的头像，返回持久化后的绝对地址。"""

    # 多读 1 字节即可判断是否超限，不把超大文件整个读进内存。
    raw = await file.read(max_bytes() + 1)
    avatar_url = avatar_service.save_avatar(db, user_id, raw)

    return {
        "code": 200,
        "msg": "头像上传成功",
        "data": {"avatar": avatar_url},
    }
