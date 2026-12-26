"""旧用户表的非破坏性升级（#125）。

首次创建由 ORM 完成；已存在的表执行前置查重，再补可空学号列和唯一索引。
升级期间不得有其他版本的应用写入用户表。错误时终止启动，不自动删除或合并账户。
"""

from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine


def _has_unique_index(inspector, column: str) -> bool:
    """仅完整单字段唯一索引才足以保证绑定唯一。"""
    for index in inspector.get_indexes("user") + inspector.get_unique_constraints("user"):
        if index.get("unique", True) and index.get("column_names") == [column]:
            options = index.get("dialect_options") or {}
            if not (options.get("sqlite_where") is not None or options.get("mysql_length")):
                return True
    return False


def ensure_user_bindings(engine: Engine) -> None:
    """重复启动安全的升级；失败信息只指出字段和处置方式，不回显身份数据。"""
    columns = ("student_id", "phone")
    quote = engine.dialect.identifier_preparer.quote
    table = quote("user")
    with engine.begin() as conn:
        inspector = inspect(conn)
        if not inspector.has_table("user"):
            return
        existing = {column["name"] for column in inspector.get_columns("user")}
        if "phone" not in existing:
            raise RuntimeError("用户表缺少 phone 字段，请先核对原始数据库版本")
        pending = [column for column in columns if not _has_unique_index(inspector, column)]
        if "student_id" in existing and not pending:
            return

        # MySQL DDL 可能隐式提交，因此在任何 DDL 前完成所有可执行的查重。
        for column in pending:
            if column not in existing:
                continue
            quoted = quote(column)
            repeated = conn.execute(text(
                f"SELECT 1 FROM {table} WHERE {quoted} IS NOT NULL "
                f"GROUP BY {quoted} HAVING COUNT(*) > 1 LIMIT 1"
            )).first()
            if repeated:
                raise RuntimeError(
                    f"用户绑定升级暂停：{column} 存在重复值，请备份并人工核对后重试"
                )

        if "student_id" not in existing:
            conn.execute(text(f"ALTER TABLE {table} ADD COLUMN student_id VARCHAR(20) NULL"))
        for column in pending:
            # 字段名与索引名来自固定白名单，不接受用户输入。
            index = quote(f"ux_user_{column}")
            conn.execute(text(f"CREATE UNIQUE INDEX {index} ON {table} ({quote(column)})"))
