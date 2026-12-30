"""手机号验证码。使用数据库条件更新，保证跨进程仅能消费一次。"""
import hmac
import os
import secrets
import time
from typing import Literal

import httpx
from fastapi import HTTPException, Request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import Column, Integer, String, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import SECRET_KEY
from app.db.base import Base
from app.repositories import user_repo
from app.services.user_service import password_hash


class PhoneCode(Base):
    __tablename__ = "phone_code"
    phone = Column(String(11), primary_key=True)
    purpose = Column(String(8), primary_key=True)
    digest = Column(String(64), nullable=False)
    issued = Column(Integer, nullable=False)
    attempts = Column(Integer, nullable=False)
    user_id = Column(Integer, nullable=False)


class Phone(BaseModel):
    phone: str = Field(pattern=r"^1[3-9][0-9]{9}$")


class SendCode(Phone):
    purpose: Literal["login", "reset"]


class VerifyCode(Phone):
    code: str = Field(pattern=r"^[0-9]{6}$")


class ResetPassword(VerifyCode):
    password: str = Field(min_length=6, max_length=32)

    @field_validator("password")
    @classmethod
    def check_password(cls, value):
        if value.strip() != value:
            raise ValueError("密码首尾不能包含空格")
        return value


def digest(phone, purpose, code):
    message = f"phone-code:{phone}:{purpose}:{code}".encode()
    return hmac.digest(SECRET_KEY.encode(), message, "sha256").hex()


def send(db: Session, payload: SendCode, request: Request):
    phone, purpose = payload.phone, payload.purpose
    demo = (
        os.getenv("APP_ENV") == "dev"
        and os.getenv("LOCAL_PHONE_DEMO") == "1"
        and request.client is not None
        and request.client.host in ("127.0.0.1", "::1")
        and request.url.hostname in ("127.0.0.1", "localhost", "::1")
    )
    url = os.getenv("SMS_GATEWAY_URL", "")
    key = os.getenv("SMS_GATEWAY_TOKEN")
    if not demo and not (url.startswith("https://") and key):
        raise HTTPException(503, "短信服务尚未配置")

    user = user_repo.get_user_by_phone(db, phone)
    valid = user and user.student_id and user.is_active
    if demo and not valid:
        raise HTTPException(400, "请使用已注册并绑定的手机号")
    now = int(time.time())
    code = f"{secrets.randbelow(1000000):06d}"
    values = dict(issued=now, attempts=5, digest=digest(phone, purpose, code),
                  user_id=user.id if valid else 0)
    row = db.get(PhoneCode, (phone, purpose))
    if row is None:
        db.add(PhoneCode(phone=phone, purpose=purpose, **values))
    else:
        result = db.execute(update(PhoneCode).where(
            PhoneCode.phone == phone, PhoneCode.purpose == purpose,
            PhoneCode.issued <= now - 60,
        ).values(**values))
        if not result.rowcount:
            raise HTTPException(429, "请间隔60秒再获取验证码")
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(429, "请稍后再试") from None
    if valid and not demo:
        try:
            response = httpx.post(
                url, headers={"Authorization": f"Bearer {key}"},
                json={"phone": phone, "purpose": purpose, "code": code, "ttl": 300},
                timeout=8,
            )
            response.raise_for_status()
        except httpx.HTTPError:
            db.rollback()
            raise HTTPException(503, "短信发送失败，请稍后重试") from None
    db.commit()
    return {"demo_code": code} if demo else {}


def consume(db: Session, payload: VerifyCode, purpose: str):
    phone = payload.phone
    now = int(time.time())
    active = update(PhoneCode).where(
        PhoneCode.phone == phone, PhoneCode.purpose == purpose,
        PhoneCode.issued > now - 300, PhoneCode.attempts > 0,
    )
    # 首先原子扣减机会并锁住该条记录，随后再校验。
    result = db.execute(active.values(attempts=PhoneCode.attempts - 1))
    invalid = HTTPException(400, "验证码错误或已失效，请重新确认")
    if not result.rowcount:
        raise invalid
    row = db.get(PhoneCode, (phone, purpose), populate_existing=True)
    if not hmac.compare_digest(row.digest, digest(phone, purpose, payload.code)):
        db.commit()
        raise invalid
    user = user_repo.get_user_by_phone(db, phone)
    if not user or user.id != row.user_id or not user.student_id or not user.is_active:
        db.commit()
        raise invalid
    row.attempts = 0
    if isinstance(payload, ResetPassword):
        user.password_hash = password_hash.hash(payload.password)
        db.execute(update(PhoneCode).where(
            PhoneCode.phone == phone, PhoneCode.purpose == "login"
        ).values(attempts=0))
    db.commit()
    return user
