"""检查账号索引、字段投影和响应序列化的 SQL 次数。"""

from sqlalchemy import create_engine, event, inspect, select
from sqlalchemy.orm import Session

from app.models.user import User
from app.repositories import user_repo
from app.schemas.user_schema import UserResponse


def test_user_lookup_plan():
    engine = create_engine("sqlite://")
    User.__table__.create(engine)
    indexes = inspect(engine).get_indexes("user")
    assert any(i["unique"] and i["column_names"] == ["username"] for i in indexes)
    with Session(engine) as db:
        db.add(User(username="student", nickname="同学", password_hash="unused",
                    student_id="000000000001", phone="19900000001"))
        db.commit()
        query = select(User.id).where(User.username == "student").compile(engine)
        plan = db.connection().exec_driver_sql(
            "EXPLAIN QUERY PLAN " + str(query), ("student",)
        ).one()[-1]
        assert "SEARCH" in plan and "INDEX" in plan

        statements = []

        @event.listens_for(engine, "before_cursor_execute")
        def collect(conn, cursor, statement, parameters, context, executemany):
            statements.append(statement)

        assert user_repo.username_exists(db, "student")
        assert len(statements) == 1 and "nickname" not in statements[0]
        profile = user_repo.get_user_by_id(db, 1)
        assert {"password_hash", "openid"} <= inspect(profile).unloaded
        response = UserResponse.model_validate(profile)
        assert response.username == "student" and response.student_id == "000000000001"
        assert response.phone_masked == "199****0001"
        assert len(statements) == 2
        db.expunge_all()
        account = user_repo.get_user_by_username(db, "student")
        assert "openid" in inspect(account).unloaded
        assert account.password_hash and UserResponse.model_validate(account).id == 1
        assert len(statements) == 3

        for lookup, identifier in (
            (user_repo.get_user_by_student_id, "000000000001"),
            (user_repo.get_user_by_phone, "19900000001"),
        ):
            db.expunge_all()
            before = len(statements)
            account = lookup(db, identifier)
            assert "openid" in inspect(account).unloaded
            assert account.password_hash and UserResponse.model_validate(account).identity_bound
            assert len(statements) == before + 1
