"""数据库连接与会话管理。

开发与测试默认使用 SQLite 文件库，生产环境通过 ``DATABASE_URL`` 切到 MySQL：

    mysql+pymysql://user:password@127.0.0.1:3306/campus_mate?charset=utf8mb4

两种数据库共用同一套 ORM 模型与事务逻辑，仓库层不写方言分支：
- 时间统一按 **UTC naive** 入库（MySQL DATETIME 不保存时区），读出时补回 UTC；
- 并发控制只用「行级锁 + 条件 UPDATE」，MySQL InnoDB 与 SQLite 写锁都能保证正确性。
"""

import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker

#: backend/ 目录，用于拼默认 SQLite 路径
BACKEND_DIR = Path(__file__).resolve().parent.parent
VAR_DIR = BACKEND_DIR / "var"


def _default_sqlite_url() -> str:
    """默认库放在 backend/var/ 下，避免污染仓库根目录。"""
    VAR_DIR.mkdir(parents=True, exist_ok=True)
    return f"sqlite:///{(VAR_DIR / 'campus_mate.db').as_posix()}"


DATABASE_URL = os.getenv("DATABASE_URL", "").strip() or _default_sqlite_url()
IS_SQLITE = DATABASE_URL.startswith("sqlite")

#: SQLite 需要允许多线程访问（TestClient / 并发测试），并给足忙等待时间
_CONNECT_ARGS = {"check_same_thread": False, "timeout": 30} if IS_SQLITE else {}

engine = create_engine(
    DATABASE_URL,
    future=True,
    pool_pre_ping=not IS_SQLITE,
    connect_args=_CONNECT_ARGS,
)

if IS_SQLITE:

    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, _connection_record) -> None:
        """SQLite 打开 WAL 与外键，行为尽量贴近 MySQL。"""
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA busy_timeout=30000")
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    expire_on_commit=False,
    future=True,
)


@contextmanager
def session_scope() -> Iterator[Session]:
    """一次数据库事务：正常提交，异常回滚，最后一定关闭会话。"""
    session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def init_db() -> None:
    """建表（幂等）。导入模型确保元数据已注册。"""
    from app.models import invitation as _invitation  # noqa: F401
    from app.models.user import Base

    Base.metadata.create_all(bind=engine)
