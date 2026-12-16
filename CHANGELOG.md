# Changelog

## [Unreleased] - D 组邀约状态机加固

### Added
- **邀约持久化（#29）**：新增 `invitation` / `invitation_participant` 两张表与 `app/db.py` 连接层，开发/测试用 SQLite、生产用 MySQL（`mysql+pymysql`），邀约状态与人数重启不丢
- **完整状态机（#29 / #47）**：`recruiting / full / finished` 三态，流转集中在 `services/invitation_state.py`，非法流转返回 `42005` 且不改库
- **加入 / 退出（#30）**：`POST /{id}/join`、`DELETE /{id}/join`、`POST /{id}/leave`、`GET /{id}/participants`；参与者入库、人数增减、满员自动置满、退出后回到招募中
- **并发防超员（#29 / #45）**：行锁 + 条件更新双保险，`(invitation_id, user_id)` 唯一约束防止重复加入
- **过期自动结束（#32）**：后台 asyncio 扫描任务 + 加入/列表/详情懒过期兜底，到期邀约状态置为已结束并拒绝加入
- **全局错误码（#31）**：`ErrorCode` 补齐邀约模块 `420xx` 段，参数校验提示带字段定位，所有失败路径统一 `{code, msg, data}` 且不泄露堆栈
- **前端统一提示（#31 / #46）**：新增 `utils/toast.js`（单条展示、最多排队 2 条、1 秒去重）与 `utils/error.js`（错误码 → 中文），发布/详情页统一走该通道，消除重复弹窗
- **详情页加入/退出（#30）**：按钮按状态与「我是否已加入」切换，操作后实时刷新人数
- **测试（#48）**：状态机矩阵、非法流转、加入退出、12 线程并发抢名额、过期扫描、错误响应契约，共新增 45+ 用例
- **文档**：`docs/invitation-state-machine.md`（状态机 / 并发方案 / 错误码表）

### Changed
- `backend/app/repositories/invitation_repo.py` 由内存列表改为数据库实现，对外函数签名保持不变，广场 / 发布 / 草稿模块无需改动
- 种子数据开始时间改为「相对当前时间」，不再出现上线即过期的邀约
- `.env.example` 新增 `DATABASE_URL`、`INVITATION_EXPIRY_ENABLED`、`INVITATION_EXPIRY_INTERVAL_SECONDS`

### Fixed
- 修复并发加入可超过招募人数上限的问题
- 修复已满邀约仍可加入、已结束邀约状态不会自动变更的问题
- 修复请求层与页面各弹一次 toast 导致的提示堆叠

### Known Limitations
- 草稿仍保存在进程内存，迁库由 #21 负责

## [v0.1.0-alpha] - 2026-11-07

中期 Alpha：首个可运行版本，覆盖用户模块、邀约发布/草稿、邀约广场、报名加入与状态流转、统一前后端异常处理，配套工程规范、CI 门禁与中期文档。

### Added
- **用户模块**：#1 用户实体与字段校验、#2 JWT 登录态鉴权中间件与密钥外置、#3 小程序登录授权兜底与 token 存储
- **邀约发布**：#5 发布接口与表单校验、#6 草稿暂存与恢复、#7 发布表单页与草稿恢复
- **邀约广场**：#16 分页与类型筛选、#18 详情接口、#19 广场列表与详情页、#50 状态筛选（全部 / 招募中 / 已满）与详情时间格式化
- **报名与状态流转**：#38 报名加入邀约接口、招募状态流转（招募中 / 已满）、招募人数上限控制
- **全局异常**：#36 后端统一错误码与异常拦截器（ErrorCode / BusinessException）、#37 前端全局异常处理、网络错误弹窗与兜底错误页
- **工程规范**：`CONTRIBUTING.md`、Issue / PR 模板、`.env.example`
- **CI**：`.github/workflows/ci.yml`（ruff / pytest 覆盖率 ≥40% 门禁 / compileall + 小程序 JS 语法检查）；#48 补充广场边界与非法参数测试并上传覆盖率报告
- **分支保护**：main 需 PR + 至少 1 人 Approve + CI 通过，禁强推、禁删除
- **文档**：`docs/SRS.md`、架构文档（Mermaid 架构图 / ER 图 / 7 条 ADR）、会议记录 ×2、`docs/branch-protection.md`、#49 个人工程贡献说明书

### Changed
- 目录结构收敛：删除根目录早期试点目录与旧扁平副本（`api/` `core/` `models/` `schemas/` `tests/`、根 `main.py`、早期小程序试点 `miniprogram/`），共 45 个文件、约 653 行；后端统一为 `backend/app/` 分层（router / service / repository / schemas / core），测试位于 `backend/tests/`，前端统一为 `frontend/`（#53）

### Fixed
- 修复 JWT 密钥硬编码兜底：非 dev 环境未配置 `AUTH_SECRET` 时启动即失败
- 修复密码明文存储：模型改用 `password_hash`
- 修复 wx-login 把前端 code 当 openid 的问题，mock 仅在 dev 环境开启
- 邀约筛选重构为单次遍历，补充组合条件 / 招募中 / 无匹配等边界用例

### Known Limitations
- 数据仍为进程内内存实现，重启丢数据，未接入 MySQL
- 微信登录未接入 jscode2session，非 dev 环境不可用
- 邀约状态机仅实现「招募中 / 已满」两态
