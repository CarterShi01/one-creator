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

改动目录：`cockpit/frontend-core/` 路由与 surface contract；`cockpit/web-next/src/floorplans/`、`src/surfaces/system/`、`src/surfaces/workbench/`；`cockpit/web-next/ui-contract/`、`surfaces.yaml`；`docs/`。没有修改 Panel、OC App、Distribution、Prefect、Task、Team 或数据库。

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
| 管理查询 | 受控续期前 401；续期后 online | 受控续期前 401；续期后 online |
| Provider Pi readiness | `pi=true`、`pi-native=true` | `pi=true`、`pi-native=true` |
| algorithm_practice | /home/ubuntu/algorithm_practice | 在已查 /home/deploy、/srv、/opt 的有限深度内未发现 |

同名 loopback 地址是各机器原有隧道入口，不能仅凭字符串断言两个服务不同或完全一致。

新加坡补充：Host 的 PATH 包含 `/home/ubuntu/.local/bin`，Pi 文件及目标存在。Node v20.20.2，虽然 `pi --version` 成功，但不满足当前 OC connect 声明的 Node 22+ 前提；不要把 Pi 本体可执行等同于重新安装整条路径已验收。

两台随后按用户“继续”授权，仅使用各自已有 refresh material 做受控续期：均成功，user_id 均为旧身份 `host-beijing`，没有输出或复制 token、没有切换账号、没有重启 Host。续期后两个 Host 管理查询均为 online。OC 配置的 Provider 凭据也读到两台 online，且两台 `pi` / `pi-native` readiness 均为 literal true；因此第三步不可见不是 Pi 未安装，而是所有权身份不一致。

数据库只读核对显示：浏览器 OIDC 个人身份是 `carter@accounts.one-creator.local`；目标新加坡 Host `f2e6...` 和北京 Host `b31a...` 均属于 `host-beijing`。个人身份下另有历史/测试 Host，不是本次两台。Provider 以 owner 隔离机器，所以个人 Workbench 正确地看不到旧身份的目标 Host。

上游源码 `omnigent/chat.py::_remote_headers` 的此管理调用读取 `load_token`，没有调用 `refresh_stored_token`；后者已有受锁保护的 `/oauth/token` 续期与落盘能力。这解释了之前的 401，且受控续期实测已验证。续期没有改变 owner，因此不等于个人账号接通。

官方 `identity_migration.remap_identities` dry-run：不带 force 会因个人身份已存在而拒绝；`force=True` 仍为 dry-run、未写数据库，报告将合并 1 个 user、23 条 session_permissions、2 个 hosts 并删除旧 user。固定 Provider 查询旧身份共有 23 个 Session 授权，当前 active 列表为空。此迁移是账户到 OIDC 的官方整体验证路径，会连同旧 Session 权限一起归到个人身份，而不是只改两行 Host owner。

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

## 身份迁移与核心 Provider 收尾（已完成）

用户先批准双机身份迁移，随后明确批准极简授权模型：Founder 创建成员、分配权限并发一次性邀请；用户自行设置密码；以后只使用一个 OC 账号登录 Cockpit。机器、MCP 与 Omnigent 凭据应由 OC 自助签发、续期和绑定，普通用户不需要理解内部 token。Founder 不生成或保管成员密码。

迁移前分别备份两台 Host 认证文件，并用 `pg_dump --format=custom --no-owner --no-acl` 备份 Omnigent 数据库。数据库备份位于 `/home/claude-user/.local/share/one-creator/backups/omnigent-identity-migration-20260905T091646Z/omnigent.dump`，SHA256 为 `d8321bdef6ae6cfb9fcc47107fc8bfbf8d8cf0de2195e04f62fccc830dca622c`。两台认证备份分别位于：

- 新加坡：`/home/ubuntu/.omnigent/migration-backups/20260905T091646Z/auth_tokens.json`；
- 北京：`/home/deploy/.omnigent/migration-backups/20260905T091646Z/auth_tokens.json`。

两台分别通过短时 CLI/OIDC ticket 登录，落盘身份均验证为 `carter@accounts.one-creator.local`，refresh grant 存在且 access token 未过期。旧 `host-beijing` 到该 OIDC 身份的官方 migration 在提交前重新 dry-run，影响仍为 2 Host、23 条 Session permission、1 个 user merge 和 1 个旧 user delete；活动 Session 为 0。随后同一官方命令以 `--commit --force` 单事务提交，未直接写 SQL。

数据库提交后验证：旧用户不存在；个人用户保留 admin；个人 Session permission 合并后共 28 条；`singapore-l3` 与 `VM-0-15-ubuntu` 的 owner 均为个人 OIDC 身份。两台 `omnigent-host.service` 依次重启并恢复 online，Host ID 保持不变，均为 0 live runner。个人凭据从任一机器读取时能同时看到目标两台在线。

核心 OC App 的独立 Provider 凭据原来仍属于被删除的旧身份，迁移后会把空列表误认为真实的 0 台。用户另行批准收尾后，先备份 `/home/claude-user/.local/share/one-creator/storage/providers/omnigent/auth/auth_tokens.json` 到 `/home/claude-user/.local/share/one-creator/backups/omnigent-provider-auth-20260905T095549Z/auth_tokens.json`（SHA256 `8e55f4a152619f328bd93b3f04d706f62c492702307e3f3fd2b40fc9f4cf1522`），再由核心本机通过 OIDC ticket 直接登录同一 Founder 身份，没有复制任何远端机器 token。OC App 按请求读取该文件，无需重启。

最终后台 Provider 验收：目标两台均 `online=true`，且 `pi=true`、`pi-native=true`、`native-pi=true`；公网 `/api/health` 正常。核心 Provider 使用 Founder delegated credential 是当前单用户部署的兼容收尾，不是未来多用户产品的最终形态；后续应由 OC 自动签发服务委托或按当前 principal 获取用户级 Provider 视图，不能要求用户进行第三次 Omnigent 授权，也不能保留隐藏的第二账号概念。

本次迁移没有修改产品代码、Git 项目或远端 master；实时变更范围只有 Omnigent 身份数据库、三处认证文件及两台 Host 服务重启。

## 已确认的极简运行模型

运行选择固定为三个稳定维度，Task 是可选输入，Session 是一次真实现场：

| 维度 | 用户问题 | 事实归属 |
| --- | --- | --- |
| Machine | 在哪里运行？ | 机器、在线状态、工作区可达性 |
| Agent | 谁来运行、有什么能力？ | Pi / Codex / Claude 等 harness 与 readiness |
| Project | 在哪个代码和上下文边界工作？ | 仓库、工作目录、Memory 与 Git 多文种上下文 |
| Task（可选） | 这次具体要完成什么？ | Project Task 与自动化策略 |
| Session（结果） | 这次实际发生了什么？ | Omnigent transcript、terminal、files 与 usage |

手动开发直接选择 `Machine + Agent + Project` 建立无 Task Session；自动执行由 Task 策略解析同样三个维度后建立 Session。不能要求用户为了打开已有 Agent 现场先伪造 Task。

前端责任保持清晰：系统/连接只负责安装、授权、机器与 Agent 可用性；工作台/运行中心负责跨机器查看活跃、等待人工、失败、最近现场和自动运行；执行台只负责一个 Session 的聊天、终端、文件和上下文；今日只承接需要用户判断的事项。进入执行台时可以带 Project/Task，也可以是完全未绑定 Task 的原始开发现场。

## 原迁移计划（执行记录）

以下计划已按门禁完成：

1. 分别为两台创建短时 CLI/OIDC 登录票据；用户在已登录 OC 的浏览器中批准，凭据各自落在本机，不互相复制。
2. 验证两台 token 的 user_id 都是 `carter@accounts.one-creator.local`，否则停止。
3. 用 `pg_dump` 备份 Omnigent 数据库；记录校验值和恢复命令。
4. 用官方 identity migration 将 `host-beijing` 合并到个人 OIDC 身份。dry-run 已知影响是 2 Host、23 Session 权限；不改 Git 文件或 OC Task。
5. 已核实无 active Session 后，重启两台用户级 Host 服务，让新身份重新注册；随后验收两台 online、Pi true、个人 Workbench 同时可选。
6. 失败时停止两台 Host、恢复数据库备份和各机 auth store 备份，再启动旧身份服务；不进行半迁移运行。

## HY3 对话故障与双机恢复（已完成）

用户完成双机可见性验收后，北京和新加坡两个 Pi Session 都能接收输入，但只显示通用错误，
没有助手回复。Server 收据确认消息已经到达远端 Runner；两个 Session 的实际模型错误分别为腾讯
TokenHub `401002`，以及凭据被 Router 临时熔断后的 `503 auth_unavailable`。因此故障不在
Cockpit、Omnigent Host、Pi 或跨机器隧道，而在共享推理上游。

Cockpit“助理 / 对话”背后的 Resident Hermes 实际使用 `tc-code`；Pi 使用
`brain-model`。两个内部别名在 Router 中都映射到同一个 Tencent TokenHub `hy3` 和同一份上游
凭据，所以更换模型别名不能修复故障。用当时配置中的凭据绕过 Router 直连 TokenHub 仍返回
`401002`，证明余额、Router 网络和别名转换都不是根因；核心机保存的是失效凭据。

用户把新凭据放入临时 `keytmp` 后，先用它直连 `hy3`，返回 HTTP 200，再实施配置更换。更换前的
三份配置均以 mode 600 备份到
`/home/claude-user/.local/share/one-creator/backups/router-key-rotation-20260905T104251Z/`：

- `live-config.yaml`：普通发布目录的线上配置；
- `source-config.yaml`：本机重建使用的私有配置源；
- `teamops-config.yaml`：当时正在执行发布的 teamops 配置。

排查期间，另一条已开始的核心部署正在执行 `replace-before-build`：旧容器先被移除，镜像逐个构建
完成后才统一拉起。这解释了 `oc-cli-proxy-api` 一度从容器列表消失；它不是被永久清理，也不是新
Key 写入导致退出。该部署实际工作目录是
`/home/claude-user/.local/share/one-creator-deploy-teamops`，其 Router 配置仍是旧凭据。为避免部署完成
时再次覆盖修复，等待既有构建继续运行的同时，仅将该部署尚未挂载的私有配置收敛到新凭据；没有并发
启动第二套 Compose。部署结束后，实际容器挂载源确认是 teamops 配置。

当前三处已知私有配置的凭据指纹一致、权限均为 600：

- `/home/claude-user/.local/share/one-creator-deploy/substrate/inference/router/config.yaml`；
- `/home/claude-user/.local/share/one-creator-deploy-teamops/substrate/inference/router/config.yaml`；
- `/home/claude-user/workspace/one-creator/substrate/inference/router/config.yaml`。

恢复验收结果：

1. 新凭据绕过 Router 直连 Tencent TokenHub `hy3` 返回 HTTP 200；
2. Router `tc-code` 和 `brain-model` 各自返回 HTTP 200，实际返回模型均为 `hy3`；
3. Resident Hermes 创建独立 Cockpit Session
   `oc_cockpit_c9c23958d49d46ffb96c0bdc7baae54b`，Run
   `run_340514f95c87423ab9e7d08fbca38386` 从 running 到 completed，并生成助手文本；
4. 新加坡原失败 Session `4554645674994bb9a4d1375026cd812c` 原地继续，产生完成态 assistant
   回复并命中恢复短语；
5. 北京原失败 Session `509b2c6c0b4944938f32bab4990d447b` 原地继续，产生完成态 assistant
   回复；两台都回到 idle，新增条目没有 401、503、`auth_unavailable` 或通用错误；
6. Omnigent 公网 health、Cockpit 首页和 Cockpit health 均返回 HTTP 200；核心 Router、Resident
   Hermes、OC App、Omnigent、Prefect 及依赖容器均恢复健康；
7. 临时 `keytmp` 已从 Git 工作目录删除，不进入提交和证据文件。

Session 历史中的旧 error 条目按事实保留，不应删除或误判为本轮仍失败。当前修复没有修改
`algorithm_practice` 文件，也没有修改业务代码；Git 变更只有本运行手册。后续应把 Router 上游凭据
从多个发布目录收口到一个受权限保护的 secret 真相源，由部署渲染到运行目录，避免另一个发布工作区
用旧私有配置覆盖线上；这属于下一步设计，不在本次应急更换中顺手扩 scope。
