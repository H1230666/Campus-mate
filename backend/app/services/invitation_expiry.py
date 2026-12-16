"""过期邀约自动结束（issue #32）。

两层保障：
1. **定时任务**：应用启动后每隔 ``INVITATION_EXPIRY_INTERVAL_SECONDS`` 秒
   扫描一次 ``start_time <= now`` 的邀约，把招募中/已满的批量置为已结束；
2. **懒过期**：加入、广场列表、详情在读写前都会顺手兜底一次，
   定时任务没跑到也不会出现过期邀约仍可加入的窗口。

定时任务用 asyncio 实现，不引入额外调度依赖；测试里直接调
``sweep_once``，不必等后台线程。
"""

import asyncio
import logging
import os
from datetime import datetime

from app.services import invitation_service

logger = logging.getLogger(__name__)

#: 默认扫描间隔（秒）：到期状态最多滞后 1 分钟
DEFAULT_INTERVAL_SECONDS = 60.0


def is_enabled() -> bool:
    """环境变量可关掉后台任务（测试/脚本场景）。"""
    raw = os.getenv("INVITATION_EXPIRY_ENABLED", "1").strip().lower()
    return raw not in ("0", "false", "off", "no")


def interval_seconds() -> float:
    """扫描间隔，异常配置回落到默认值，最短 1 秒。"""
    raw = os.getenv("INVITATION_EXPIRY_INTERVAL_SECONDS", "").strip()
    try:
        value = float(raw) if raw else DEFAULT_INTERVAL_SECONDS
    except ValueError:
        value = DEFAULT_INTERVAL_SECONDS
    return max(value, 1.0)


def sweep_once(now: datetime | None = None) -> int:
    """执行一次到期扫描，返回被置为已结束的邀约条数。"""
    try:
        count = invitation_service.expire_overdue(now)
    except Exception:  # noqa: BLE001 - 后台任务不能因为一次失败就退出
        logger.exception("过期邀约扫描失败，等待下一轮重试")
        return 0
    if count:
        logger.info("已将 %s 条到期邀约置为已结束", count)
    return count


async def run_expiry_loop(stop: asyncio.Event) -> None:
    """后台循环：扫描 → 等待 ``stop`` 或超时，收到停止信号即退出。"""
    while not stop.is_set():
        # 同步数据库操作丢到线程池，避免阻塞事件循环
        await asyncio.to_thread(sweep_once)
        try:
            await asyncio.wait_for(stop.wait(), timeout=interval_seconds())
        except TimeoutError:
            continue
