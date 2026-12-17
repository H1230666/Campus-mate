# Changelog

## [Unreleased] - v0.2-beta（D 组邀约状态机专项）

### Added
- **#69 状态机落库**：邀约状态补全 `recruiting / full / finished` 三态，新增状态机模块统一定义合法流转；报名走 `SELECT ... FOR UPDATE` 行锁 + 条件更新，满员自动置 `full`，并发不超员
- **#70 加入 / 退出**：新增 `invitation_participant` 参与者表（唯一约束防重复加入）、`POST /api/invitations/{id}/join`、`POST /api/invitations/{id}/leave`、`GET /api/invitations/{id}/participants`；详情返回 `participants / participant_count / joined`；小程序详情页新增加入 / 退出按钮与参与者列表
- **#72 全局错误码**：补齐 42001–42007 邀约业务错误码，`BusinessException` 支持 `data / headers`，HTTP 异常保留 `Allow`、`WWW-Authenticate`；前端按错误码兜底中文提示
- **#88 状态边界**：新增 `PATCH /api/invitations/{id}/status`，仅发布者可改；未满不得置 `full`、人满不得改回 `recruiting`，`finished` 为终态
- **#90 过期自动结束**：启动扫描 + 后台定时扫描 + 报名单条校验 + 广场加载前扫描，四层兜底；到期邀约置为 `finished` 并拒绝报名
- **#87 toast 队列**：新增 `frontend/utils/toast.js`，串行展示、最多排队 2 条、1 秒内同文案去重
- **#89 回归测试**：新增状态流转、并发、加入退出、过期、异常体、端到端闭环用例

### Changed
- 人数口径统一：`current_count` 含发布者，`participants` 不含发布者，恒有 `current_count == participant_count + 1`；种子数据按此口径补齐参与者
- 鉴权收口：带 `Authorization: Bearer <token>` 时严格校验 JWT，未带头时仅 dev/test 兼容 `X-User-Id`
- 满员报名的 HTTP 状态由 400 改为 409（错误码 42002）

### Fixed
- 修复 `_naive_utc` 把数据库中的 naive UTC 当服务器本地时区（CST+8）导致“未来邀约被判为已过期”的问题
- 修复种子邀约活动时间落在过去、启动即被过期任务结束的问题
- 鉴权依赖回查账号状态：账号停用或已删除时旧 token 一律 401，停用账号不能再报名（评审 #103）
- 种子演示参与者只在本次新建演示邀约时写入，已有业务数据的库不再被写入固定演示 ID（评审 #103）

## [v1.0.0] - 2026-12-13（进行中）

### Added
- **发布模块安全加固**（#38）：标题、地点、描述入库前统一做 HTML 转义，脚本类输入以转义文本存储，页面渲染不执行
- **发布页交互优化**（#39）：表单校验失败自动滚动定位并高亮出错表单项，新增「今天 19:00 / 明天 12:00 / 明天 19:00」快捷时间
- **回归测试**（#36 / #40）：用户模块 token、越权、资料编辑回归；发布/草稿 CRUD、幂等、XSS、过期清理等用例

### Fixed
- **发布/草稿遗留 bug**（#37）：发布成功后不再把已提交内容写回本地草稿；草稿按用户隔离本地缓存；过期/已删除草稿保存时自动新建
- **发布页并发放行/定时回写**（C 评审 #97）：`savingDraft` 互斥保证连续点击只创建一份草稿；发布成功和页面卸载时清除本地保存定时器，已发布内容不会被延迟回调写回
- **幂等重放清理草稿**（C 评审 #96）：同一 `client_request_id` 重试返回已有邀约时不再执行草稿清理，避免误删重试期间新建的草稿

## [v0.2.0-beta] - 2026-12-13

### Added
- **MySQL 持久化**（#21）：新增 `app/db`（Engine / Session / 种子数据）、`app/models/invitation.py`（邀约、草稿 ORM）、`backend/sql/schema.sql`；发布、草稿、广场、报名全部改为数据库读写，服务重启不丢数据
- **草稿完整生命周期**（#23）：新增草稿列表、新建、指定更新、删除接口；超过 14 天未更新自动清理；前端新增「草稿箱」页面，可继续编辑或删除
- **发布安全与边界**（#22 / #24）：`client_request_id` 幂等键防止重复创建；人数参数严格整数校验；标题/地点/描述长度与控制字符校验，非法参数统一返回业务错误码

### Changed
- 测试环境切换为内存 SQLite（`tests/conftest.py`），CI 不依赖 MySQL 服务
- 默认 `DATABASE_URL` 支持 MySQL（`mysql+pymysql`）与 SQLite 两种模式

### Fixed
- 修复种子数据创建时间可能晚于当前时间、导致新邀约不在广场首位的问题
- 修复 404 文案不统一（`invitation not found` → 「邀约不存在」）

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
