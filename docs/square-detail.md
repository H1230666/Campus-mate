# 邀约详情边界与只读展示

Gyuuu333，关联 #66/#82/#85，依赖广场查询PR。
详情增加 stored_status/display_status/is_expired/can_join/state_message。
开始时间已过时展示结束，满员和取消状态禁止加入；只读查询不改队友状态机。
非法ID在后端和页面拦截；不存在与网络故障分别提示，网络失败可以重试。
非法 ID 返回 HTTP 422 / 40001；不存在或已下线返回 HTTP 404 / 42001。
后端详情回归 17 项；前端详情和请求回归 10 项。
每次请求时读取当前 API 地址。配置未就绪时显示重试提示，避免向无效地址发请求。
前端本地命令：node frontend/tests/square-detail.test.cjs。
这些是Node页面桩测试，微信模拟器验收和新PR的CI结果需另行记录。
AI辅助实现；保留队友数据库层归属。

## 与 #103 报名功能联调

公开详情按请求读取登录态。匿名用户的 joined 为 false；发布者或已报名者为 true，
此时 can_join 为 false。participants 只列报名成员（user_id、joined_at），不含发布者；
participant_count 是列表长度，current_count 仍读邀约表中含发布者的总人数。
can_leave 仅对尚未开始且处于招募中或已满的邀约的报名成员为 true；发布者不能退出。
已结束或已取消的邀约不显示加入和退出按钮。已取消邀约的加入、退出请求均返回 HTTP 409 / 42005。
直接打开无效或不存在的详情时，可用「返回广场」进入列表。
接入 #103 的参与者模型前，旧库没有成员明细，列表为空、明细计数为 0，不反推用户身份。

建议先合 #112。后续集成 #103 时保留广场的分页路由、详情响应模型和状态计算，
接入 #103 的参与者表、加入/退出接口、详情交互和可选身份依赖，保留主线的账号状态校验。
在 backend 运行 python -m pytest tests/test_square*.py tests/test_invitation_participants.py，
再用同一账号核对加入、退出后 GET /api/invitations/{id} 的 joined、成员列表与人数。
