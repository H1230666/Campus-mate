"""演示种子数据：首次启动或测试重置时写入。"""

from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.invitation import Invitation, InvitationParticipant


def _created_at(days_ago: int, hour: int) -> datetime:
    """历史创建时间：保证不会晚于当前时间，新发布邀约可排在最前。"""
    now = datetime.now(UTC).replace(tzinfo=None, microsecond=0)
    candidate = (now - timedelta(days=days_ago)).replace(hour=hour)
    if candidate > now:
        candidate -= timedelta(days=1)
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


def _add_demo_participants(db: Session) -> None:
    """只为本次新建的演示邀约补参与者；不提交，由调用方统一提交。

    评审 #103 指出：原实现只判断参与者表是否为空，已有业务库启动时会把固定
    演示 ID 写进真实数据。现在仅在新建演示邀约时调用，避免污染已有库。
    """
    for invitation_id, user_ids in DEMO_PARTICIPANTS.items():
        for user_id in user_ids:
            db.add(InvitationParticipant(invitation_id=invitation_id, user_id=user_id))


def _start_in(*, days: int = 0, hours: int = 0) -> datetime:
    """未来开始时间：用于可正常招募/报名的演示邀约。"""
    now = datetime.now(UTC).replace(tzinfo=None, microsecond=0)
    return now + timedelta(days=days, hours=hours)


def _start_ago(*, days: int = 0, hours: int = 0) -> datetime:
    """过去的开始时间：保留少量明确的过期案例。"""
    now = datetime.now(UTC).replace(tzinfo=None, microsecond=0)
    return now - timedelta(days=days, hours=hours)


def seed_demo_data(db: Session) -> None:
    """空库时写入 8 条演示邀约及其参与者；已有数据时不做任何写入。"""
    total = db.scalar(select(func.count()).select_from(Invitation)) or 0
    if total > 0:
        return

    rows = [
        (1, "图书馆自习搭子", "study", "图书馆三楼自习区", _start_in(days=2), 2, 4, "recruiting", 101,
         "一起备考六级，互相监督。", _created_at(2, 20)),
        (2, "羽毛球约球", "sport", "东区体育馆", _start_in(days=1, hours=2), 4, 4, "full", 102,
         "双打还差一位，水平不限。", _created_at(2, 18)),
        (3, "食堂拼饭", "food", "二食堂二楼", _start_in(hours=4), 1, 3, "recruiting", 103,
         "新开的麻辣香锅，来两个饭搭子。", _created_at(1, 21)),
        (4, "周末爬山", "travel", "校门口集合", _start_in(days=3), 3, 6, "recruiting", 104,
         "周末郊外徒步，AA 拼车。", _created_at(1, 17)),
        (5, "算法刷题小组", "study", "一教 204", _start_in(days=2, hours=3), 5, 5, "full", 105,
         "LeetCode 每日一题。", _created_at(0, 22)),
        (6, "夜跑五公里", "sport", "西操场", _start_in(hours=6), 2, 8, "recruiting", 106,
         "配速 6 分半，轻松跑。", _created_at(0, 20)),
        (7, "奶茶探店", "food", "北门商业街", _start_ago(days=2), 2, 4, "recruiting", 107,
         "新店开业，第二杯半价。", _created_at(0, 18)),
        (8, "校园摄影扫街", "other", "樱花大道", _start_ago(days=1), 1, 3, "recruiting", 108,
         "互相当模特，手机相机皆可。", _created_at(0, 16)),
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
    # 邀约与参与者必须在同一事务里提交：先 flush 让邀约落库，再补参与者。
    db.flush()
    _add_demo_participants(db)
    db.commit()
