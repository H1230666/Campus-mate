"""用户业务逻辑层。"""

from sqlalchemy.orm import Session

from app.core.security import create_access_token
from app.models.user import User
from app.repositories import user_repo
from app.schemas.user_schema import UserCreate, UserUpdate
from pwdlib import PasswordHash

password_hash = PasswordHash.recommended()


def register_user(db: Session, payload: UserCreate) -> User:
    """用户注册。"""

    # 检查用户名是否已经存在
    existing_user = user_repo.get_user_by_username(
        db, payload.username
    )

    if existing_user:
        raise ValueError("用户名已存在")

    # 密码哈希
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

    return user_repo.create_user(db, user)


def login_user(db: Session, username: str, password: str) -> dict:
    """用户登录。"""

    user = user_repo.get_user_by_username(db, username)

    if user is None:
        raise ValueError("用户名或密码错误")

    if not user.is_active:
        raise ValueError("账号已停用")

    if not password_hash.verify(password, user.password_hash):
        raise ValueError("用户名或密码错误")

    # 使用数据库用户 ID 作为 JWT 身份标识
    token = create_access_token(str(user.id))

    return {
        "access_token": token,
        "token_type": "bearer",
        "user": user,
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

    update_data = payload.model_dump(exclude_unset=True)

    for field, value in update_data.items():
        setattr(user, field, value)

    return user_repo.update_user(db, user)