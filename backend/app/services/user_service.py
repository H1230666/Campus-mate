"""用户业务逻辑层。"""

from pwdlib import PasswordHash
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import BusinessException, ErrorCode
from app.core.security import create_access_token
from app.models.user import User
from app.repositories import user_repo
from app.schemas.user_schema import UserCreate, UserResponse, UserUpdate

password_hash = PasswordHash.recommended()


def register_user(db: Session, payload: UserCreate) -> User:
    """用户注册。"""

    # 检查用户名是否已经存在
    existing_user = user_repo.get_user_by_username(
        db,
        payload.username,
    )

    if existing_user:
        raise BusinessException(
            ErrorCode.BAD_REQUEST,
            "用户名已存在",
        )

    # 密码哈希，数据库不保存明文密码
    hashed_password = password_hash.hash(payload.password)

    # 创建用户
    user = User(
        username=payload.username,
        password_hash=hashed_password,
        nickname=payload.nickname or payload.username,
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
            "用户名或其他唯一字段已存在",
        ) from None


def login_user(db: Session, username: str, password: str) -> dict:
    """用户登录。"""

    user = user_repo.get_user_by_username(db, username)

    if user is None:
        raise BusinessException(
            ErrorCode.UNAUTHORIZED,
            "用户名或密码错误",
        )

    # 检查账号状态
    if not user.is_active:
        raise BusinessException(
            ErrorCode.UNAUTHORIZED,
            "账号已停用",
        )

    # 验证密码
    if not password_hash.verify(password, user.password_hash):
        raise BusinessException(
            ErrorCode.UNAUTHORIZED,
            "用户名或密码错误",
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


def get_user_profile(db: Session, user_id: int) -> User | None:
    """查询用户个人资料。"""

    return user_repo.get_user_by_id(db, user_id)


def update_user_profile(
    db: Session,
    user_id: int,
    payload: UserUpdate,
) -> User | None:
    """修改用户个人资料。"""

    user = user_repo.get_user_by_id(db, user_id)

    if user is None:
        return None

    # 只更新请求中明确提供的字段
    update_data = payload.model_dump(exclude_unset=True)

    for field, value in update_data.items():
        setattr(user, field, value)

    return user_repo.update_user(db, user)