# 用户注册与身份信息绑定（#125）

## 范围和约定

新账号通过学号、手机号、昵称和密码完成登记。学号与手机号分别唯一，并且保存于同一个用户 ID。密码沿用原 Argon2 哈希。未接入学校身份认证或短信验证码，本功能不证明学籍、手机号归属或身份真实性。

| 字段 | 规则 |
| --- | --- |
| student_id | 必填字符串，8–20 位 ASCII 数字，保留前导零。不得符合下述手机号格式，以便无歧义识别登录方式。课程项目暂用此规则，学校账号格式有明确要求后再统一调整。 |
| phone | 必填字符串，符合 `^1[3-9][0-9]{9}$`。 |
| nickname | 必填字符串，1–32 个汉字、英文字母、数字、下划线或短横线。 |
| password | 必填字符串，6–32 个字符，首尾不能有空格。 |
| username | 选填，兼容 3–20 位英文字母、数字、下划线的旧客户端字段。省略时后端生成随机内部别名，勿直接拿学号或手机号作为公开用户名。 |
| avatar | 选填；保持原 HTTPS 图片链接规则。 |

以下示例仅用虚构的测试数据。不要在截图、日志或公开页面展示真实学号、手机号、密码、JWT。

## B 组联调（#126）

### 注册

`POST /api/user/register`，JSON 请求体。

```json
{
  "student_id": "000000000001",
  "phone": "19900000001",
  "nickname": "测试用户",
  "password": "test-only-123"
}
```

确认密码只由前端校验，不随请求发送。需要两个绑定字段同时提供，旧版只提交 username/password 的注册请求将返回 422。已经注册的旧账户无需重新注册。

成功响应 HTTP 200，原有 `{"code":200,"msg":"注册成功","data":{...}}` 格式保持不变。注册完成后返回登录页，不假设注册接口已经签发令牌。

### 登录

`POST /api/user/login`，JSON 请求体。学号、手机号均使用 `account` 字段，客户端不需要额外传登录类型。

```json
{"account": "000000000001", "password": "test-only-123"}
```

```json
{"account": "19900000001", "password": "test-only-123"}
```

旧账户可继续发送 `{"username":"legacy_name","password":"..."}`。account 中不属于学号、手机号格式的普通用户名也可走旧用户名登录。若旧用户名恰好满足学号或手机号格式，必须显式发送 username。学号、手机号匹配失败时不会尝试匹配同名旧 username，以免误登录其他账户。客户端请提供旧账号登录入口。account 与 username 必须且只能提供一个。

两种绑定方式登录均返回 HTTP 200，原有结构 `data.access_token`、`data.token_type`、`data.user` 保持不变，令牌身份仍是用户数据库 ID。

### 失败提示

| HTTP 状态 | 处理方法 |
| --- | --- |
| 400 | 重复绑定时返回“学号已绑定”“手机号已绑定”或并发冲突提示；保留表单，定位提示。 |
| 401 | 登录失败或账户不可用；保留现有中文提示。 |
| 422 | 缺失或错误的字段。根据响应 data 中的 loc 定位字段，以本地中文提示说明规则。 |
| 5xx/网络错误 | 显示通用中文提示，允许重试，不回显堆栈。 |

同一账号学号和手机号应返回同一个 ID。提交注册时应禁用重复操作，数据库唯一索引会兜底并发请求。

## D 组联调（#128）

`GET /api/user/info` 需要 `Authorization: Bearer <access_token>`。只读取当前用户资料。原 data 字段保留，包括 id、username、nickname、phone、avatar 和时间字段。此外返回：

| 字段 | 值或含义 |
| --- | --- |
| student_id | 学号字符串，旧账户或未绑定微信账号为 null |
| phone_masked | 脱敏手机号，例如 199****0001，缺失为 null |
| identity_bound | 两个标识都已登记时为 true，否则为 false |

个人中心优先展示 phone_masked，不将完整 phone 写入页面、缓存、其他用户资料或日志。旧 API 的 phone 仅保留给本人兼容用途。普通资料保存时只提交需修改的昵称、头像等字段，禁止传 student_id，已绑定手机号只读。未绑定旧账户原有 phone 字段仍可作为联系信息维护，但它同样受唯一约束，且不会自动成为登录标识。既有微信登录流程没有自动获得学号，不应显示身份已认证。

## 数据库升级（MySQL 8 与 SQLite）

`app.db.session.init_db()` 首次部署由 ORM 创建新表；对已存在的 user 表调用 `ensure_user_bindings`。此升级新增可空 VARCHAR(20) 的 student_id，并为 student_id 与 phone 建立单列唯一索引。旧账号的 student_id 保持 NULL，旧手机号、用户名、哈希、ID、openid 及邀约数据保持原样。空值允许多个，已填写的值不得重复。

升级步骤：

1. 停止现有后端进程及其他用户表写入，备份完整数据库。SQLite 应在停服务后备份数据库及其 WAL（若有），MySQL 使用管理员批准的备份流程。
2. 检查旧手机号是否重复。升级前可在目标数据库执行只返回重复分组数量的核查，MySQL 和 SQLite 均可执行：

   ```sql
   SELECT COUNT(*) AS duplicate_phone_groups
   FROM (
     SELECT phone FROM `user` WHERE phone IS NOT NULL
     GROUP BY phone HAVING COUNT(*) > 1
   ) AS duplicate_groups;
   ```

   若以前已经添加 student_id，也对该列执行同样核查。存在冲突时请授权管理员在私下核对归属与历史记录，不能自动删除、重置手机号或合并账号。
3. 在备份的数据库副本上启动新版本（`cd backend` 后 `python -m uvicorn app.main:app`），启动时自动前置查重，然后升级。重复数据将使启动失败，不执行新增字段、索引的 DDL。新表直接创建所需约束。
4. MySQL 执行 `SHOW INDEX FROM user;`，SQLite 执行 `PRAGMA index_list('user');`，确认存在 student_id 和 phone 的单列唯一索引。再次启动保持原结果。完成测试后再升级实际使用的库。

MySQL 的 DDL 可能隐式提交，不能把多条 DDL 当成一个可回滚的事务。若升级中途失败，先核实实际列和索引，再修复冲突后重试；函数会识别已经完成的操作。不要在多个进程并发启动时升级。

### 回滚

这是前向兼容的新增列与约束。旧程序通常能够读取新表，但可能不识别重复手机号的数据库错误，且不会处理学号登录。部署失败可先停服务，再恢复升级前完整数据库备份与旧版本代码（恢复备份会覆盖备份后写入的数据，须先另行备份并核对）。如果已经完成正式注册，应保留新绑定数据，优先修复代码后前向部署；不要简单删除 student_id 或唯一索引。未自动执行任何删除数据的回滚动作。

## 验证

```bash
cd backend
python -m pip install -r requirements.txt
python -m pytest tests/test_user_binding.py tests/test_user_binding_migration.py -q
python -m pytest -q
```

覆盖身份字段要求、双方式登录、重复绑定、数据库约束兜底、并发冲突、旧用户名及微信登录、资料更新保护、旧表升级和重复数据阻断。
