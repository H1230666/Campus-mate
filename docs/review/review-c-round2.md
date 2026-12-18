# 第二轮评审记录 · 何佳宇（Gyuuu333）

2026-12-17 · 邀约广场与 CI

## 对发布与草稿模块的评审

本轮在 kindly-cs 的 4 个 PR 上提交 8 条行内意见。下表按 GitHub 行内评论计数，复审、总评和本人 PR 下的回复单独记录。相关修复由原作者提交。

| PR | 问题与行内意见 | 核对结果 |
| --- | --- | --- |
| [#95 数据库](https://github.com/H1230666/Campus-mate/pull/95) | [按启动文档放置 .env 却未加载](https://github.com/H1230666/Campus-mate/pull/95#discussion_r4957649189) · [演示邀约时间已过](https://github.com/H1230666/Campus-mate/pull/95#discussion_r4957653726) | 后续 [#113 复审](https://github.com/H1230666/Campus-mate/pull/113#pullrequestreview-6386736282)确认进程环境变量优先，演示数据同时包含未来与过期邀约。 |
| [#96 发布接口](https://github.com/H1230666/Campus-mate/pull/96) | [幂等重试误删新草稿](https://github.com/H1230666/Campus-mate/pull/96#discussion_r4957660737) · [过期草稿仍可读写](https://github.com/H1230666/Campus-mate/pull/96#discussion_r4957666101) | [复审](https://github.com/H1230666/Campus-mate/pull/96#pullrequestreview-6386729565)确认重试保留新草稿，过期草稿直接 GET、PUT 均返回 404。 |
| [#97 草稿页面](https://github.com/H1230666/Campus-mate/pull/97) | [连续保存可能重复创建](https://github.com/H1230666/Campus-mate/pull/97#discussion_r4957950459) · [定时器回写已发布草稿](https://github.com/H1230666/Campus-mate/pull/97#discussion_r4957958137) | [复审](https://github.com/H1230666/Campus-mate/pull/97#pullrequestreview-6387090600)确认首次保存互斥，发布成功后取消待执行的本地保存。 |
| [#98 测试文档](https://github.com/H1230666/Campus-mate/pull/98) | [测试名与实际断言不符](https://github.com/H1230666/Campus-mate/pull/98#discussion_r4958649606) · [前端自动化说明前后矛盾](https://github.com/H1230666/Campus-mate/pull/98#discussion_r4958653939) | 文档及测试名称修订后[再次批准](https://github.com/H1230666/Campus-mate/pull/98#pullrequestreview-6387182360)。 |

另有 [#118 贡献说明评审](https://github.com/H1230666/Campus-mate/pull/118#pullrequestreview-6387463580)一条 Approve，未附行内意见。第一轮 6 条行内意见分布在 [#25 草稿清理](https://github.com/H1230666/Campus-mate/pull/25#discussion_r4538784693)、[时间处理](https://github.com/H1230666/Campus-mate/pull/25#discussion_r4538822633)、[身份来源](https://github.com/H1230666/Campus-mate/pull/25#discussion_r4538849005)、[#27 默认用户](https://github.com/H1230666/Campus-mate/pull/27#discussion_r4538883942)、[时区](https://github.com/H1230666/Campus-mate/pull/27#discussion_r4538893703)和 [#28 架构说明](https://github.com/H1230666/Campus-mate/pull/28#discussion_r4538906038)。两轮合计 14 条，涉及 7 个他人 PR。

## 处理 1anw0n 的评审意见

| 初审记录 | 实际修改 | 验证 |
| --- | --- | --- |
| [#112 测试隔离](https://github.com/H1230666/Campus-mate/pull/112#discussion_r4959166982) | [导入前直接赋值](https://github.com/H1230666/Campus-mate/commit/f91914489f78ac81f753115245c7c9a0602fc419)，避免测试连接终端配置的库。[同步主线](https://github.com/H1230666/Campus-mate/commit/75bedee9122291c7b029fdeaf7d963931a154e74)保留统一错误响应。 | 预置文件型 SQLite 地址后，pytest 仍使用内存库，未创建外部文件。[CI](https://github.com/H1230666/Campus-mate/actions/runs/50013733866) |
| [#114 服务配置](https://github.com/H1230666/Campus-mate/pull/114#pullrequestreview-6387475843) | [请求时获取地址](https://github.com/H1230666/Campus-mate/commit/72e2bb865e21bff5d5484ef394ec646707771d8c)，配置缺失时允许重试。与主线的「邀约不存在」文案一致。 | [9 项详情与请求测试](https://github.com/H1230666/Campus-mate/blob/6cdb5af2c252323a1c5e1fcee299ff6711a54e72/frontend/tests/square-detail.test.cjs)，含配置变化和重试。 |
| [#115 返回列表](https://github.com/H1230666/Campus-mate/pull/115#pullrequestreview-6387475998) | [保留列表、页码和游标](https://github.com/H1230666/Campus-mate/commit/4f3b2cb09d44f8886c16f930fc8201c63a211060)，发布返回及下拉刷新仍从首页读取。 | [16 项列表测试](https://github.com/H1230666/Campus-mate/blob/5b344ea2ba62fbf0f8565931a8d7ca1b02b19c86/frontend/tests/square-list.test.cjs)，含返回后继续翻页。 |
| [#116 工作流](https://github.com/H1230666/Campus-mate/pull/116#discussion_r4959167191) | [删除根目录副本](https://github.com/H1230666/Campus-mate/commit/a283a4adb014eb549961ac65efab906e8ac33991)，说明依赖分支也触发 CI，并[保留主线要求的检查名称](https://github.com/H1230666/Campus-mate/commit/5d1170810004cbccb53c2bd043f169d93f3d9ed2)。 | [普通 CI](https://github.com/H1230666/Campus-mate/actions/runs/50014711005)与 [MySQL 8 验收](https://github.com/H1230666/Campus-mate/actions/runs/50014711166)均通过。 |

以上记录描述修改和验证，复审状态以各 PR 最新记录为准。评审核对、复测和文档整理使用了 AI 辅助。
