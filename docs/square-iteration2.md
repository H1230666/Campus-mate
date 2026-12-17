# 广场与详情第二轮改造（Gyuuu333）

基于PR #95的数据库分支 feat/b-61-mysql（6c6a124），新增广场只读SQLAlchemy仓储、
签名游标分页、类型/状态/日期组合筛选、详情已结束/取消展示、查询参数上限与异常UI。
复用数据库层属于队友原有成果，本次不重复认领。

实际任务：#65 #66 #67 #68 #82 #83 #84 #85。

## 本地验证

- 在 backend 目录运行 python -m pytest -q。默认强制使用内存 SQLite，避免继承开发库配置。
- 在仓库根目录运行 node frontend/tests/square.test.cjs，覆盖详情和请求配置 9 项、列表交互 16 项。
- 在 backend 目录运行 python tools/verify_square_database.py，使用独立的 SQLite 文件验证跨进程读取、翻页和组合筛选。
- 微信模拟器另验多页列表返回、断网后重试和已结束详情。Node 测试不覆盖真机渲染。

## 接口

GET /api/invitations：兼容page/page_size，支持pageSize别名并限制最大50；
新增start_from/start_to（ISO8601含时区）与cursor，响应增加has_more/next_cursor。
前端翻页使用cursor避免offset受新插入影响，游标绑定筛选并30分钟过期；
旧page-only接口仍兼容offset，不保证动态插入期间的稳定翻页。
已删除或修改筛选字段的记录以当前数据库为准，不声称完整历史快照。

详情增加stored_status/display_status/is_expired/can_join/state_message；
已过开始时间按“已经开始或结束”展示，只读不写队友状态机。

## MySQL验证

.github/workflows/square-mysql.yml 在PR中启动一次性MySQL8服务验证。
该工作流的固定口令仅用于临时CI测试服务，不是外部数据库凭据。
本机有测试库时，设置DATABASE_URL后从backend运行：
python tools/verify_square_database.py --mysql --output verification-mysql.json
脚本只清理本轮带唯一标记的验收数据，使用独立测试库。

## CI 与合并顺序

工作流统一放在 .github/workflows/。ci.yml 的 pull_request 事件不限定目标分支，
以便 #114、#115、#116 等以上游功能分支为目标的 PR 也能执行检查。
MySQL 工作流按文件路径触发，结果以相应版本的 Actions 记录为准。
按查询、详情、广场 UI、CI 的顺序集成，进入 main 后核对关联任务。

本轮查询、页面、测试和文档使用 AI 辅助实现与验证。
