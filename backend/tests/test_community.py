from fastapi.testclient import TestClient
from sqlalchemy import delete

from app.core.security import create_access_token
from app.db.session import SessionLocal
from app.main import app
from app.models.invitation import Invitation
from app.models.user import User
from app.routers.community import Post


def test_activity_lifecycle(dataset):
    c = TestClient(app)

    def auth(i):
        return {"Authorization": "Bearer " + create_access_token(str(i), token_type="user_id")}

    a, b, x = map(auth, [102, 502, 503])
    url = "/api/community/2/posts"
    events = "/api/community/events"
    with SessionLocal() as db:
        for i in (102, 502, 503):
            db.add(
                User(
                    id=i,
                    username=f"demo{i}",
                    password_hash="unused",
                    nickname=f"同学{i}",
                    interest_tag="运动",
                )
            )
        db.commit()
    try:
        assert c.get(events).status_code == 401
        assert c.get(url, headers=x).status_code == 403
        assert c.post(url, headers=x, json={"text": "test"}).status_code == 403
        assert c.get(events, headers=a).json()["items"][0]["owner"]
        assert c.get(events, headers=b).json()["items"] == []
        assert 2 in [v["id"] for v in c.get(events + "?recommend=1", headers=b).json()["items"]]
        assert c.post("/api/invitations/2/join", headers=b).status_code == 200
        assert 2 not in [v["id"] for v in c.get(events + "?recommend=1", headers=b).json()["items"]]
        assert c.post(url, headers=a, json={"text": "南门集合"}).status_code == 200
        assert c.get(url, headers=b).json()["items"][0]["text"] == "南门集合"
        assert c.post(url, headers=b, json={"text": " "}).status_code == 422
        review = {"text": "很好", "stars": 5}
        assert c.post(url, headers=b, json=review).status_code == 403
        assert c.post("/api/invitations/2/leave", headers=b).status_code == 200
        assert c.get(url, headers=b).status_code == 403
        assert c.post("/api/invitations/2/join", headers=b).status_code == 200
        with SessionLocal() as db:
            db.get(Invitation, 2).status = "finished"
            db.commit()
        assert c.post(url, headers=a, json=review).status_code == 403
        assert c.post(url, headers=b, json=review).status_code == 200
        assert c.post(url, headers=b, json=review).status_code == 409
        item = c.get(events, headers=b).json()["items"][0]
        assert item["review"] == review and item["status"] == "finished"
    finally:
        with SessionLocal() as db:
            db.execute(delete(Post))
            db.execute(delete(User).where(User.id.in_([102, 502, 503])))
            db.commit()
