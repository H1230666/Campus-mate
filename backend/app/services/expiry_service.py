"""过期邀约自动结束（issue #90）。

活动时间一到，邀约必须自动变成「已结束」并拒绝新的报名。实现分三层兜底：

1. 进程内定时任务：``start_expiry_scheduler`` 默认每 5 分钟扫描一次；
2. 广场列表加载时扫描一次，避免列表展示过期仍“招募中”的数据；
3. 报名时按单条记录校验 ``start_time``，即使定时任务没跑到也不会误放行。

三层都调用同一个仓储函数，保证语义唯一。
"""

import logging
import os
import threading
import time
from datetime import datetime

from app.repositories.invitation_repo import expire_due_invitations as repo_expire

logger = logging.getLogger(__name__)

#: 默认扫描间隔（秒），可用环境变量 INVITATION_EXPIRY_INTERVAL_SECONDS 覆盖
DEFAULT_INTERVAL_SECONDS = 300


def expire_due_invitations(now: datetime | None = None) -> int:
    """扫描并结束到期邀约，返回本次更新的条数。"""
    count = repo_expire(now)
    if count:
        logger.info("已将 %s 条到期邀约置为已结束", count)
    return count


def _loop(interval_seconds: int, stop_event: threading.Event | None) -> None:
    while True:
        try:
            expire_due_invitations()
        except Exception:  # 单次扫描失败不能拖垮后台线程
            logger.exception("过期邀约扫描失败")

        if stop_event is not None:
            if stop_event.wait(interval_seconds):
                return
        else:
            time.sleep(interval_seconds)


def start_expiry_scheduler(
    interval_seconds: int | None = None,
    stop_event: threading.Event | None = None,
) -> threading.Thread | None:
    """启动后台扫描线程；间隔 <= 0 时返回 ``None``（便于测试关闭）。"""
    if interval_seconds is None:
        interval_seconds = int(
            os.getenv(
                "INVITATION_EXPIRY_INTERVAL_SECONDS",
                str(DEFAULT_INTERVAL_SECONDS),
            )
        )
    if interval_seconds <= 0:
        return None

    thread = threading.Thread(
        target=_loop,
        args=(interval_seconds, stop_event),
        name="invitation-expiry-scheduler",
        daemon=True,
    )
    thread.start()
    return thread
