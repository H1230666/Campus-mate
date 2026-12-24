"""用户数据访问层。"""

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, load_only

from app.models.user import User

# 与资料响应及停用检查保持一致，避免序列化时逐列触发额外查询。
_PROFILE = (
    User.id,
    User.username,
    User.nickname,
    User.avatar,
    User.phone,
    User.interest_tag,
    User.create_time,
    User.update_time,
    User.is_active,
)


def username_exists(db: Session, username: str) -> bool:
    """注册预检只取主键，最终仍由唯一索引处理并发注册。"""
    return db.query(User.id).filter(User.username == username).first() is not None


def get_user_by_username(db: Session, username: str) -> User | None:
    """根据用户名查询用户。"""
    return (
        db.query(User)
        .options(load_only(*_PROFILE, User.password_hash))
        .filter(User.username == username)
        .first()
    )


def get_user_by_id(db: Session, user_id: int) -> User | None:
    """根据用户 ID 查询用户。"""
    return db.query(User).options(load_only(*_PROFILE)).filter(User.id == user_id).first()


def get_user_by_openid(db: Session, openid: str) -> User | None:
    """根据微信 openid 查询用户。"""
    return db.query(User).options(load_only(*_PROFILE)).filter(User.openid == openid).first()


def create_user(db: Session, user: User) -> User:
    """新增用户，发生唯一约束冲突时回滚事务。"""
    try:
        db.add(user)
        db.commit()
        db.refresh(user)
        return user
    except IntegrityError:
        db.rollback()
        raise


def update_user(db: Session, user: User) -> User:
    """更新用户信息，失败时回滚事务。"""
    try:
        db.commit()
        db.refresh(user)
        return user
    except Exception:
        db.rollback()
        raise
