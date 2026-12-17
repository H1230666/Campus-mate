# 校园搭子小程序 · 架构设计文档

| 项目 | 内容 |
| --- | --- |
| 文档版本 | v0.1（对应里程碑 `v0.1.0-alpha`） |
| 编写人 | 组员 B · 宋沛蕾（GitHub: @kindly-cs） |
| 评审人 | 何佳欣（A）、何佳宇（C）、蓝海欣（D） |
| 更新日期 | 2026-11-05 |
| 关联 Issue | #8（本文档）、#5 / #6（发布与草稿）、#16 / #18（广场）、#11 / #12（状态与异常） |
| 状态 | 随 Alpha 代码同步维护，答辩前冻结 |

> 本文所有图表均使用 Mermaid 源码内嵌，随仓库一起版本化管理，不依赖外部图片。

---

## 1. 背景与范围

### 1.1 产品目标

「校园搭子」面向在校大学生，解决“想做的事找不到人一起”的问题：用户发布一条搭子邀约（学习、运动、约饭、出行、其他），其他同学在广场浏览、筛选、查看详情并报名，人数达到上限后邀约自动变为「已满」。

### 1.2 本期（Alpha）范围

| 优先级 | 功能 | 对应 Issue | 负责人 |
| --- | --- | --- | --- |
| P0 | 登录注册、个人主页 | #2 / #3 | A |
| P0 | 发布搭子邀约（含表单校验） | #5 / #7 | B |
| P0 | 草稿暂存 | #6 | B |
| P0 | 邀约广场（分页、类型筛选） | #16 / #19 | C |
| P0 | 邀约详情 | #18 / #19 | C |
| P0 | 邀约状态（招募中 / 已满）、人数上限 | #11 / #13 | D |
| P0 | 全局异常与统一错误码（已落地，#54） | #12 / #13 | D |
| P1 | 架构文档、会议记录、Release | #8 / #14 | B / D |

**本期不做（延后到 v1.0）**：私聊、点赞收藏、智能匹配、消息推送、支付。

### 1.3 架构约束

1. **时间**：4 人 × 约 2 天完成可演示版本，架构必须“能被 4 个人同时改动而不互相阻塞”。
2. **人力**：无专职运维，不引入需要长期维护的中间件（Redis、消息队列、K8s）。
3. **端**：微信小程序原生运行时，不能依赖浏览器 DOM。
4. **验收**：中期检查要求可运行、可测试、有 CI、有文档，代码量不是首要目标。

---

## 2. 架构原则

| 原则 | 落地方式 |
| --- | --- |
| 分层解耦 | 路由（协议）→ 服务（业务）→ 仓储（存储），每层只依赖下一层的接口 |
| 契约先行 | 请求/响应结构统一由 Pydantic 模型定义，前后端按同一份字段名联调 |
| 服务端可信 | 状态、人数、发布者等字段由服务端赋值，客户端传入一律忽略 |
| 可测试 | 业务逻辑不依赖数据库连接，仓储可替换为内存实现，接口用 `TestClient` 直测 |
| 渐进演进 | Alpha 用内存仓储跑通链路，v1.0 替换为 MySQL 时保持仓储函数签名不变 |
| 小步提交 | 一 Issue 一分支一 PR，CI 全绿才允许合并 |

---

## 3. 总体架构

### 3.1 分层架构图

```mermaid
flowchart TB
    subgraph Client["客户端 · 微信小程序（frontend/）"]
        P1["广场页<br/>pages/square"]
        P2["发布页<br/>pages/publish"]
        P3["详情页<br/>pages/invitation"]
        API["请求封装<br/>utils/api.js"]
        LS[("本地缓存<br/>wx.storage")]
        P1 --> API
        P2 --> API
        P3 --> API
        P2 <--> LS
    end

    subgraph Access["接入层 · FastAPI Routers（backend/app/routers）"]
        R1["square.py<br/>GET /api/invitations"]
        R2["publish.py<br/>POST /api/invitations"]
        R3["draft.py<br/>/api/invitations/draft"]
        AUTH["core/auth.py<br/>登录态依赖"]
    end

    subgraph Domain["业务层 · Services（backend/app/services）"]
        S1["square_service"]
        S2["publish_service"]
        S3["draft_service"]
    end

    subgraph Data["数据访问层 · Repositories（backend/app/repositories）"]
        REPO["invitation_repo.py<br/>当前：进程内存储"]
        DB[("MySQL 8<br/>v1.0 规划")]
        REPO -. "替换实现，接口不变" .-> DB
    end

    subgraph Cross["横切能力"]
        ERR["全局异常 / 统一错误码<br/>D · #12（已落地 #54）"]
        LOG["请求日志与 traceId<br/>v1.0"]
        CI["CI 门禁 · GitHub Actions<br/>C · #20"]
    end

    API -->|"HTTP + JSON"| R1
    API -->|"HTTP + JSON"| R2
    API -->|"HTTP + JSON"| R3
    R1 --> S1
    R2 --> S2
    R3 --> S3
    R1 --> AUTH
    R2 --> AUTH
    R3 --> AUTH
    S1 --> REPO
    S2 --> REPO
    S3 --> REPO
    Access -.-> ERR
    Domain -.-> LOG
    CI -.-> Access
```

**读图说明**

- 小程序端不直接拼 SQL、不信任本地状态：所有写操作都经 `utils/api.js` 统一加身份头、统一处理非 2xx。
- 路由层只做“HTTP 语义 ↔ 领域对象”的转换：解析路径/请求头、调用服务、返回模型。
- 服务层承载业务规则（发布后清草稿（#6）、草稿合并、状态流转）。
- 仓储层是唯一知道数据存在哪里的地方；Alpha 用列表/字典，v1.0 换 MySQL 时上层零改动。

### 3.2 目录与职责映射

```text
Campus-mate/
├── backend/
│   ├── app/
│   │   ├── main.py                 # 应用装配：注册路由、健康检查
│   │   ├── core/auth.py            # 登录态依赖（Alpha 用 X-User-Id 过渡）
│   │   ├── routers/                # 接入层
│   │   │   ├── square.py           # 广场列表 / 详情（C）
│   │   │   ├── publish.py          # 发布邀约（B · #5）
│   │   │   └── draft.py            # 草稿箱（B · #6）
│   │   ├── services/               # 业务层
│   │   │   ├── square_service.py
│   │   │   ├── publish_service.py  # 发布后清理草稿（#6，B）
│   │   │   └── draft_service.py    # 草稿保存/读取/丢弃（B）
│   │   ├── repositories/
│   │   │   └── invitation_repo.py  # 邀约与草稿存储（C 建，B 扩展写接口）
│   │   └── schemas/
│   │       └── invitation.py       # 邀约 + 发布 + 草稿模型（B）
│   ├── tests/                      # pytest + TestClient
│   └── requirements.txt
├── frontend/                       # 微信小程序原生
│   ├── pages/{square,publish,invitation}/
│   └── utils/api.js                # request / requestAsUser
├── docs/
│   ├── architecture.md             # 本文档
│   ├── SRS.md                      # 需求规格说明书
│   └── meetings/meeting-01.md      # 第一次会议记录
└── .github/workflows/ci.yml        # lint + test + build 门禁
```

---

## 4. 技术选型与 ADR

### 4.1 决策总览

| 编号 | 决策点 | 结论 | 主要理由 | 复审时机 |
| --- | --- | --- | --- | --- |
| ADR-001 | 后端框架 | FastAPI | 自带 OpenAPI、类型友好、起步成本低 | v1.0 若需复杂权限体系再评估 |
| ADR-002 | 入参校验 | Pydantic v2 | 与 FastAPI 同源，模型即文档 | — |
| ADR-003 | 数据存储 | MySQL 8 + SQLAlchemy（v0.2 已落地，SQLite 兼容） | 接口隔离保证可替换；重启不丢数据 | 数据量增长时再评估分库/缓存 |
| ADR-004 | 前端形态 | 微信小程序原生 | 无构建链、评审可直接读代码 | 需要多端复用时考虑 uni-app |
| ADR-005 | 身份传递 | `X-User-Id` 过渡 → Bearer Token | 登录模块（#2）未合入，先解耦联调 | #2 合入时立即替换 |
| ADR-006 | 错误响应 | 统一 `{code, msg, data}` 包装 + 集中错误码 | 业务/校验/HTTP/兜底四类处理器集中在 `app/core` | 细分业务错误码随业务补齐 |
| ADR-007 | 分支与发布 | trunk + feature 分支 + PR + CI | 4 人并行且可追溯，满足考核 A4/A5/A6 | 团队规模变化时 |

### 4.2 ADR-001：后端选择 FastAPI

- **背景**：4 人只有 2 天，需要同时满足“接口可联调、可自动测试、可生成接口文档”。
- **备选**：Flask（生态大但需自己搭校验/文档）、Django（全家桶过重）、Node/Express（组内 Python 更熟）。
- **决策**：FastAPI + Uvicorn。
- **理由**：Pydantic 模型同时承担校验、序列化和文档；`TestClient` 让接口测试无需起服务；自动生成 `/docs` 便于答辩演示。
- **代价**：异步生态与传统 Django 不同，组员需要熟悉依赖注入写法；已通过统一目录模板降低学习成本。
- **复审**：当出现长事务、复杂权限或需要服务拆分时重新评估。

### 4.3 ADR-002：Pydantic v2 作为唯一校验入口

- **决策**：所有外部输入（body、query、header）必须经过 Pydantic 模型；业务层不再做类型判断。
- **理由**：避免“前端校验通过、后端仍写入脏数据”；错误定位到字段（`loc`），前端可直接标红。
- **实现要点**：
  - `StringConstraints(strip_whitespace=True, min_length=..., max_length=...)` 保证“先 trim 再判长度”；
  - `field_validator` 处理跨字段/时间窗口规则（如开始时间必须在未来 30 天内）；
  - 请求模型只暴露用户可填字段，`status`、`current_count`、`publisher_id` 不接受客户端输入。

### 4.4 ADR-003：内存仓储先行，MySQL 后置

- **背景**：中期检查前没有服务器和数据库运维预算，但接口契约必须稳定。
- **决策**：`repositories/invitation_repo.py` 以模块级列表/字典实现；对上层只暴露函数，不暴露数据结构。
- **迁移路径**：v1.0 新增 `invitation_repo_sql.py`，用 SQLAlchemy 实现同一组函数，`services` 只改 import。
- **代价**：服务重启数据丢失；已在 README/答辩脚本中标注“演示数据每次重置”。
- **风险控制**：写接口集中在此文件，替换时影响面可控（当前仅 `publish_service` / `draft_service` / `square_service`）。

### 4.5 ADR-004：微信小程序原生开发

- **备选**：uni-app（Vue 语法、可多端）、Taro（React）。
- **决策**：原生 WXML/WXSS/JS。
- **理由**：无需 Node 构建链，CI 只需 `node --check`；4 人可直接在微信开发者工具中预览；减少“构建失败”这一中期风险。
- **代价**：无法复用到 H5；组件生态弱。v1.0 若要做 Web 端再评估 uni-app。

### 4.6 ADR-005：登录态过渡方案

- **现状**：登录接口（#2）尚未合入，但发布/草稿接口需要“当前用户”。
- **决策**：新增 `core/auth.py` 的 `get_current_user_id()` 依赖，Alpha 从 `X-User-Id` 请求头读取；前端 `utils/api.js` 统一附带。
- **替换方式**：#2 合入后，将该函数改为解析 `Authorization: Bearer <token>` 并返回 user_id；路由与服务层签名不变。
- **安全说明**：该方案仅用于本地/演示环境，**不得在生产环境启用**；中期答辩时明确说明这是过渡实现。

### 4.7 ADR-006：错误响应演进

- **现状（Alpha 已落地，#54）**：`app/core/exception_handler.py` 注册四类处理器，错误体统一为 `{code, msg, data}`；业务异常、参数校验（422，`data` 为字段错误数组）、HTTP 异常、未捕获兜底（500，记日志且不回显堆栈）统一包装。
- **错误码**：`app/core/exceptions.py` 集中定义 `ErrorCode`，当前已用 `0 / 400 / 401 / 404 / 40001 / 50001`；40101 / 40301 / 40401 / 40901 等细分业务码按第 8 节规划随业务补齐。
- **兼容策略**：保留 4xx/5xx HTTP 语义；校验错误的字段数组仍放在 `data`，前端按 `loc` 定位字段标红。

### 4.8 ADR-007：分支、评审与发布

- `main` 开启保护：禁止直推、至少 1 个 Approve、CI 必须通过。
- 一人一分支：`feature/<成员>-<模块>`；一个 Issue 至少一个 commit，commit message 使用 `feat/fix/docs/chore/test` 前缀。
- 固定评审环：A 评 D、D 评 C、C 评 B、B 评 A；禁止自评自合。
- 合并后由 D 打 `v0.1.0-alpha` Tag 并发布 Release。

---

## 5. 数据模型

### 5.1 ER 图

```mermaid
erDiagram
    USER ||--o{ INVITATION : "发布"
    USER ||--o| DRAFT : "持有"

    USER {
        int id PK "用户ID"
        string username UK "用户名"
        string password_hash "密码哈希"
        string nickname "昵称"
        string phone "手机号"
        string avatar "头像URL"
        boolean is_active "是否可用"
        datetime created_at "创建时间"
    }

    INVITATION {
        int id PK "邀约ID"
        int publisher_id FK "发布者"
        string title "标题"
        string type "类型枚举"
        string location "集合地点"
        datetime start_time "开始时间"
        int current_count "当前人数"
        int max_count "人数上限"
        string status "招募中/已满"
        string description "补充说明"
        string client_request_id UK "客户端幂等键"
        datetime created_at "创建时间"
        datetime updated_at "更新时间"
    }

    DRAFT {
        int id PK "草稿ID"
        int publisher_id FK "草稿归属人"
        string title "标题"
        string type "类型"
        string location "地点"
        datetime start_time "时间"
        int max_count "人数上限"
        string description "备注"
        datetime created_at "创建时间"
        datetime updated_at "最近保存时间"
    }
```

> Alpha 阶段 `DRAFT` 存在进程内字典中（`_DRAFTS`），`INVITATION` 存在列表中；字段与上表一致，迁移 MySQL 时按此建表。

### 5.2 邀约字段与约束

| 字段 | 类型 | 约束 | 由谁赋值 |
| --- | --- | --- | --- |
| `id` | int | 自增，唯一 | 服务端 |
| `publisher_id` | int | 必须为当前登录用户 | 服务端（来自登录态） |
| `title` | string | trim 后 4–30 字 | 用户 |
| `type` | enum | `study/sport/food/travel/other` | 用户 |
| `location` | string | trim 后 2–50 字 | 用户 |
| `start_time` | datetime | 晚于当前时间，最多提前 30 天 | 用户 |
| `current_count` | int | ≥1，发布时固定为 1 | 服务端 |
| `max_count` | int | 2–20 | 用户 |
| `status` | enum | `recruiting/full`，发布时为 `recruiting` | 服务端 |
| `description` | string? | ≤500 字 | 用户 |
| `created_at` | datetime | 服务端时间（UTC） | 服务端 |

### 5.3 状态机

```mermaid
stateDiagram-v2
    [*] --> recruiting : 发布成功（current_count=1）
    recruiting --> full : 报名后 current_count = max_count
    full --> recruiting : 有人退出
    recruiting --> cancelled : 发布者取消（v1.0）
    recruiting --> expired : 超过开始时间（v1.0）
    cancelled --> [*]
    expired --> [*]
```

> Alpha 只实现 `recruiting ↔ full`（#11）；`cancelled/expired` 在 v1.0 补充，避免中期范围膨胀。

### 5.4 草稿规则

1. 用户可以有多份草稿（v0.2 起）；「当前草稿」为最近更新的一份，兼容 Alpha 的单草稿接口。
2. 保存采用**增量合并**：本次未提交的字段保留上次值，显式传空字符串可清空。
3. 草稿不进入广场、不可被其他用户读取；删除草稿校验归属。
4. 发布成功后只删除本次使用的草稿（`draft_id`），避免误删其他草稿；超过 14 天未更新的草稿自动清理（#23）。

---

## 6. 关键流程

### 6.1 发布邀约

```mermaid
sequenceDiagram
    autonumber
    participant MP as 小程序发布页
    participant API as POST /api/invitations
    participant SVC as publish_service
    participant REPO as invitation_repo

    MP->>API: 表单 JSON + X-User-Id
    API->>API: Pydantic 校验 InvitationCreate
    alt 参数非法
        API-->>MP: 422 + {code, msg, data:[{loc,msg}]}
        MP->>MP: 按 loc 标红字段并 toast
    else 参数合法
        API->>SVC: publish(payload, user_id)
        SVC->>REPO: create_invitation()
        REPO-->>SVC: InvitationOut
        SVC->>REPO: clear_draft(user_id)
        SVC-->>API: InvitationOut
        API-->>MP: 201 + 邀约详情
        MP->>MP: 清除本地草稿并返回广场
    end
```

### 6.2 草稿保存与恢复

```mermaid
sequenceDiagram
    autonumber
    participant MP as 发布页
    participant LS as wx.storage
    participant API as /api/invitations/draft
    participant SVC as draft_service
    participant REPO as invitation_repo

    Note over MP: 用户输入（600ms 防抖）
    MP->>LS: 写入本地草稿
    Note over MP: 点击「存草稿」
    MP->>API: PUT 草稿（部分字段）
    API->>SVC: save_draft(user_id, payload)
    SVC->>REPO: 与旧草稿合并后写入
    API-->>MP: 200 + updated_at

    Note over MP: 下次进入页面
    MP->>LS: 读取本地草稿
    alt 本地有草稿
        LS-->>MP: 直接回填
    else 本地无草稿
        MP->>API: GET /api/invitations/draft
        API-->>MP: 草稿或 null
    end
```

**为什么本地优先**：弱网/后端未启动时仍能保住用户输入；服务端草稿用于换设备/清缓存后的恢复。

### 6.3 登录态（目标态）

```mermaid
sequenceDiagram
    autonumber
    participant MP as 小程序
    participant API as /api/auth/login
    participant AUTH as core/auth.py

    MP->>API: code / username + password
    API-->>MP: access_token（Bearer）
    MP->>AUTH: 后续请求 Authorization: Bearer <token>
    AUTH->>AUTH: 校验签名与过期时间，解析 user_id
    AUTH-->>MP: 401 / 200
```

> 当前为过渡态：`X-User-Id` 直接传用户 id，仅本地演示使用（见 ADR-005）。

---

## 7. API 设计

### 7.1 通用约定

| 项 | 约定 |
| --- | --- |
| 前缀 | `/api`；健康检查 `/health` |
| 编码 | `application/json; charset=utf-8` |
| 命名 | 字段 `snake_case`，与 Pydantic 模型一致 |
| 时间 | ISO-8601 **必须带时区**（`Z` 或 `+08:00`）；服务端校验后统一转 UTC 存储，客户端负责本地化展示 |
| 鉴权 | 目标：`Authorization: Bearer <token>`；Alpha 过渡：`X-User-Id` |
| 分页 | `page` 从 1 开始，`page_size` 1–50，响应含 `total/page/page_size/list` |
| 错误 | 4xx/5xx + 结构化错误体；参数错误定位到字段 |

参数错误示例（统一错误体，422）：

```json
{
  "code": 40001,
  "msg": "参数校验失败",
  "data": [
    {
      "type": "string_too_short",
      "loc": ["body", "title"],
      "msg": "String should have at least 4 characters",
      "input": "abc"
    }
  ]
}
```

### 7.2 接口清单

| 方法 | 路径 | 说明 | 负责人 | Issue | 状态 |
| --- | --- | --- | --- | --- | --- |
| POST | `/api/auth/register` | 注册 | A | #2 | 规划中 |
| POST | `/api/auth/login` | 登录，返回令牌 | A | #2 | 规划中 |
| GET | `/api/users/me` | 当前用户资料 | A | #2 | 规划中 |
| PUT | `/api/users/me` | 修改昵称/头像 | A | #2 | 规划中 |
| GET | `/api/invitations` | 广场分页 + 类型筛选 | C | #16 | ✅ 已实现 |
| GET | `/api/invitations/{id}` | 邀约详情 | C | #18 | ✅ 已实现 |
| POST | `/api/invitations` | 发布邀约 | B | #5 | ✅ 已实现 |
| GET | `/api/invitations/draft` | 读取当前草稿 | B | #6 | ✅ 已实现 |
| PUT | `/api/invitations/draft` | 保存当前草稿（增量） | B | #6 | ✅ 已实现 |
| DELETE | `/api/invitations/draft` | 丢弃当前草稿 | B | #6 | ✅ 已实现 |
| GET | `/api/invitations/drafts` | 我的草稿列表 | B | #23 | ✅ 已实现 |
| POST | `/api/invitations/drafts` | 新建草稿 | B | #23 | ✅ 已实现 |
| GET | `/api/invitations/drafts/{id}` | 草稿详情 | B | #23 | ✅ 已实现 |
| PUT | `/api/invitations/drafts/{id}` | 更新指定草稿 | B | #23 | ✅ 已实现 |
| DELETE | `/api/invitations/drafts/{id}` | 删除指定草稿 | B | #23 | ✅ 已实现 |
| POST | `/api/invitations/{id}/join` | 报名（校验人数上限） | D | #38 | ✅ 已实现 |
| PATCH | `/api/invitations/{id}/status` | 状态流转 | D | #11 | 规划中 |
| GET | `/health` | 健康检查 | C | #20 | ✅ 已实现 |

### 7.3 发布邀约（B · #5）

`POST /api/invitations`，请求头 `X-User-Id: <int>`（过渡）。

请求体：

```json
{
  "title": "周末羽毛球搭子",
  "type": "sport",
  "location": "东区体育馆",
  "start_time": "2026-11-06T11:00:00.000Z",
  "max_count": 4,
  "description": "水平不限，主要想活动一下。"
}
```

成功响应 `201`：

```json
{
  "id": 9,
  "title": "周末羽毛球搭子",
  "type": "sport",
  "location": "东区体育馆",
  "start_time": "2026-11-06T11:00:00Z",
  "current_count": 1,
  "max_count": 4,
  "status": "recruiting",
  "publisher_id": 9001,
  "description": "水平不限，主要想活动一下。",
  "created_at": "2026-11-05T08:00:00Z"
}
```

校验规则（服务端为准）：

| 字段 | 规则 | 失败表现 |
| --- | --- | --- |
| `title` | trim 后 4–30 字 | 422，`loc=["body","title"]` |
| `type` | 5 种枚举之一 | 422 |
| `location` | trim 后 2–50 字 | 422 |
| `start_time` | 晚于当前时间且 ≤30 天 | 422，中文提示 |
| `max_count` | 2–20 整数 | 422 |
| `description` | ≤500 字，可空 | 422 |

### 7.4 草稿箱（B · #6）

| 操作 | 请求 | 成功响应 |
| --- | --- | --- |
| 读取 | `GET /api/invitations/draft` | `200` + 草稿对象，或 `null` |
| 保存 | `PUT /api/invitations/draft` | `200` + 草稿对象（含 `updated_at`） |
| 丢弃 | `DELETE /api/invitations/draft` | `204`，幂等 |

保存请求体（所有字段可选，只提交本次改动即可）：

```json
{ "title": "周五晚上剧本杀", "location": "北门剧本杀店" }
```

---

## 8. 错误码规划（D · #12，#54 已落地统一包装）

统一错误响应包装已在 #54 落地；错误码分 HTTP 语义码与业务细分码，当前已用如下，细分码随业务补齐：

| code | HTTP | 含义 | 前端处理 |
| --- | --- | --- | --- |
| 0 | 200 | 成功 | 正常渲染 |
| 40001 | 400/422 | 参数校验失败 | 按 `data[].loc` 标红 |
| 401 | 401 | 未登录 / 令牌失效 | 跳转登录页 |
| 404 | 404 | 资源不存在 | 空状态页 |
| 400 | 400 | 请求参数 / 状态冲突（如重复报名、已满） | toast 并刷新详情 |
| 50001 | 500 | 服务端异常 | 兜底错误页 |

> 规划中的 40101 / 40301 / 40401 / 40901 等细分业务码暂未启用，留待 v1.0 按场景细化。

---

## 9. 非功能性设计

| 维度 | 目标 | 当前实现 | 后续 |
| --- | --- | --- | --- |
| 性能 | 列表接口 P95 < 300ms（≤1k 条数据） | 内存过滤，O(n) | MySQL 索引 `(status, type, start_time)` |
| 安全 | 不信任客户端；无越权读写 | 服务端赋值状态/人数；草稿按用户隔离；Pydantic 白名单 | 密码哈希、令牌签名、越权测试 |
| 可用性 | 弱网可保存草稿 | 本地草稿 + 服务端草稿双写 | 失败重试队列 |
| 可观测 | 能定位一次请求 | 请求日志（v1.0 traceId） | 统一日志格式 |
| 隐私 | 不展示手机号全量 | 详情仅展示昵称/头像 | 手机号脱敏 |
| 合规 | 不采集无关个人信息 | 仅昵称、头像、校园 | 隐私协议（v1.0） |

---

## 10. 测试策略

### 10.1 分层

| 层级 | 工具 | 覆盖内容 | 门禁 |
| --- | --- | --- | --- |
| 单元/接口 | pytest + `TestClient` | 路由、校验、业务规则、仓储读写 | CI 必跑 |
| 覆盖率 | pytest-cov | `backend/app` ≥ 40% | CI `--cov-fail-under=40` |
| 前端语法 | `node --check` | 全部小程序 JS | CI 必跑 |
| 手工联调 | 微信开发者工具 + 本地 API | 表单交互、草稿恢复、空/错状态 | 提交前全组走查 |

### 10.2 B 模块用例（`backend/tests/`）

| 用例 | 断言点 |
| --- | --- |
| 未登录发布 | 401，不落库 |
| 正常发布 | 201，`status=recruiting`，`current_count=1`，广场首位可见 |
| 伪造 `status/current_count` | 被忽略，仍为招募中/1 人 |
| 标题过短 / 过长 / 前后空格 | 422，`loc` 指向 `title` |
| 开始时间过去 / 超过 30 天 | 422，中文提示 |
| 人数上限 1 / 21 | 422 |
| 非法类型 / 超长备注 | 422 |
| 发布后清草稿 | `GET draft` 返回 `null` |
| 草稿部分保存 / 合并 / 清空 | 字段保留或清空符合预期 |
| 草稿用户隔离 | 他人读取为 `null` |
| 草稿不进入广场 | 列表不含草稿标题 |
| 删除草稿幂等 | 两次 DELETE 均 204 |

---

## 11. CI/CD 与协作流程

```mermaid
flowchart LR
    I["Issue #5-#8"] --> B["feature 分支"]
    B --> C1["commit（feat/test/docs）"]
    C1 --> PR["Pull Request"]
    PR --> CI["GitHub Actions<br/>ruff · pytest · build"]
    CI -->|"失败"| B
    CI -->|"通过"| RV["交叉评审<br/>B ↔ A"]
    RV -->|"Request changes"| B
    RV -->|"Approve"| M["合并 main"]
    M --> TAG["Tag v0.1.0-alpha"]
    TAG --> REL["GitHub Release"]
```

- `ci.yml`：安装依赖 → `ruff check app tests` → `pytest --cov --cov-fail-under=40` → `compileall`；前端 `node --check`。
- 合并门禁：CI 通过 + 至少 1 个非作者 Approve。
- 发布：D 在所有 PR 合并后打 Tag，Release Notes 含 Features / Fixes / Known Limitations / Contributors。

---

## 12. 风险与演进

| 风险 | 影响 | 应对 |
| --- | --- | --- |
| 内存存储重启丢数据 | 演示数据重置 | v0.2 已切 MySQL（SQLite 兼容），见第 13 节 |
| 登录（#2）延期 | 发布接口无真实身份 | `X-User-Id` 过渡；接口签名不变，替换实现即可 |
| 4 人并行改同一文件 | 合并冲突 | 按层拆文件；B 的发布/草稿独立 router/service |
| 前端自动化测试仍不完整 | 真机验收与 CI 接入待补 | 已有 2 条 Node 页面逻辑测试（连续保存 / 发布后定时回写）；关键路径手工清单 + 后端契约测试兜底 |
| 时间紧导致文档滞后 | 考核 A2 失分 | 文档与代码同 PR 提交，评审时同步校对 |

**v1.0 演进**：MySQL + SQLAlchemy、JWT 登录、报名/退出与状态机、私聊、智能匹配、Web 端（uni-app 评估）。

## 13. v0.2 持久化与发布模块加固（增量）

> 本节记录 v0.2.0-beta / v1.0.0 的增量设计，Issue #21–#24、#36–#40。

### 13.1 数据访问层

```text
backend/
├── app/db/
│   ├── base.py        # declarative Base
│   ├── session.py     # DATABASE_URL -> Engine / SessionLocal / init_db
│   └── seed.py        # 8 条演示邀约（空库时写入）
├── app/models/
│   └── invitation.py  # Invitation / Draft ORM
├── app/repositories/
│   └── invitation_repo.py  # 邀约、草稿全部 SQL 操作
└── sql/schema.sql     # MySQL 8 建库建表脚本
```

| 配置 | 说明 |
| --- | --- |
| `DATABASE_URL=mysql+pymysql://...` | 生产 / 答辩环境，MySQL 8 + utf8mb4 |
| `DATABASE_URL=sqlite:///./campus_mate.db` | 本地默认，零配置 |
| `DATABASE_URL=sqlite://` | 单元测试内存库（`tests/conftest.py`） |

### 13.2 关键改造

| Issue | 改造点 |
| --- | --- |
| #21 | 邀约、草稿落库；服务重启不丢数据；删除进程内 `_INVITATIONS` / `_DRAFTS` |
| #22 | `client_request_id` 唯一约束 + 前端提交防抖；非法时间、人数前后端双重拦截 |
| #23 | 草稿列表 / 新建 / 指定更新 / 删除；14 天过期清理；前端「草稿箱」页 |
| #24 | 标题、地点、描述长度与控制字符校验；统一 40001 业务错误码 |
| #38 | 文本入库前 HTML 转义，脚本类输入不执行 |
| #39 | 校验失败自动滚动 + 高亮；快捷时间选择 |
| #37 / #40 | 发布后不再回写本地草稿；发布/草稿 CRUD、幂等、XSS、过期清理回归 |

### 13.3 一致性与安全

- **幂等**：`(publisher_id, client_request_id)` 唯一索引，重复提交返回已存在邀约，不产生第二条记录。
- **并发报名**：MySQL 下 `SELECT ... FOR UPDATE` 锁行，避免并发超员；SQLite 忽略行锁，以逻辑校验兜底。
- **越权**：草稿查询/更新/删除均带 `publisher_id` 条件，非本人统一 404，不泄露草稿是否存在。
- **XSS**：`app/services/sanitize.py` 去控制字符 + `html.escape`，入库内容不包含可执行标签。
- **错误码**：Pydantic 校验 → 40001；业务异常 → `BusinessException` 统一 `{code,msg,data}`。

### 13.4 测试

- 内存 SQLite + 每用例 `reset_store()`，CI 不依赖 MySQL。
- 新增用例覆盖：重启后数据可查、幂等键、XSS 转义、控制字符、人数严格类型、草稿列表/删除/越权/过期清理、从草稿发布、用户模块 token 与资料编辑回归。
- 草稿详情与更新接口同样触发过期清理，无法绕过列表接口“复活”过期草稿。
- 幂等重放（同一 `client_request_id`）不再清理首次发布后新建的草稿；只有首次创建才清理与本次发布关联的草稿。
- 测试环境强制覆盖为内存 SQLite，`reset_store()` 对非内存库直接拒绝；已用外部 SQLite 文件库验证 pytest 运行后数据保持不变。
- 前端交互：`frontend/tests/publish-draft.test.cjs` 用 Node 模拟延迟响应与定时器，覆盖“连续保存只发一次 POST”和“发布后定时器不再写回本地草稿”两个回归场景。
- 当前测试规模：`backend/tests` 97 条 + 前端交互 2 条，`ruff` 全过，CI 两个 job 全绿。

---

## 附录 A：术语

| 术语 | 含义 |
| --- | --- |
| 邀约 / 搭子 | 一条“找人一起做某事”的帖子 |
| 广场 | 所有招募中/已满邀约的列表页 |
| 草稿 | 用户未发布、仅自己可见的表单快照 |
| 仓储（Repository） | 封装数据存取细节的模块，使业务层不依赖具体数据库 |
| ADR | Architecture Decision Record，架构决策记录 |

## 附录 B：参考

- 需求规格说明书：`docs/SRS.md`
- 会议记录：`docs/meetings/meeting-01.md`
- CI 配置：`.github/workflows/ci.yml`
- FastAPI：https://fastapi.tiangolo.com/
- Pydantic v2：https://docs.pydantic.dev/latest/
- Mermaid：https://mermaid.js.org/
