# 邀约状态机、加入退出与全局错误码（D 组 · v0.2）

| 项 | 内容 |
| --- | --- |
| 关联 Issue | #29 #30 #31 #32 #45 #46 #47 #48 |
| 关联代码 | `backend/app/services/invitation_state.py`、`invitation_service.py`、`invitation_expiry.py`、`repositories/invitation_repo.py`、`models/invitation.py`、`core/exceptions.py` |
| 前端 | `frontend/utils/toast.js`、`error.js`、`request.js`、`pages/invitation/*` |
| 测试 | `backend/tests/test_invitation_state_machine.py`、`test_invitation_join_leave.py`、`test_invitation_concurrency.py`、`test_invitation_expiry.py`、`test_exception_handler.py` |

## 1. 状态机

```
recruiting ──满员──▶ full ──到期/结束──▶ finished
     │                │  ▲
     │                │  └──有人退出──▶ recruiting
     └──到期/结束──────┴──▶ finished
```

| 当前状态 | 允许流转到 | 触发方 |
| --- | --- | --- |
| recruiting | full、finished | 加入后达到上限 / 到期 / 发布者手动结束 |
| full | recruiting、finished | 有人退出 / 到期 / 发布者手动结束 |
| finished | —（终态） | — |

约束：

- 状态只能通过 `assert_transition()` 修改，非法流转返回错误码 `42005`，**数据库记录保持不变**；
- `PATCH /api/invitations/{id}/status` 只有发布者可调用，非发布者返回 `42007`；
- `finished` 之后不能再加入、退出，返回 `42006`。

## 2. 加入 / 退出

### 2.1 并发防超员（#29 / #45）

`try_join()` 在**一个事务**里按顺序执行：

1. `SELECT ... FOR UPDATE` 取邀约行锁（MySQL InnoDB 生效；SQLite 退化为写锁）；
2. 校验：邀约存在 → 未到期 → 状态为招募中 → 未重复加入；
3. 条件更新：
   ```sql
   UPDATE invitation
      SET current_count = current_count + 1
    WHERE id = :id AND status = 'recruiting' AND current_count < max_count;
   ```
   `rowcount = 0` 说明名额已被别人抢走，直接返回 `42002`；
4. 写入 `invitation_participant`，`(invitation_id, user_id)` 唯一约束兜住「同一人并发点两次」；
5. 人数达到上限时同事务把状态置为 `full`。

即使行锁被绕过（例如 SQLite），第 3 步的条件更新也保证 `current_count` 永远不会超过 `max_count`。

### 2.2 退出

- 删除参与者记录、人数 -1（发布者固定占 1 个名额，人数不会降到 0）；
- `full` 状态下有人退出 → 状态回到 `recruiting`；
- 未加入返回 `42004`，已结束返回 `42006`。

## 3. 过期自动结束（#32）

两层保障：

| 层次 | 实现 | 作用 |
| --- | --- | --- |
| 后台任务 | `asyncio` 循环，默认每 60s 扫描 `start_time <= now` 的招募中/已满邀约，批量置 `finished` | 到期状态最多滞后 1 个扫描周期 |
| 懒过期兜底 | 加入接口、广场列表、详情接口读写前各扫一次 | 后台任务未跑到时也不会出现过期仍可加入 |

可通过环境变量关闭/调整：`INVITATION_EXPIRY_ENABLED`、`INVITATION_EXPIRY_INTERVAL_SECONDS`。

## 4. 错误码

统一响应体：`{"code": int, "msg": str, "data": Any}`，任何分支都不返回堆栈。

| code | HTTP | 含义 | 前端表现 |
| --- | --- | --- | --- |
| 0 | 200 | 成功 | — |
| 400 | 400 | 通用请求错误 | toast |
| 401 | 401 | 未登录 / 令牌失效 | toast + 跳登录页（并发只跳一次） |
| 403 | 403 | 无权限 | toast |
| 404 | 404 | 资源不存在 | 空状态 / toast |
| 40001 | 422 | 参数校验失败 | 字段定位 + toast |
| 42001 | 404 | 邀约不存在或已下线 | 详情页空状态 |
| 42002 | 409 | 名额已满 | toast + 刷新详情 |
| 42003 | 409 | 重复加入 | toast |
| 42004 | 400 | 尚未加入 | toast |
| 42005 | 409 | 非法状态流转 | toast，数据不变 |
| 42006 | 409 | 邀约已结束 | toast + 刷新详情 |
| 42007 | 403 | 非发布者改状态 | toast |
| 50001 | 500 | 服务器内部异常 | 兜底 toast |

前端：`utils/error.js` 维护 code → 中文文案，`utils/request.js` 统一拦截并交给 `utils/toast.js`；
toast 队列同一时刻只展示 1 条、最多排队 2 条、1 秒内相同文案去重，避免连续报错刷屏（#46）。

## 5. 数据与迁移

- 新表：`invitation`（含 `status` / `start_time` / `current_count`）、`invitation_participant`（唯一约束）；
- 开发/测试用 SQLite（`backend/var/campus_mate.db`，已 gitignore），生产用 `DATABASE_URL=mysql+pymysql://...`；
- 时间统一按 UTC naive 入库、读出补 `UTC` 时区，避免 MySQL DATETIME 丢时区导致 8 小时偏移；
- 重启后状态从数据库读取，不再依赖进程内存（#29 验收项）。

## 6. 验证方式

```bash
cd backend
ruff check app tests
pytest --cov=app --cov-fail-under=40
```

并发用例用 `threading.Barrier` 对齐 12 个线程同时抢 4 个剩余名额，断言成功恰好 4 次、
`current_count == max_count`、参与者 4 条，连续多轮运行结果一致。
