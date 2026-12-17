"""数据库 .env 加载回归（C 评审 #95）。"""

import os

import pytest

from app.db import session


def test_load_env_file_reads_dotenv(tmp_path, monkeypatch):
    if session.load_dotenv is None:
        pytest.skip("python-dotenv 未安装")
    monkeypatch.delenv("CAMPUS_DOTENV_TEST", raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text("CAMPUS_DOTENV_TEST=loaded-from-dotenv\n", encoding="utf-8")

    session._load_env_file(env_file)

    assert os.environ["CAMPUS_DOTENV_TEST"] == "loaded-from-dotenv"
