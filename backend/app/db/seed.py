"""演示种子数据：首次启动或测试重置时写入。"""

from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.invitation import Invitation, InvitationParticipant


def _dt(days_ago: int, hour: int) -> datetime:
    now = datetime.now(UTC).replace(tzinfo=None, microsecond=0)
    candidate = (now - timedelta(days=days_ago)).replace(hour=hour)
    # 演示数据的创建时间不能晚于当前时间，否则新发布的邀约会排在它后面
    if candidate > now:
        candidate -= timedelta(days=1)
    return candidate


def _start(days_ahead: int, hour: int) -> datetime:
    """演示邀约的活动时间：必须是未来，否则启动就会被过期任务置为已结束。"""
    now = datetime.now(UTC).replace(tzinfo=None, microsecond=0)
    candidate = (now + timedelta(days=days_ahead)).replace(
        hour=hour, minute=0, second=0, microsecond=0
    )
    if candidate <= now:
        candidate += timedelta(days=1)
    return candidate


#: 演示邀约的报名成员（不含发布者）。
#: 人数口径：current_count 包含发布者，所以这里的人数 = current_count - 1。
#: 例如 id=1 的 current_count=2，就补 1 条参与者记录，保证详情页“人数”与
#: “参与者列表”自洽（评审 #103 指出的种子数据不一致问题）。
DEMO_PARTICIPANTS: dict[int, list[int]] = {
    1: [201],
    2: [202, 203, 204],
    4: [205, 206],
    5: [207, 208, 209, 210],
    6: [211],
    7: [212],
}


def _seed_participants(db: Session) -> None:
    """补齐演示邀约的参与者记录；已有参与者数据时跳过。"""
    total = db.scalar(select(func.count()).select_from(InvitationParticipant)) or 0
    if total > 0:
        return

    for invitation_id, user_ids in DEMO_PARTICIPANTS.items():
        for user_id in user_ids:
            db.add(
                InvitationParticipant(invitation_id=invitation_id, user_id=user_id)
            )
    db.commit()


def seed_demo_data(db: Session) -> None:
    """空库时写入 8 条演示邀约，并补齐演示参与者记录。"""
    total = db.scalar(select(func.count()).select_from(Invitation)) or 0
    if total == 0:
        rows = [
            (1, "图书馆自习搭子", "study", "图书馆三楼自习区", _start(0, 9), 2, 4, "recruiting", 101,
             "一起备考六级，互相监督。", _dt(2, 20)),
            (2, "羽毛球约球", "sport", "东区体育馆", _start(1, 19), 4, 4, "full", 102,
             "双打还差一位，水平不限。", _dt(2, 18)),
            (3, "食堂拼饭", "food", "二食堂二楼", _start(0, 12), 1, 3, "recruiting", 103,
             "新开的麻辣香锅，来两个饭搭子。", _dt(1, 21)),
            (4, "周末爬山", "travel", "校门口集合", _start(3, 8), 3, 6, "recruiting", 104,
             "周末郊外徒步，AA 拼车。", _dt(1, 17)),
            (5, "算法刷题小组", "study", "一教 204", _start(1, 15), 5, 5, "full", 105,
             "LeetCode 每日一题。", _dt(0, 22)),
            (6, "夜跑五公里", "sport", "西操场", _start(2, 21), 2, 8, "recruiting", 106,
             "配速 6 分半，轻松跑。", _dt(0, 20)),
            (7, "奶茶探店", "food", "北门商业街", _start(0, 16), 2, 4, "recruiting", 107,
             "新店开业，第二杯半价。", _dt(0, 18)),
            (8, "校园摄影扫街", "other", "樱花大道", _start(2, 10), 1, 3, "recruiting", 108,
             "互相当模特，手机相机皆可。", _dt(0, 16)),
        ]
        for item in rows:
            db.add(
                Invitation(
                    id=item[0],
                    title=item[1],
                    type=item[2],
                    location=item[3],
                    start_time=item[4],
                    current_count=item[5],
                    max_count=item[6],
                    status=item[7],
                    publisher_id=item[8],
                    description=item[9],
                    created_at=item[10],
                    updated_at=item[10],
                )
            )
        db.commit()

    _seed_participants(db)
