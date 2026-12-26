"""用户业务逻辑层。"""

import hashlib
import secrets

from pwdlib import PasswordHash
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import BusinessException, ErrorCode
from app.core.security import create_access_token
from app.core.user_identity import PHONE_PATTERN, is_student_id
from app.models.user import User
from app.repositories import user_repo
from app.schemas.user_schema import UserCreate, UserResponse, UserUpdate

password_hash = PasswordHash.recommended()


def register_user(db: Session, payload: UserCreate) -> User:
    """用户注册。"""

    # 不将学号/手机号直接作为用户名，避免对外展示时泄露隐私。
    username = payload.username or f"u_{secrets.token_hex(8)}"
    if user_repo.username_exists(db, username):
        raise BusinessException(
            ErrorCode.BAD_REQUEST,
            "用户名已存在",
        )

    if user_repo.get_user_by_student_id(db, payload.student_id):
        raise BusinessException(ErrorCode.BAD_REQUEST, "学号已绑定")
    if user_repo.get_user_by_phone(db, payload.phone):
        raise BusinessException(ErrorCode.BAD_REQUEST, "手机号已绑定")

    # 密码哈希，数据库不保存明文密码
    hashed_password = password_hash.hash(payload.password)

    # 创建用户
    user = User(
        username=username,
        student_id=payload.student_id,
        password_hash=hashed_password,
        nickname=payload.nickname,
        phone=payload.phone,
        avatar=payload.avatar,
        is_active=True,
    )

    # 保存用户，处理数据库唯一约束冲突
    try:
        return user_repo.create_user(db, user)
    except IntegrityError:
        raise BusinessException(
            ErrorCode.BAD_REQUEST,
            "学号、手机号或用户名已绑定，请检查后重试",
        ) from None


def login_user(
    db: Session, username: str, password: str, *, use_bound_account: bool = False
) -> dict:
    """按学号/手机号或旧用户名查找账号，JWT 始终使用同一个用户 ID。"""

    if use_bound_account and PHONE_PATTERN.fullmatch(username):
        user = user_repo.get_user_by_phone(db, username)
        # 旧账号联系人号码不代表完成绑定，不用于手机号登录。
        if user is not None and not user.student_id:
            user = None
    elif use_bound_account and is_student_id(username):
        user = user_repo.get_user_by_student_id(db, username)
        if user is not None and not user.phone:
            user = None
    else:
        user = user_repo.get_user_by_username(db, username)

    if user is None:
        raise BusinessException(ErrorCode.UNAUTHORIZED, "账号不存在")

    if not user.is_active:
        raise BusinessException(
            ErrorCode.UNAUTHORIZED,
            "账号已停用",
        )

    # 验证密码
    if not password_hash.verify(password, user.password_hash):
        raise BusinessException(
            ErrorCode.UNAUTHORIZED,
            "密码错误",
        )

    # 使用数据库用户 ID 作为 JWT 身份标识
    token = create_access_token(
        str(user.id),
        token_type="user_id",
    )

    # 过滤密码哈希等敏感字段
    safe_user = UserResponse.model_validate(user)

    return {
        "access_token": token,
        "token_type": "bearer",
        "user": safe_user,
    }


def login_or_register_wx_user(db: Session, openid: str) -> dict:
    """微信用户登录，不存在时自动注册。"""

    # 根据 openid 查询已有用户
    user = user_repo.get_user_by_openid(db, openid)

    if user is None:
        # 根据 openid 生成稳定且唯一性较高的用户名
        openid_hash = hashlib.sha256(
            openid.encode("utf-8")
        ).hexdigest()[:16]

        username = f"wx_{openid_hash}"

        # 自动创建微信用户
        user = User(
            username=username,
            password_hash=password_hash.hash(
                secrets.token_urlsafe(32)
            ),
            openid=openid,
            nickname="微信用户",
            is_active=True,
        )

        try:
            user = user_repo.create_user(db, user)

        except IntegrityError:
            # 并发登录时，其他请求可能已经创建了该用户
            user = user_repo.get_user_by_openid(db, openid)

            if user is None:
                raise BusinessException(ErrorCode.BAD_REQUEST, "微信账号冲突") from None

    # 检查账号状态
    if not user.is_active:
        raise BusinessException(
            ErrorCode.UNAUTHORIZED,
            "账号已停用",
        )

    # 微信用户同样使用数据库 ID 签发 JWT
    token = create_access_token(
        str(user.id),
        token_type="user_id",
    )

    safe_user = UserResponse.model_validate(user)

    return {
        "access_token": token,
        "token_type": "bearer",
        "user": safe_user,
    }


def get_user_profile(db: Session, user_id: int) -> User | None:
    """查询用户个人资料。"""

    user = user_repo.get_user_by_id(db, user_id)
    if user is not None and not user.is_active:
        raise BusinessException(ErrorCode.UNAUTHORIZED, "账号已停用")
    return user


def update_user_profile(
    db: Session,
    user_id: int,
    payload: UserUpdate,
) -> User | None:
    """修改用户个人资料。"""

    user = get_user_profile(db, user_id)

    if user is None:
        return None

    # 只更新请求中明确提供的字段
    update_data = payload.model_dump(exclude_unset=True)

    if payload.interest_tags is not None:
        update_data["interest_tag"] = ",".join(payload.interest_tags)
    if not update_data:
        raise BusinessException(ErrorCode.BAD_REQUEST, "请至少填写一项资料")

    if "nickname" in update_data and update_data["nickname"] is None:
        raise BusinessException(ErrorCode.BAD_REQUEST, "昵称不能为空")

    if "phone" in update_data:
        if user.student_id is not None and update_data["phone"] != user.phone:
            raise BusinessException(ErrorCode.BAD_REQUEST, "绑定手机号不能通过资料编辑修改")
        if update_data["phone"] == user.phone:
            update_data.pop("phone")
        elif update_data["phone"] is not None:
            existing = user_repo.get_user_by_phone(db, update_data["phone"])
            if existing is not None and existing.id != user.id:
                raise BusinessException(ErrorCode.BAD_REQUEST, "手机号已绑定")

    for field, value in update_data.items():
        setattr(user, field, value)

    try:
        return user_repo.update_user(db, user)
    except IntegrityError:
        raise BusinessException(ErrorCode.BAD_REQUEST, "手机号已绑定") from None
