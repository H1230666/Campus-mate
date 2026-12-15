"""数据库连接与 Session 管理。"""

import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

# 自动读取项目根目录的 .env
env_path = Path(__file__).resolve().parents[3] / ".env"
load_dotenv(env_path)

# 数据库连接地址
DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "sqlite:///./campus_mate.db",
)

# 数据库引擎配置
connect_args = {}

if DATABASE_URL.startswith("sqlite"):
    connect_args["check_same_thread"] = False

engine = create_engine(
    DATABASE_URL,
    connect_args=connect_args,
    pool_pre_ping=True,
)

# Session 工厂
SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
)

# ORM 基类
Base = declarative_base()


def get_db():
    """获取数据库 Session，请求结束后自动关闭。"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()