"""数据库模块兼容入口。

统一复用 app.db 中的数据库连接和 ORM 基类，
避免重复创建 engine、SessionLocal 和 Base。
"""

from app.db.base import Base
from app.db.session import get_db

__all__ = ["Base", "get_db"]