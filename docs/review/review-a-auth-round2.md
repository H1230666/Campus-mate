# 第二轮用户模块 / 鉴权评审记录（B → A）

| 项目 | 内容 |
| --- | --- |
| 评审人 | 宋沛蕾（组员 B，@kindly-cs） |
| 被评审人 | 何佳欣（组员 A，@H1230666） |
| 评审范围 | 用户持久化、注册/登录/JWT、资料编辑、未登录守卫 |
| 记录时间 | 2026-12-17 |

## 一、PR 评审明细

### 1. #92 用户持久化、唯一约束回滚与 Repository 测试

- 初次评审：`Request changes`，5 条行内意见；
- 主要问题：
  1. 重复建立 Engine / SessionLocal / Base，和 B 的 `app/db` 基础设施冲突，`create_all` 可能漏建用户表；
  2. 注册/登录失败抛 `ValueError`，全局异常处理只识别 `BusinessException`，会变成 500；
  3. 登录 token 的 sub 使用 `user.id`，但既有 `get_current_user_openid` 与 `/api/user/*` 路由按 openid 处理；
  4. `login_user` 直接返回 ORM `User`，存在带出 `password_hash` 的风险；
  5. auth service/router 未真正接入数据库及路由；
- 结果：A 删除重复 DB/auth 层，只保留 `user_repo`（CRUD、唯一冲突回滚）和 Repository 测试；B 复审后 `Approve`；#92 后续合入 main。

### 2. #94 注册/登录与微信登录统一

- 评审：`Request changes`，1 条行内意见；
- 主要问题：`wx_login` 签发 `token_type="openid"`，但 `/api/user/info` 依赖 `user_id` 类型 token；前端默认走微信登录后进入个人主页会 401；账号登录返回 `access_token`，与前端 `onLoginSuccess` 读取的 `data.token` 不一致；
- 结果：A 改为 openid 查/建数据库用户并签发 user_id token，前端统一读取 `access_token`，补 wx 登录→/info 测试；B 复审 `Approve`。

### 3. #109 用户注册、登录、JWT 与资料鉴权

- 评审：`Approve`；
- 确认点：`BusinessException` 对应 400/401；密码使用 pwdlib 哈希；token 区分 user_id/openid；`/info` 按 user_id 查库并校验禁用状态；测试覆盖注册、重复用户名、登录、过期 token、禁用账号、越权修改。

### 4. #110 资料编辑与即时回显

- 评审：`Approve`（A 之后 sync 了 #92/#109 的依赖，再次复审并 `Approve`）；
- 确认点：昵称与 HTTPS 头像校验前后端一致；只允许修改本人；保存后即时回显；测试覆盖非法昵称、`javascript:` 头像及 avatar/nickname roundtrip。

### 5. #111 未登录守卫与登录后返回原页面

- 评审：`Comment`；
- 意见：代码本身合理，但该 PR 修改了 `frontend/pages/publish/index.js` 和 `utils/api.js`，而 B 的 #97 正在重写发布页；建议等 #97 合并后再 rebase/合入，避免发布页冲突。

## 二、跨组员协作

- 对 C 的 #108（广场第二轮，基于 `feat/b-61-mysql`）提出合并顺序风险：#108 与 #96 都会修改 `backend/app/routers/square.py`、`backend/tests/test_exception_handler.py`，建议按 `#95 → #96 → #108` 的顺序合并，避免互相覆盖。

## 三、第二轮统计

- 有效评审反馈：**7 条**（#92 5 条、#94 1 条、#111 1 条）；
- `Request changes → 修复 → Approve` 闭环：**2 次**（#92、#94）；
- 直接 Approve：**3 次**（#109、#110 初次及 sync 后）；
- 与第一轮（9 条、3 次 Request changes）合计：**16 条有效评审意见、5 次 Request changes 闭环**。

## 四、结论

第二轮评审不仅指出了重复基础设施、异常处理、身份标识和敏感字段泄露等实现问题，也通过行内评论和复审推动 A 完成了从“功能能跑”到“数据库/鉴权语义一致、测试可回归”的收敛。已合并的 #92、#94、#109、#110 与 B 的 #95–#98 一同进入 main；#111 仍由 A 处理，B 已给出合并顺序意见。
