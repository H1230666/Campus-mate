# 广场与详情第二轮改造（Gyuuu333）

基于PR #95的数据库分支 feat/b-61-mysql（207b0adf），新增广场只读SQLAlchemy仓储、
签名游标分页、类型/状态/日期组合筛选、详情已结束/取消展示、查询参数上限与异常UI。
复用数据库层属于队友原有成果，本次不重复认领。

实际任务：#65 #66 #67 #68 #82 #83 #84 #85。

## 验证

当前依赖分支本地完整后端106 passed，app行覆盖率89.25%；前端交互20 passed。
此前包含队友其他后端功能的本地整合版本为137 passed / 93.01%，两者基线不同，
本PR采用106项这个结果。已通过微信工具离线WXML/WXSS及JS检查；
已保留用户模拟器的类型与日期筛选截图。MySQL运行与远端CI尚待实际执行。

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

## AI辅助

本次查询、UI与测试由AI辅助生成并本地验证。提交人应理解、改造、复测，
在个人说明中如实描述承担范围；上传不代表评审、CI、合并或MySQL验收已经完成。
