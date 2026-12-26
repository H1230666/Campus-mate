"""JWT 签发与登录态校验。"""

import os
import secrets
from datetime import UTC, datetime, timedelta

from fastapi import Header, HTTPException, status
from jose import JWTError, jwt

APP_ENV = os.getenv("APP_ENV", "dev").strip().lower()
MIN_SECRET_LENGTH = 32


def _load_secret_key() -> str:
    """读取 JWT 签名密钥。"""
    secret = (os.getenv("AUTH_SECRET") or "").strip()

    if not secret:
        if APP_ENV == "dev":
            return secrets.token_urlsafe(48)  # 仅本地开发，重启后旧令牌失效
        raise RuntimeError("AUTH_SECRET 未配置")

    if len(secret) < MIN_SECRET_LENGTH:
        raise RuntimeError(
            f"AUTH_SECRET 至少需要 {MIN_SECRET_LENGTH} 位"
        )

    return secret


SECRET_KEY = _load_secret_key()
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = int(
    os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "120")
)


def create_access_token(
    subject: str,
    token_type: str = "openid",
) -> str:
    """签发 JWT，区分数据库用户 ID 和微信 openid。"""
    expire = datetime.now(UTC) + timedelta(
        minutes=ACCESS_TOKEN_EXPIRE_MINUTES
    )

    payload = {
        "sub": subject,
        "type": token_type,
        "exp": expire,
    }

    return jwt.encode(
        payload,
        SECRET_KEY,
        algorithm=ALGORITHM,
    )


def verify_access_token(
    token: str,
    expected_type: str | None = None,
) -> str | None:
    """校验 JWT，并验证身份类型。"""
    try:
        payload = jwt.decode(
            token,
            SECRET_KEY,
            algorithms=[ALGORITHM],
            options={"require_exp": True},
        )
    except JWTError:
        return None

    subject = payload.get("sub")

    if not subject:
        return None

    if expected_type and payload.get("type") != expected_type:
        return None

    return str(subject)


def _extract_token(authorization: str | None) -> str:
    """提取 Bearer Token。"""

    if not authorization or not authorization.strip():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="未携带 token，请先登录",
            headers={"WWW-Authenticate": "Bearer"},
        )

    parts = authorization.split()

    if len(parts) != 2 or parts[0].lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authorization 头格式应为 Bearer <token>",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return parts[1]


async def get_current_user_id(
    authorization: str | None = Header(default=None),
) -> int:
    """获取当前登录用户的数据库 ID。"""

    token = _extract_token(authorization)
    subject = verify_access_token(token, expected_type="user_id")

    if subject is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="token 无效或已过期，请重新登录",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        user_id = int(subject)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="token 用户标识无效",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not 0 < user_id <= 2147483647:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="token 用户标识无效",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return user_id


async def get_current_user_openid(
    authorization: str | None = Header(default=None),
) -> str:
    """获取微信登录用户的 openid。"""

    token = _extract_token(authorization)
    openid = verify_access_token(token, expected_type="openid")

    if openid is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="token 无效或已过期，请重新登录",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return openid
