"""pytest 全局配置：在任何 app 模块导入前切换到内存 SQLite。

这样测试不会读写开发库，也不会依赖 MySQL 服务。
"""

import os

os.environ.setdefault("APP_ENV", "test")
os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("AUTH_SECRET", "test-secret-key-0123456789abcdef")

import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def reset_database():
    """每个用例前恢复种子数据并清空草稿，避免用例互相污染。"""
    from app.repositories import invitation_repo

    invitation_repo.reset_store()
    yield
