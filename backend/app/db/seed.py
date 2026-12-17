"""演示种子数据：首次启动或测试重置时写入。"""

from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.invitation import Invitation


def _created_at(days_ago: int, hour: int) -> datetime:
    """历史创建时间：保证不会晚于当前时间，新发布邀约可排在最前。"""
    now = datetime.now(UTC).replace(tzinfo=None, microsecond=0)
    candidate = (now - timedelta(days=days_ago)).replace(hour=hour)
    if candidate > now:
        candidate -= timedelta(days=1)
    return candidate


def _start_in(*, days: int = 0, hours: int = 0) -> datetime:
    """未来开始时间：用于可正常招募/报名的演示邀约。"""
    now = datetime.now(UTC).replace(tzinfo=None, microsecond=0)
    return now + timedelta(days=days, hours=hours)


def _start_ago(*, days: int = 0, hours: int = 0) -> datetime:
    """过去的开始时间：保留少量明确的过期案例。"""
    now = datetime.now(UTC).replace(tzinfo=None, microsecond=0)
    return now - timedelta(days=days, hours=hours)


def seed_demo_data(db: Session) -> None:
    """空库时写入 8 条演示邀约；已有数据则跳过。"""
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
    db.commit()
