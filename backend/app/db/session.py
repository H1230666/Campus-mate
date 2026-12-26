"""数据库连接与会话管理。

通过 ``DATABASE_URL`` 切换数据库：

- 生产 / 联调：``mysql+pymysql://user:password@127.0.0.1:3306/campus_mate?charset=utf8mb4``
- 本地 / CI：``sqlite:///./campus_mate.db``（默认，无需额外服务）

测试使用 ``APP_ENV=test`` + ``sqlite://`` 内存库，见 ``tests/conftest.py``。
"""

import os
from collections.abc import Generator
from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

try:  # 未安装 python-dotenv 时仍允许纯环境变量启动
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover
    load_dotenv = None

ENV_FILE = Path(__file__).resolve().parents[3] / ".env"


def _load_env_file(path: Path = ENV_FILE) -> None:
    """显式加载根目录 .env；已存在的进程环境变量优先（override=False）。"""
    if load_dotenv is not None and path.exists():
        load_dotenv(path, override=False)


_load_env_file()

APP_ENV = os.getenv("APP_ENV", "dev").strip().lower()


def _database_url() -> str:
    url = os.getenv("DATABASE_URL", "sqlite:///./campus_mate.db").strip()
    if url.startswith("mysql://"):
        url = url.replace("mysql://", "mysql+pymysql://", 1)
    return url


DATABASE_URL = _database_url()

_engine_kwargs: dict = {"pool_pre_ping": True, "future": True}
if DATABASE_URL == "sqlite://":
    # 内存库：所有会话共享同一个连接，测试里才能看到彼此的数据
    _engine_kwargs.update(
        connect_args={"check_same_thread": False, "timeout": 30},
        poolclass=StaticPool,
    )
elif DATABASE_URL.startswith("sqlite"):
    # 文件库：并发写入时用 busy_timeout 排队等待，而不是立刻抛 database is locked
    _engine_kwargs.update(connect_args={"check_same_thread": False, "timeout": 30})

engine = create_engine(DATABASE_URL, **_engine_kwargs)

if DATABASE_URL.startswith("sqlite"):

    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, _record) -> None:
        """SQLite 并发写保护：拿不到写锁时最多等待 30s，超时才报错。"""
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA busy_timeout=30000")
        cursor.close()


SessionLocal = sessionmaker(
    bind=engine,
    class_=Session,
    autoflush=False,
    autocommit=False,
    expire_on_commit=False,
)


def get_db() -> Generator[Session, None, None]:
    """FastAPI 依赖：请求级数据库会话。"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    """建表（Alpha 阶段用 create_all，后续可平滑替换为 Alembic 迁移）。"""
    # 确保所有模型都注册到 Base.metadata
    from app.db.base import Base
    from app.models import invitation as _invitation  # noqa: F401
    from app.models import user as _user  # noqa: F401

    Base.metadata.create_all(bind=engine)

    # create_all 不会修改旧表，启动时检查并补齐 #125 的绑定约束。
    from app.db.user_binding_migration import ensure_user_bindings

    ensure_user_bindings(engine)
