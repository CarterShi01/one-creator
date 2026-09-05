# 连接页三级导航恢复与双机联调

日期：2026-09-05。代码分支：`codex/cockpit-two-workflow-integration`。

## 用户约定与范围

- 每步先说明方案和目录影响，用户同意后实施，测试并部署，提供用户体验路径；review 通过后才推送远端 master。
- 恢复旧连接列表为默认视角；新“开发机接入”是三级子 tab，不替换旧入口。
- 用户先要求新加坡测试，随后明确追加北京：最终双机范围为 `beijing-idea-factory`（deploy）和新加坡二号机 `l3-host`（ubuntu）。核心通过现有 SSH 中转直接操作两台，减少用户搬命令。
- 使用 `algorithm_practice` 做测试项目。不因有项目就强制创建 Task；先验收手动 Pi 对话。
- 用户报告安装/连接步骤 1、2 顺利，保留为用户反馈；不能据此跳过 Host 身份、续期和 Pi 可用性核验。

## 导航交付

```text
系统
└─ 连接
   ├─ 已连接（默认）
   └─ 开发机接入
```

- 默认 `/?v=onboarding` 恢复旧 Hand 历史列表、签发、最后活跃、撤销；数据源及数据库不变。
- 开发机入口 `/?v=onboarding&connection_view=machines`。
- 子页使用现有 PageTabs；F10 开放现有 tertiaryNavigation 插槽，不另建布局系统。frontend-design 技能用于保持视觉与导航层级一致。
- 页签切换进入浏览器 history；刷新、前后退及执行台返回保留子页。
- 历史列表失败时仍有页签，可以进入开发机接入，不用等待列表恢复。
- 历史台账不代表当前机器在线；后台诊断仍不是当前浏览器的个人机器列表。

改动目录：`cockpit/frontend-core/` 路由与 surface contract；`cockpit/web-next/src/floorplans/`、`src/surfaces/system/`、`src/surfaces/workbench/`；`cockpit/web-next/e2e/`、`surfaces.yaml`；`docs/`。没有修改 Panel、OC App、Distribution、Prefect、Task、Team 或数据库。

验证：Next build/lint/架构/CSS tokens 通过；10 项浏览器回归通过（桌面/390px 两子页 axe、frozen routes、manifest、history、旧签发流程、执行台返回、手机 More）。扩展后的跨页面 M6 测试上限 60 秒，实际 36.6 秒。Playwright CLI 另验证前后退、历史列表 503 不阻塞开发机入口、手机无横向溢出；截图 `output/playwright/connection-tabs/` 为明确 mock，不是两台真实 Pi 运行证据。

## 发布

- 发布源码：`50138585`，包括 `d078ce5b` 的导航恢复。
- 活跃版本：`releases/connection-tabs-50138585`。
- 前版保留：`releases/workflow-review-960998b9`。
- 北京独立构建目录：`/home/deploy/oc-connection-tabs.ssLwLX/cockpit`，由提交 archive 构建，不覆盖线上源目录的其他工作。
- 公网与发布 index SHA256 相同：`0a463dbc9967c1317f84eb67b7d904d84479a1577c69f2aac26e6d87faec2bb4`。
- `/api/health` 正常；新浏览器访问真实子页仍先显示 OC 登录，没有绕过认证。
- 仅原子切换 Next current；没有重启 Panel、OC App 或任何 Host。首轮 SSH 构建中断后重新构建最终源码，未激活中断候选。
- 尚未推送远端 master。若回退，先确认 current 仍为本步，再原子指回前版；不能覆盖后续他人发布。

## 双机只读检查（不能当作接通验收）

| 检查 | 新加坡 l3-host | 北京 |
| --- | --- | --- |
| SSH | 正常，ubuntu | 正常，deploy |
| Pi CLI | 0.84.2，可执行 | 0.84.2，可执行 |
| Host 服务 | active，进程 online | active，进程 online |
| Host ID | f2e6ec70ad1346b4a4be4a2a12d1a56f | b31a12591caa4cb9950d7712935f20ac |
| Host 连接地址 | http://127.0.0.1:16767 | http://127.0.0.1:16767 |
| 管理查询 | HTTP 401 | HTTP 401 |
| algorithm_practice | /home/ubuntu/algorithm_practice | 在已查 /home/deploy、/srv、/opt 的有限深度内未发现 |

同名 loopback 地址是各机器原有隧道入口，不能仅凭字符串断言两个服务不同或完全一致。

新加坡补充：Host 的 PATH 包含 `/home/ubuntu/.local/bin`，Pi 文件及目标存在。Node v20.20.2，虽然 `pi --version` 成功，但不满足当前 OC connect 声明的 Node 22+ 前提；不要把 Pi 本体可执行等同于重新安装整条路径已验收。

新加坡 auth store 的该 loopback 项有 access/refresh material，但 expires_at 已过期；public origin 项不存在。只输出存在性/到期元数据，没有打印、复制 token。近期日志历史窗口曾有 403，但最近 10 分钟无新增相应记录，不能据此断言当前隧道死活。401 管理查询本身也不能证明活动 Session 为零，输出的空 sessions 可能只是未能读取。

上游源码 `omnigent/chat.py::_remote_headers` 的此管理调用读取 `load_token`，没有调用 `refresh_stored_token`；后者已有受锁保护的 `/oauth/token` 续期与落盘能力。这解释了“存有 refresh material，但管理查询仍 401”的一种具体路径，尚需受控续期实测，不等于已确认浏览器/Host 账号归属一致。

## Git 检查与测试边界

新加坡：Git 2.43.0；仓库 master，HEAD `c301ba4`；有效 user.name/email 已配置；origin 是该项目的 GitHub SSH 仓库，`ls-remote origin HEAD` 成功；工作目录和 .git 可写。`README.md` 有已有未暂存修改，index 干净，未改动它。无需为了首条只读 Pi 对话重新配置 Git。远端读取成功不证明有推送权限，未尝试推送。

北京：Git 2.43.0；全局提交身份不完整；对项目 SSH origin 的读取失败或超时。尚未创建测试目录、修改身份、安装密钥。应区分 Git 网络/授权、项目副本、提交身份和 Host 认证，不用复制新加坡私钥来绕过。

后续测试应在项目的独立测试分支/worktree 中进行，保留新加坡 README 改动，不直接在 master 写测试文件。第一条只读指令可使用现有目录；后续文件写入、commit、push 分层验收，push 仍须遵循用户 review 门禁。

## 用户体验路径

1. 打开 <https://oc-next.enjoyapier.cloud/?v=onboarding>，确认默认旧列表恢复，记录/最后活跃/原操作仍在。
2. 切“开发机接入”，刷新，再用浏览器前后退，确认子页正确。
3. 进入执行台再“返回开发机接入”，应回到该子页，不落到历史列表。
4. 两台恢复认证并完成账号归属核验后，再到 New Chat 分别选北京和新加坡、Pi、各自 algorithm_practice 目录。当前不能预告两台已可选。
5. 每台先问“只报告当前机器名、工作目录和项目概况，不修改文件”；核对不同机器与对应目录。再验证来回切换会话没有串机或静默回退。

下一动作已向用户请求确认：使用两台各自现有登录做一次受控续期，不换账号、不重启 Host；失败或需要浏览器授权时停止说明。未经确认未执行续期。需要重连时必须先确认真实活动 Session，不能依据未认证查询的空列表直接重启。
