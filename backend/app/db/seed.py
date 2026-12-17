"""演示种子数据：首次启动或测试重置时写入。"""

from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.invitation import Invitation


def _dt(days_ago: int, hour: int) -> datetime:
    now = datetime.now(UTC).replace(tzinfo=None, microsecond=0)
    candidate = (now - timedelta(days=days_ago)).replace(hour=hour)
    # 演示数据的创建时间不能晚于当前时间，否则新发布的邀约会排在它后面
    if candidate > now:
        candidate -= timedelta(days=1)
    return candidate


def seed_demo_data(db: Session) -> None:
    """空库时写入 8 条演示邀约；已有数据则跳过。"""
    total = db.scalar(select(func.count()).select_from(Invitation)) or 0
    if total > 0:
        return

    rows = [
        (1, "图书馆自习搭子", "study", "图书馆三楼自习区", _dt(0, 9), 2, 4, "recruiting", 101,
         "一起备考六级，互相监督。", _dt(2, 20)),
        (2, "羽毛球约球", "sport", "东区体育馆", _dt(1, 19), 4, 4, "full", 102,
         "双打还差一位，水平不限。", _dt(2, 18)),
        (3, "食堂拼饭", "food", "二食堂二楼", _dt(0, 12), 1, 3, "recruiting", 103,
         "新开的麻辣香锅，来两个饭搭子。", _dt(1, 21)),
        (4, "周末爬山", "travel", "校门口集合", _dt(3, 8), 3, 6, "recruiting", 104,
         "周末郊外徒步，AA 拼车。", _dt(1, 17)),
        (5, "算法刷题小组", "study", "一教 204", _dt(0, 15), 5, 5, "full", 105,
         "LeetCode 每日一题。", _dt(0, 22)),
        (6, "夜跑五公里", "sport", "西操场", _dt(0, 21), 2, 8, "recruiting", 106,
         "配速 6 分半，轻松跑。", _dt(0, 20)),
        (7, "奶茶探店", "food", "北门商业街", _dt(1, 16), 2, 4, "recruiting", 107,
         "新店开业，第二杯半价。", _dt(0, 18)),
        (8, "校园摄影扫街", "other", "樱花大道", _dt(2, 10), 1, 3, "recruiting", 108,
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
