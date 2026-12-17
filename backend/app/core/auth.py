"""登录态依赖：JWT Bearer 优先，开发/测试环境兼容 X-User-Id。

#109 合入后小程序登录页写入的是 ``token``；#111 计划把全部写接口切到
``Authorization: Bearer <token>``。为避免两套身份来源并存导致“只有 token 的
用户被当成匿名”（评审 #103 指出的问题），本模块统一收口：

1. 请求带 ``Authorization: Bearer <token>`` 时，按 JWT 校验并返回 user_id；
   token 无效/过期一律 401（带 ``WWW-Authenticate: Bearer``），不静默降级；
2. 没有 Authorization 头时，dev/test 环境允许 ``X-User-Id`` 临时身份，
   保持历史联调脚本与已有测试可用；生产环境直接 401；
3. ``get_optional_user_id`` 供详情页这类“可选查看者”接口使用：
   token 无效时按匿名处理，不阻断公开读接口。
"""

import os

from fastapi import Header, HTTPException, status

from app.core.security import verify_access_token

APP_ENV = os.getenv("APP_ENV", "dev").strip().lower()
_DEV_ENVS = ("dev", "test")


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


def _extract_bearer(authorization: str | None) -> str | None:
    """取出 Bearer token；没有 Authorization 头返回 ``None``。"""
    if not authorization or not authorization.strip():
        return None
    parts = authorization.split()
    if len(parts) != 2 or parts[0].lower() != "bearer":
        raise _unauthorized("Authorization 头格式应为 Bearer <token>")
    return parts[1]


def _user_id_from_token(token: str) -> int | None:
    subject = verify_access_token(token, expected_type="user_id")
    if subject is None:
        return None
    try:
        user_id = int(subject)
    except (TypeError, ValueError):
        return None
    return user_id if user_id > 0 else None


def _user_id_from_header(x_user_id: int | None) -> int | None:
    if x_user_id is None or x_user_id <= 0:
        return None
    return x_user_id


def _active_user_id(user_id: int) -> int | None:
    """校验 token 对应的账号仍存在且启用。

    评审 #103 指出：只验签不查账号状态时，停用或已删除账号的旧令牌仍能报名。
    这里与 #109 / #111 的资料接口保持一致，停用账号按未登录处理。
    """
    from app.db.session import SessionLocal
    from app.repositories import user_repo

    with SessionLocal() as db:
        user = user_repo.get_user_by_id(db, user_id)
        if user is None or not user.is_active:
            return None
        return user.id


def get_current_user_id(
    authorization: str | None = Header(default=None),
    x_user_id: int | None = Header(default=None, alias="X-User-Id"),
) -> int:
    """获取当前登录用户 id；未登录 / token 失效返回 401。"""
    token = _extract_bearer(authorization)
    if token is not None:
        user_id = _user_id_from_token(token)
        if user_id is None:
            raise _unauthorized("token 无效或已过期，请重新登录")
        active_id = _active_user_id(user_id)
        if active_id is None:
            raise _unauthorized("账号已停用或不存在，请重新登录")
        return active_id

    if APP_ENV in _DEV_ENVS:
        user_id = _user_id_from_header(x_user_id)
        if user_id is not None:
            return user_id
        raise _unauthorized("未登录：缺少 Authorization: Bearer <token>")

    raise _unauthorized("未登录，请先登录")


def get_optional_user_id(
    authorization: str | None = Header(default=None),
    x_user_id: int | None = Header(default=None, alias="X-User-Id"),
) -> int | None:
    """可选查看者：无法识别身份时返回 ``None``，不阻断公开接口。"""
    try:
        token = _extract_bearer(authorization)
    except HTTPException:
        return None

    if token is not None:
        user_id = _user_id_from_token(token)
        if user_id is None:
            return None
        # 停用账号按匿名处理：公开读接口不报错，但不再带 joined 身份。
        return _active_user_id(user_id)

    if APP_ENV in _DEV_ENVS:
        return _user_id_from_header(x_user_id)
    return None
