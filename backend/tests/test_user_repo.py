"""用户持久化与事务回滚。"""

import pytest
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.user import User
from app.repositories import user_repo as repo


def test_user_repository():
    engine = create_engine("sqlite://")
    User.__table__.create(engine)
    with Session(engine) as db:
        user = repo.create_user(
            db, User(username="repotest", nickname="old", password_hash="dummy", openid="repo-wx")
        )
        assert repo.get_user_by_username(db, "repotest") is user
        assert repo.get_user_by_openid(db, "repo-wx") is user
        for name, oid in [("repotest", None), ("otherrepo", "repo-wx")]:
            with pytest.raises(IntegrityError):
                repo.create_user(
                    db, User(username=name, nickname="new", password_hash="dummy", openid=oid)
                )
            assert repo.get_user_by_id(db, user.id) is user
        user.nickname = "updated"
        assert repo.update_user(db, user).nickname == "updated"
        assert "dummy" not in repr(user)
