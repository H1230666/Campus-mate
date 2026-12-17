"""pytest 全局配置：在任何 app 模块导入前切换到内存 SQLite。

这样测试不会读写开发库，也不会依赖 MySQL 服务。
必须使用直接赋值而不是 setdefault：否则运行 pytest 的终端若已配置
DATABASE_URL（例如开发用 MySQL），测试会继承外部库并在 reset_store() 时清表。
"""

import os

os.environ["APP_ENV"] = "test"
os.environ["DATABASE_URL"] = "sqlite://"
os.environ["AUTH_SECRET"] = "test-secret-key-0123456789abcdef"

import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def reset_database():
    """每个用例前恢复种子数据并清空草稿，避免用例互相污染。"""
    from app.repositories import invitation_repo

    invitation_repo.reset_store()
    yield
