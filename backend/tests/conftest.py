"""测试公共夹具（issue #29）。

邀约改成数据库存储后，每个用例开始前都把库重置成种子数据，
避免用例之间互相污染（并发用例尤其需要干净起点）。
"""

import pytest

from app.repositories import invitation_repo


@pytest.fixture(autouse=True)
def reset_database():
    invitation_repo.reset_store()
    yield
    invitation_repo.reset_store()
