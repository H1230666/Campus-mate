"""用户数据访问层。"""

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.user import User


def get_user_by_username(db: Session, username: str) -> User | None:
    """根据用户名查询用户。"""
    return db.query(User).filter(User.username == username).first()


def get_user_by_id(db: Session, user_id: int) -> User | None:
    """根据用户 ID 查询用户。"""
    return db.query(User).filter(User.id == user_id).first()


def get_user_by_openid(db: Session, openid: str) -> User | None:
    """根据微信 openid 查询用户。"""
    return db.query(User).filter(User.openid == openid).first()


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