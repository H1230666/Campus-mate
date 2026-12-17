# 数据持久化说明（v0.2.0-beta）

## 1. 为什么改

Alpha 阶段邀约、草稿保存在进程内列表/字典中，服务重启即丢失。v0.2 起统一使用
SQLAlchemy 2.0 ORM 持久化，生产/答辩环境使用 MySQL 8.0，本地与 CI 默认 SQLite。

## 2. 配置

复制根目录 `.env.example` 为 `.env`（或直接设置环境变量）：

```ini
APP_ENV=dev
AUTH_SECRET=<至少 32 位随机串>
DATABASE_URL=mysql+pymysql://campus:campus@127.0.0.1:3306/campus_mate?charset=utf8mb4
```

没有 MySQL 时可以不配 `DATABASE_URL`，默认使用 `sqlite:///./campus_mate.db`，功能一致。

应用启动时会自动读取仓库根目录 `.env`（`python-dotenv`，已有环境变量优先）；也可以在启动
Uvicorn 时显式指定 `--env-file ../.env`，两种方式等价。

首次启动时应用会自动：

1. `Base.metadata.create_all()` 建表；
2. 空库时写入 8 条演示邀约；
3. 清理超过 14 天未更新的草稿（应用启动时 + 每次草稿列表/详情/保存/更新/读取时触发）。

也可以手动执行 `backend/sql/schema.sql` 建库建表。

## 3. 表结构

| 表 | 说明 | 关键字段 / 约束 |
| --- | --- | --- |
| `invitation` | 邀约主表 | `status`、`type`、`start_time` 索引；`(publisher_id, client_request_id)` 唯一，保证重复提交幂等 |
| `invitation_draft` | 用户草稿表 | `publisher_id`、`updated_at` 索引；一个用户可有多份草稿 |

完整 DDL 见 `backend/sql/schema.sql`，与 `app/models/invitation.py` 中的 ORM 模型一一对应。

## 4. 数据访问层

- `app/db/session.py`：读取 `DATABASE_URL`，创建 Engine / Session；测试使用内存 SQLite。
- `app/db/seed.py`：演示数据。
- `app/repositories/invitation_repo.py`：邀约与草稿的全部 SQL 操作，路由/服务不直接接触 Session。
- 事务：写操作统一 `commit`，异常回滚；报名使用 `SELECT ... FOR UPDATE`（MySQL）避免并发超员。

## 5. 验证“重启不丢数据”

```bash
# 1. 启动（自动读取根目录 .env；也可显式 --env-file ../.env）
cd backend
uvicorn app.main:app --reload --env-file ../.env
# 2. 发布一条邀约（X-User-Id 仅 dev/test 可用）
curl -X POST http://127.0.0.1:8000/api/invitations \
  -H "Content-Type: application/json" -H "X-User-Id: 9001" \
  -d '{"title":"重启验证搭子","type":"study","location":"图书馆","start_time":"2026-12-20T11:00:00Z","max_count":4}'
# 3. Ctrl+C 停止后重新启动，再查询
curl http://127.0.0.1:8000/api/invitations/9
```

## 6. 已知限制

- 建表使用 `create_all`，尚未引入 Alembic；字段变更需要手动迁移。
- SQLite 下 `FOR UPDATE` 无效，并发报名保护以 MySQL 为准；测试覆盖逻辑分支。
- 演示数据仅在空库时写入，重置可删除 `campus_mate.db` 或清空 `invitation` 表。
