# 头像上传接口与前端组件（#127）

C 组交付：头像选择组件 + 需登录的上传接口 + 持久化与回显。
本文同时作为「接口说明」提交材料（#127 验收要求）。

## 一、接口

| 项目 | 内容 |
| --- | --- |
| 方法与路径 | `POST /api/user/avatar` |
| 鉴权 | `Authorization: Bearer <token>`（用户身份取自令牌，请求体不接受 user_id） |
| 请求体 | `multipart/form-data`，字段名 `file` |
| 成功响应 | `200 {"code":200,"msg":"头像上传成功","data":{"avatar":"http://<本次请求的host>/static/avatars/<32位hex>.jpg"}}` |
| 读取头像 | `GET /static/avatars/{filename}`，带 `Cache-Control: public, max-age=86400, immutable` |

### 地址规则（数据库只存相对路径）

| 位置 | 存什么 | 例子 |
| --- | --- | --- |
| 数据库 `user.avatar` | 相对路径 | `/static/avatars/4778da46f58b4e9fbd02025749d1a1fa.png` |
| 接口出参（注册、登录、微信登录、`GET/PUT /api/user/info`、上传） | 绝对地址，按**本次请求的 host** 现拼 | 模拟器 `http://127.0.0.1:8000/static/...`；真机 `http://192.168.1.23:8000/static/...` |

这样换 IP、换域名、上 HTTPS 都不需要改数据；历史头像也不会因为旧地址失效。反向代理改写了 host 时，用 `AVATAR_PUBLIC_BASE` 显式指定，优先级高于请求 host。
出参里遇到历史遗留的绝对地址（旧版本写入的）原样返回，不会被二次拼接。

失败响应沿用统一错误体 `{code,msg,data}`：

| 场景 | HTTP | msg |
| --- | --- | --- |
| 未携带 / 过期令牌 | 401 | `未携带 token，请先登录` / `token 无效或已过期，请重新登录` |
| 空文件 | 400 | `请选择头像图片` |
| 超过体积上限 | 400 | `头像图片不能超过 2MB` |
| 内容不是图片、或不是 JPG/PNG/WEBP | 400 | `图片格式不正确，请选择 JPG/PNG/WEBP 图片` |
| 像素总量超过 4000 万 | 400 | `图片尺寸过大，请选择 4000 万像素以内的图片` |
| 用户不存在 | 404 | `用户不存在` |
| 账号停用 | 401 | `账号已停用` |

### 服务端校验

1. **只认内容，不认文件名和 Content-Type**：Pillow 解码 + `verify()`，再按真实格式白名单（JPEG/PNG/WEBP）判断；GIF、SVG、改扩展名的文本一律拒绝。
2. **体积**：默认 2MB，由 `AVATAR_MAX_BYTES` 覆盖；路由只读取 `上限 + 1` 字节，超大文件不会整包进内存。
3. **重编码**：`exif_transpose` 摆正方向后重编码，最长边压到 1024，顺带丢掉 EXIF（定位、机型）与文件尾部追加数据。
4. **本人限定**：`get_current_user_id` 从 JWT 取用户，改的永远是令牌所属账号；账号停用（`is_active=False`）直接 401。
5. **独立存储名**：`uuid4().hex` + 真实格式后缀，不沿用上传文件名，避免覆盖与路径注入；换头像时删除旧文件（只删符合命名规则的文件）。
6. **唯一写入口**：`UserCreate` / `UserUpdate` 不再有 `avatar` 字段，注册和 `PUT /api/user/info` 传 `avatar` 一律 422。否则资料接口就能把头像指到任意外链（含跟踪像素），绕过上面整条校验。
7. **并发**：同一用户两次并发上传时用进程内写锁串行化「落盘 + 更新 + 删旧」，拿锁后重新读旧值，保证只留最后一张，不产生孤儿文件（单进程部署前提）。

### 配置

`.env.example` 已补：

```dotenv
# 默认不配置：出参按本次请求的 host 拼，模拟器/真机各自自动对上
# AVATAR_PUBLIC_BASE=https://api.example.com   # 仅反向代理改写 host 时才需要
# AVATAR_STORAGE_DIR=            # 默认 backend/static/avatars
# AVATAR_MAX_BYTES=2097152       # 默认 2MB
```

**真机 / 局域网调试**：头像地址里的 host 就是请求打到后端的那个 host。用真机验收时，后端必须监听 `0.0.0.0`（`uvicorn app.main:app --host 0.0.0.0 --port 8000`），且小程序的 `apiBaseUrl` 填局域网 IP（如 `http://192.168.1.23:8000`），否则真机只会看到 `127.0.0.1` 而加载不出图片。上线换成 https 域名后同样不需要改代码。

头像目录已加入 `.gitignore`，运行时产物不入库。

## 二、前端组件

路径：`frontend/components/avatar-picker/`

| 属性 | 类型 | 默认 | 说明 |
| --- | --- | --- | --- |
| `avatar` | String | `''` | 当前头像地址，一般传 `/api/user/info` 的 `avatar` |
| `disabled` | Boolean | `false` | 只读场景置 true |
| `maxSize` | Number | 2MB | 本地预检上限，服务端仍会再判一次 |

| 事件 | detail | 说明 |
| --- | --- | --- |
| `updated` | `{avatar, token}` | 上传成功，`avatar` 为服务端持久化后的地址，可直接写回页面 |

组件提供：微信头像（`open-type="chooseAvatar"`）、相册选择（`wx.chooseMedia`）、预览、取消、默认头像（无图片时显示占位符，不额外引入静态资源）、上传中禁用、失败保留已选图片可直接重试、401 走 `session.unauthorized` 统一跳登录。

补充两条行为：

- 提示文案里的体积上限由 `maxSize` 属性驱动（`maxSizeText`），改属性文案自动跟着变，不再写死「2MB」；父级 `disabled` 时「确认更换」一并置灰。
- 上传响应回来时会比对「发起请求时的 token」与「当前 token」，不一致（上传中退出 / 换号）直接丢弃：不覆写 `displayUrl`、不写 `avatarCache`、不抛 `updated`，避免串号。

`utils/avatar.js` 是纯函数层（扩展名、体积、地址判断、体积文案），与 `wx.*` 解耦，便于单测。

### D 组接入个人中心（#131）的最小改动

```xml
<avatar-picker avatar="{{avatar}}" bind:updated="onAvatarUpdated" />
```

```json
{ "usingComponents": { "avatar-picker": "/components/avatar-picker/index" } }
```

`#131` 里已经预留了 `onAvatarUpdated(url)` 与 `avatarCache` 清理，回调直接换成组件事件即可。两点注意事项：

1. **`AVATAR_PATTERN` 要允许 http 与端口**：出参是带 host 的绝对地址（本地为 `http://127.0.0.1:8000/...`，真机为 `http://192.168.x.x:8000/...`）。若校验只接受 `https://` 且主机段不允许端口，本地与真机都会被拦，建议
   `/^https?:\/\/[A-Za-z0-9.-]+(:\d{1,5})?\/[^\s<>]+$/`。
2. 组件自己会写 `avatarCache = {userId, avatar}`，个人中心退出登录时清 `avatarCache` 即可，不需要额外逻辑。

### 验收页（仅本地演示，未注册进 app.json）

`frontend/pages/avatar-demo/index` 只用于 #127 的截图与联调，页面上有验收要点清单。已按评审意见从 `app.json` 的 `pages` 中移出——这样线上任何用户都无法直接打开这个无鉴权演示页。要在开发者工具里看它，用「添加编译模式」，把启动页面填成 `pages/avatar-demo/index`。

## 三、测试

后端（`backend/tests/test_user_avatar.py` + `test_user_auth.py`、`test_user_boundary.py` 相关用例）：

- 上传 PNG 成功 → 资料回显同一地址 → 该地址可直接读到 `image/png`，且带 `immutable`
- 落库是相对路径；出参按请求 host 拼绝对地址（`testserver` / `192.168.1.23` 两种 host 各验一次）
- `AVATAR_PUBLIC_BASE` 显式配置优先于请求 host
- JPEG 重编码后 EXIF 清空、长边 ≤ 1024
- 非图片内容 / GIF 被拒，且失败不改动资料
- 超过体积上限被拒
- 未登录、无效令牌均 401；账号停用后上传也 401 且不落盘
- 换头像后旧文件被删除，目录里只剩一张；同用户并发两次上传只留最后一张
- 头像路由拒绝不存在的文件名与目录穿越
- 资料接口 / 注册接口均拒绝 `avatar` 字段（422），头像只能走上传接口

前端（`frontend/tests/avatar.test.cjs`），CI 已新增独立步骤 `node --test frontend/tests/avatar.test.cjs`：

- 只展示 http(s) 持久化地址，临时路径不当作最终头像
- 缓存按 userId 隔离，切换账号不串头像
- 超限 / 扩展名不支持 → 不发请求，只提示
- 选择后预览、取消不改原头像
- 确认上传的参数（路径、字段名、Bearer）与成功后的回显、缓存、`updated` 事件
- 上传途中切换账号 → 旧响应被丢弃（不覆写、不写缓存、不抛事件）
- 上传失败保留原头像与已选图片；体积 / 像素 / 格式三类提示分开
- 401 走统一跳登录；未登录不发请求
- 微信头像先读文件大小再进入预览
- 提示文案跟随 `maxSize` 属性

本地执行结果：`pytest backend -q` 271 项通过、`ruff` All checks passed、`node --test frontend/tests/*.test.cjs` 70 项通过。

## 四、隐私与截图要求

- 测试与文档中的手机号、学号均为虚构值；截图里不出现真实令牌、真实手机号。
- 截图建议 4 张：默认头像、选择后预览、上传成功回显、退出重进后仍保留。
- 头像地址是随机文件名，不含用户 ID，不能据此枚举他人头像。
