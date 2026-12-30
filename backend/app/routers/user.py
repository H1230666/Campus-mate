"""用户认证与个人信息接口。"""

import os

from fastapi import (
    APIRouter,
    Depends,
    File,
    HTTPException,
    Request,
    UploadFile,
    status,
)
from sqlalchemy.orm import Session

from app.core import avatar as avatar_cfg
from app.core.avatar import max_bytes
from app.core.security import create_access_token, get_current_user_id
from app.db.session import get_db
from app.schemas.user_auth_schema import LoginRequest, WxLoginRequest
from app.schemas.user_schema import ProfileUpdateRequest, UserCreate, UserResponse
from app.services import avatar_service, phone_auth, user_service

router = APIRouter(prefix="/api/user", tags=["用户认证模块"])

# 微信 Mock 登录仅在开发环境开放
MOCK_WX_LOGIN = os.getenv("APP_ENV", "dev").strip().lower() == "dev"


def _user_payload(user, request: Request, masked: bool = False) -> dict:
    """用户出参统一在这里拼头像地址。

    库里的 avatar 是相对路径，绝对地址按本次请求的 host 现拼：模拟器拿到
    127.0.0.1，真机拿到局域网 IP，配了 ``AVATAR_PUBLIC_BASE`` 则以配置为准。

    ``masked=True`` 用于个人资料接口（GET/PUT /info）：出参不带完整手机号，
    只给 ``phone_masked``。注册/登录仍返回完整 ``phone``，#125/#129 的绑定
    登录契约依赖它。
    """

    if isinstance(user, dict):
        payload = dict(user)
    else:
        response = UserResponse.model_validate(user)
        payload = response.masked_dump() if masked else response.model_dump()
    payload["avatar"] = avatar_cfg.public_url(payload.get("avatar"), request)
    return payload


@router.post("/register", summary="账号注册")
def register(
    payload: UserCreate,
    request: Request,
    db: Session = Depends(get_db),
) -> dict:
    """注册新用户。"""

    user = user_service.register_user(db, payload)

    return {
        "code": 200,
        "msg": "注册成功",
        "data": _user_payload(user, request),
    }


@router.post("/login", summary="账号密码登录")
def login(
    payload: LoginRequest,
    request: Request,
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
            "user": _user_payload(result["user"], request),
        },
    }


@router.post("/phone-code", summary="获取登录或重置密码验证码")
def send_code(payload: phone_auth.SendCode, request: Request, db: Session = Depends(get_db)):
    data = phone_auth.send(db, payload, request)
    return {"code": 200, "msg": "如已绑定该手机号，请查收验证码", "data": data}


@router.post("/code-login", summary="验证码登录")
def code_login(payload: phone_auth.VerifyCode, request: Request, db: Session = Depends(get_db)):
    user = phone_auth.consume(db, payload, "login")
    return {"code": 200, "msg": "登录成功", "data": {
        "access_token": create_access_token(str(user.id), token_type="user_id"),
        "token_type": "bearer",
        "user": _user_payload(user, request, masked=True),
    }}


@router.post("/reset-password", summary="验证绑定手机号并重置密码")
def reset_password(payload: phone_auth.ResetPassword, db: Session = Depends(get_db)):
    phone_auth.consume(db, payload, "reset")
    return {"code": 200, "msg": "密码已重置，请重新登录", "data": {}}


@router.post("/wx-login", summary="微信小程序授权登录")
async def wx_login(
    req: WxLoginRequest,
    request: Request,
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
            "user": _user_payload(result["user"].model_dump(), request),
        },
    }


@router.get("/info", summary="获取个人信息（需登录）")
def get_user_info(
    request: Request,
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
        "data": _user_payload(user, request, masked=True),
    }


@router.put("/info", summary="修改个人信息（需登录）")
def update_user_info(
    update_data: ProfileUpdateRequest,
    request: Request,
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
        "data": _user_payload(user, request, masked=True),
    }


@router.post("/avatar", summary="上传头像（需登录）")
async def upload_avatar(
    request: Request,
    file: UploadFile = File(..., description="JPG/PNG/WEBP，不超过 2MB"),
    user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
) -> dict:
    """上传并立即生效：只允许改自己的头像，返回可访问的绝对地址。"""

    # 多读 1 字节即可判断是否超限，不把超大文件整个读进内存。
    raw = await file.read(max_bytes() + 1)
    stored = avatar_service.save_avatar(db, user_id, raw)

    return {
        "code": 200,
        "msg": "头像上传成功",
        "data": {"avatar": avatar_cfg.public_url(stored, request)},
    }
