import re
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, UniqueConstraint, select
from sqlalchemy.exc import IntegrityError

from app.core.auth import get_current_user_id
from app.core.time_utils import as_utc
from app.db.base import Base
from app.db.session import SessionLocal
from app.models.invitation import Invitation as Event
from app.models.invitation import InvitationParticipant as Member
from app.models.user import User

router = APIRouter(prefix="/api/community", tags=["活动交流"])
labels = {"study": "学习", "sport": "运动", "food": "美食", "travel": "出行", "other": "其他"}


class Post(Base):
    __tablename__ = "activity_post"
    id = Column(Integer, primary_key=True)
    event_id = Column(Integer, ForeignKey("invitation.id"), nullable=False, index=True)
    author = Column(Integer, ForeignKey("user.id"), nullable=False)
    text = Column(String(300), nullable=False)
    stars = Column(Integer)
    # 普通留言为空，允许多条。评分保存评价者 ID，每人每场限一条。
    reviewer = Column(Integer)
    created = Column(DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None))
    __table_args__ = (UniqueConstraint("event_id", "reviewer"),)


class Entry(BaseModel):
    text: str = Field(min_length=1, max_length=300)
    stars: int | None = Field(default=None, ge=1, le=5, strict=True)


def state(event):
    if event.status == "canceled":
        return "canceled"
    if as_utc(event.start_time) <= datetime.now(UTC):
        return "finished"
    return event.status


def members(uid):
    return select(Member.invitation_id).where(Member.user_id == uid)


@router.get("/events")
def events(recommend: bool = False, uid: int = Depends(get_current_user_id)):
    with SessionLocal() as db:
        user = db.get(User, uid)
        if not user:
            raise HTTPException(401, "请重新登录")
        tags = sorted({v.strip() for v in re.split("[,，]", user.interest_tag or "") if v.strip()})
        q = select(Event)
        if recommend:
            q = q.where(
                Event.status == "recruiting",
                Event.current_count < Event.max_count,
                Event.publisher_id != uid,
                ~Event.id.in_(members(uid)),
            )
        else:
            q = q.where((Event.publisher_id == uid) | Event.id.in_(members(uid)))
        reviews = (
            {}
            if recommend
            else {
                p.event_id: {"text": p.text, "stars": p.stars}
                for p in db.scalars(select(Post).where(Post.reviewer == uid))
            }
        )
        result = []
        for e in db.scalars(q.order_by(Event.start_time.desc(), Event.id.desc())):
            status = state(e)
            label = labels.get(e.type, e.type)
            hits = [t for t in tags if t.casefold() in (e.title + " " + label).casefold()]
            if recommend and (status != "recruiting" or not hits):
                continue
            result.append(
                dict(
                    id=e.id,
                    title=e.title,
                    location=e.location,
                    type=label,
                    time=as_utc(e.start_time).isoformat(),
                    status=status,
                    owner=e.publisher_id == uid,
                    hits=hits,
                    review=reviews.get(e.id),
                    count=e.current_count,
                    limit=e.max_count,
                )
            )
        if recommend:
            result.sort(key=lambda r: (-len(r["hits"]), r["time"]))
        return {"items": result, "tags": tags}


def access(db, eid, uid):
    event = db.get(Event, eid)
    if not event:
        raise HTTPException(404, "活动不存在")
    if event.publisher_id != uid and not db.scalar(
        select(Member.id).where(Member.invitation_id == eid, Member.user_id == uid)
    ):
        raise HTTPException(403, "仅发起人和已加入的成员可查看")
    return event


@router.get("/{eid}/posts")
def posts(eid: int, uid: int = Depends(get_current_user_id)):
    with SessionLocal() as db:
        event = access(db, eid, uid)
        rows = db.execute(
            select(Post, User.nickname)
            .join(User, User.id == Post.author)
            .where(Post.event_id == eid)
            .order_by(Post.id)
        ).all()
        items = [
            dict(
                id=p.id,
                name=name,
                mine=p.author == uid,
                text=p.text,
                time=as_utc(p.created).isoformat(),
                stars=p.stars,
            )
            for p, name in rows
        ]
        return dict(
            title=event.title,
            status=state(event),
            items=items,
            canReview=state(event) == "finished"
            and event.publisher_id != uid
            and not any(p.reviewer == uid for p, _ in rows),
        )


@router.post("/{eid}/posts")
def send(eid: int, body: Entry, uid: int = Depends(get_current_user_id)):
    with SessionLocal() as db:
        event = access(db, eid, uid)
        if not body.text.strip():
            raise HTTPException(422, "请输入内容")
        if state(event) == "canceled":
            raise HTTPException(409, "活动已取消")
        if body.stars and (state(event) != "finished" or event.publisher_id == uid):
            raise HTTPException(403, "仅已结束活动的报名成员可评价")
        db.add(
            Post(
                event_id=eid,
                author=uid,
                text=body.text.strip(),
                stars=body.stars,
                reviewer=uid if body.stars else None,
            )
        )
        try:
            db.commit()
        except IntegrityError as exc:
            raise HTTPException(409, "请勿重复评价") from exc
        return {"ok": True}
