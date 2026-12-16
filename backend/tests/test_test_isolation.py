"""测试数据库隔离回归（A 评审 #95 的要求）。

重点验证两件事：
1. pytest 进程一定使用内存 SQLite，即使调用方终端已配置开发库 URL；
2. reset_store() 对非内存数据库会直接拒绝，避免误删外部库数据。
"""

import os

import pytest
from sqlalchemy import create_engine

from app.db.session import engine
from app.repositories import invitation_repo


def test_pytest_environment_is_isolated_memory_sqlite():
    assert os.environ["APP_ENV"] == "test"
    assert os.environ["DATABASE_URL"] == "sqlite://"
    assert engine.url.get_backend_name() == "sqlite"
    assert engine.url.database in (None, "", ":memory:")


def test_reset_store_refuses_file_database(monkeypatch, tmp_path):
    """模拟外部 SQLite 文件库：reset_store 必须在删除前中止。"""
    file_engine = create_engine(f"sqlite:///{tmp_path / 'external.db'}")
    monkeypatch.setattr(invitation_repo, "engine", file_engine)

    with pytest.raises(RuntimeError, match="内存 SQLite"):
        invitation_repo.reset_store()
