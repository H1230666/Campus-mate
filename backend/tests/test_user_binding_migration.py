"""迁移必须保留旧账号，且发现重复数据时在 DDL 前停止。"""

import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.user_binding_migration import ensure_user_bindings
from app.models.user import User


def legacy_table(engine):
    """模拟 #125 以前的用户表，包括原先的非唯一手机号索引。"""
    with engine.begin() as conn:
        conn.execute(text("""
            CREATE TABLE user (
                id INTEGER PRIMARY KEY, username VARCHAR(20) NOT NULL UNIQUE,
                password_hash VARCHAR(255) NOT NULL, openid VARCHAR(64) UNIQUE,
                nickname VARCHAR(32) NOT NULL, phone VARCHAR(11),
                avatar VARCHAR(255), interest_tag VARCHAR(128),
                is_active BOOLEAN NOT NULL DEFAULT 1,
                create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                update_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """))
        conn.execute(text("CREATE INDEX ix_user_phone ON user(phone)"))


def insert_old(conn, username, phone=None):
    conn.execute(text("""
        INSERT INTO user (username, password_hash, nickname, phone)
        VALUES (:username, 'test-hash', '旧用户', :phone)
    """), {"username": username, "phone": phone})


def test_upgrade_is_idempotent_and_preserves_old_accounts():
    engine = create_engine("sqlite://")
    legacy_table(engine)
    with engine.begin() as conn:
        insert_old(conn, "legacy1", "19900000001")
        insert_old(conn, "legacy2")
        insert_old(conn, "legacy3")
    ensure_user_bindings(engine)
    ensure_user_bindings(engine)
    indexes = inspect(engine).get_indexes("user")
    for column in ("student_id", "phone"):
        assert any(i["unique"] and i["column_names"] == [column] for i in indexes)
    with Session(engine) as db:
        old = db.query(User).order_by(User.id).all()
        assert len(old) == 3
        assert all(row.student_id is None and row.password_hash == "test-hash" for row in old)
        assert old[0].phone == "19900000001"
        assert old[1].phone is None and old[2].phone is None
        db.add(User(username="new1", student_id="000000000001", phone="19900000001",
                    nickname="新用户", password_hash="test-hash"))
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()
        db.add(User(username="new2", student_id="000000000001", phone="19900000002",
                    nickname="新用户", password_hash="test-hash"))
        db.commit()
        db.add(User(username="new3", student_id="000000000001", phone="19900000003",
                    nickname="新用户", password_hash="test-hash"))
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()
        assert db.query(User).count() == 4


def test_duplicate_old_phones_stop_upgrade_before_ddl():
    engine = create_engine("sqlite://")
    legacy_table(engine)
    with engine.begin() as conn:
        insert_old(conn, "legacy1", "19900000001")
        insert_old(conn, "legacy2", "19900000001")
    with pytest.raises(RuntimeError, match="phone 存在重复值") as caught:
        ensure_user_bindings(engine)
    assert "19900000001" not in str(caught.value)
    inspector = inspect(engine)
    assert "student_id" not in {c["name"] for c in inspector.get_columns("user")}
    assert not any(i["unique"] and i["column_names"] == ["phone"] for i in inspector.get_indexes("user"))
    with engine.connect() as conn:
        assert conn.execute(text("SELECT COUNT(*) FROM user")).scalar_one() == 2
