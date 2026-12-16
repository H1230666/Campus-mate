"""邀约与邀约参与者 ORM 模型（issue #29 / #30）。

邀约状态与人数落到数据库，进程重启不丢；参与者单独成表，
``(invitation_id, user_id)`` 唯一约束是「重复报名」的最后一道防线。
"""

from sqlalchemy import (
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import relationship

from app.models.user import Base


class Invitation(Base):
    """邀约（搭子）表：状态、人数与活动时间都在库内维护。"""

    __tablename__ = "invitation"

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键 id")
    title = Column(String(30), nullable=False, comment="标题")
    type = Column(String(16), nullable=False, comment="类型：study/sport/food/travel/other")
    location = Column(String(50), nullable=False, comment="活动地点")
    #: 活动开始时间（UTC naive），到期即自动置为已结束
    start_time = Column(DateTime, nullable=False, index=True, comment="活动开始时间 UTC")
    current_count = Column(
        Integer, nullable=False, default=1, comment="当前参与人数（含发布者）"
    )
    max_count = Column(Integer, nullable=False, comment="招募人数上限（含发布者）")
    status = Column(
        String(16),
        nullable=False,
        default="recruiting",
        comment="状态：recruiting/full/finished",
    )
    publisher_id = Column(Integer, nullable=False, index=True, comment="发布者 user_id")
    description = Column(String(500), nullable=True, comment="补充说明")
    created_at = Column(DateTime, nullable=False, default=func.now(), comment="创建时间 UTC")
    updated_at = Column(
        DateTime,
        nullable=False,
        default=func.now(),
        onupdate=func.now(),
        comment="更新时间 UTC",
    )

    participants = relationship(
        "InvitationParticipant",
        back_populates="invitation",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    __table_args__ = (
        # 定时任务按「状态 + 开始时间」扫描到期邀约
        Index("ix_invitation_status_start", "status", "start_time"),
    )

    def __repr__(self) -> str:
        return f"<Invitation id={self.id} status={self.status!r}>"


class InvitationParticipant(Base):
    """邀约参与者表：一行代表一个用户加入了一条邀约。"""

    __tablename__ = "invitation_participant"

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键 id")
    invitation_id = Column(
        Integer,
        ForeignKey("invitation.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="邀约 id",
    )
    user_id = Column(Integer, nullable=False, index=True, comment="参与者 user_id")
    joined_at = Column(DateTime, nullable=False, default=func.now(), comment="加入时间 UTC")

    invitation = relationship("Invitation", back_populates="participants")

    __table_args__ = (
        UniqueConstraint(
            "invitation_id", "user_id", name="uq_participant_invitation_user"
        ),
    )

    def __repr__(self) -> str:
        return f"<InvitationParticipant inv={self.invitation_id} user={self.user_id}>"
