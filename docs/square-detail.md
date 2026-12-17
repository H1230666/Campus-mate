# 邀约详情边界与只读展示

Gyuuu333，关联 #66/#82/#85，依赖广场查询PR。
详情增加 stored_status/display_status/is_expired/can_join/state_message。
开始时间已过时展示结束，满员和取消状态禁止加入；只读查询不改队友状态机。
非法ID在后端和页面拦截；不存在与网络故障分别提示，网络失败可以重试。
后端补充15项参数化执行案例；前端9项页面/请求逻辑案例。
每次请求时读取当前 API 地址。配置未就绪时显示重试提示，避免向无效地址发请求。
前端本地命令：node frontend/tests/square-detail.test.cjs。
这些是Node页面桩测试，微信模拟器验收和新PR的CI结果需另行记录。
AI辅助实现；保留队友数据库层归属。
