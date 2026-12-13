"""邀约与草稿的 ORM 模型（MySQL / SQLite 通用）。"""

from datetime import UTC, datetime

from sqlalchemy import (
    Column,
    DateTime,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)

from app.db.base import Base


def utcnow() -> datetime:
    """返回不带时区的 UTC 时间，兼容 MySQL DATETIME 与 SQLite。"""
    return datetime.now(UTC).replace(tzinfo=None)


class Invitation(Base):
    """邀约主表。"""

    __tablename__ = "invitation"

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键 id")
    # 存储的是 HTML 转义后的文本（最长可膨胀到原长度 5 倍），校验仍按原始 4-30/2-50 字
    title = Column(String(160), nullable=False, comment="标题（转义后存储）")
    type = Column(String(16), nullable=False, index=True, comment="搭子类型")
    location = Column(String(255), nullable=False, comment="集合地点（转义后存储）")
    start_time = Column(DateTime, nullable=False, index=True, comment="开始时间（UTC）")
    current_count = Column(Integer, nullable=False, default=1, comment="当前人数")
    max_count = Column(Integer, nullable=False, comment="人数上限")
    status = Column(String(16), nullable=False, default="recruiting", index=True, comment="状态")
    publisher_id = Column(Integer, nullable=False, index=True, comment="发布者 id")
    description = Column(Text, nullable=True, comment="补充说明")
    client_request_id = Column(String(64), nullable=True, comment="客户端幂等键")
    created_at = Column(DateTime, nullable=False, default=utcnow, index=True, comment="创建时间")
    updated_at = Column(
        DateTime, nullable=False, default=utcnow, onupdate=utcnow, comment="更新时间"
    )

    __table_args__ = (
        UniqueConstraint("publisher_id", "client_request_id", name="uq_invitation_request"),
        Index("ix_invitation_plaza", "status", "type", "created_at"),
    )


class Draft(Base):
    """用户草稿表：一个用户可以有多份草稿。"""

    __tablename__ = "invitation_draft"

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键 id")
    publisher_id = Column(Integer, nullable=False, index=True, comment="草稿归属人")
    title = Column(String(160), nullable=True, comment="标题（转义后存储）")
    type = Column(String(16), nullable=True, comment="搭子类型")
    location = Column(String(255), nullable=True, comment="集合地点（转义后存储）")
    start_time = Column(DateTime, nullable=True, comment="开始时间（UTC）")
    max_count = Column(Integer, nullable=True, comment="人数上限")
    description = Column(Text, nullable=True, comment="补充说明")
    created_at = Column(DateTime, nullable=False, default=utcnow, comment="创建时间")
    updated_at = Column(
        DateTime, nullable=False, default=utcnow, onupdate=utcnow, index=True, comment="更新时间"
    )
