# OC 小精灵：交接清单（给测试部署机）

Date: 2026-11-10
Branch: `feat/oc-sprite`（基于 `origin/master@69f4fc48`，未推送）
Design: [详细设计](oc-sprite-detailed-design.md) · [实施计划](oc-sprite-implementation-plan.md) ·
[ADR 0155](../adr/0155-oc-sprite-unattended-runner-on-agent-machines.md)

这份清单写明做了什么、开发机上验证到哪一步、测试部署机必须验证什么、哪些事要创始人决定。

---

## 0. 结论

- **OC 侧**：任务可选「无人值守」（`runner=sprite`，可选 `machine`）；租约支持机器与并发槽、新增 `check-lease`、
  唤醒级别 `resident`、派发视图的 `machines`；接入码种类 `sprite`；`/api/setup` 的 `sprite` 段；Work 界面追加第三种
  推进方式、机器选择、安装指引、机器列表、机器上的定时。已有调用者行为不变。
- **小精灵**：`sprite/` 下独立程序（标准库 Python）+ 精简版 Omnigent（锁定提交 + 一个补丁 + 哈希依赖锁，保留
  server 与 Host，只绑 127.0.0.1）。连接、领任务、多轮续跑、改方向、问人后唤醒、卡住与失败重开、交回、定时、
  用户级服务都已实现。
- **开发机做不到的**：已登录的 Claude Code / Codex 把任务真正做完、Codex 的原生适配、浏览器里点界面、
  官方站发布、macOS / 第二台机器、真实部署的 OC。

## 1. 提交

| 提交 | 内容 |
|---|---|
| `c583df22` | OC：任务字段、租约（机器、槽位、`check-lease`、`resident`、机器视图）、接入码、`/api/setup` 的 `sprite` 段、生成物与固定计数；ADR 0155、设计、计划 |
| `d7772ac1` | 小精灵本体、精简 Omnigent 构建（`sprite/omnigent`）、构建与安装脚本、测试 |
| `d475b6c3` | 文档改为最终方案（精简版 Omnigent）与实测数据 |
| `598a51c6` | Work 界面；顺带修复接入合同解析（见 §4 K1） |
| `3938efae` | 重建 Client 与 Hand 发布包 |

## 2. 开发机已验证

**OC（主仓库虚拟环境，全部通过）**

- 新检查：`python -m oc_app.tests.check_work_sprite`（字段、机器与槽位领取、普通 Agent 看不到无人值守任务、
  `check-lease` 不写时间线、改方向与回答可见、叫停、过期回收、机器视图）。
- 既有：`check_work_leases`、`check_work_lease_composition`、`check_work`、`check_work_context`、`check_work_planning`、
  `test_work_objectdb_store`、`test_runtime_instruction_reviews`、`test_graph_managed`、`check_application_root`、
  `check_routing_surface`、`check_http_api`、`check_public_surface`、`check_message`、`check_message_producers`、
  `test_agent_setup_entry`、`test_agent_entry_adapters`、`test_distribution_entrypoints`、`check_distribution_facade`、
  `check_account_device_authorizations`、`check_account_credentials`、`check_account_http_session`、
  `distribution/tests/selftest_v2.py`、`selftest_agent_adapters.py`、`check_oc_app_contracts.py`、
  `generate_graph_seed.py --check`、`generate_mcp_role_map.py --check`、`compile_capability_manifest.py --check`、
  三个发布包的 `--check`、`check_repository_hygiene.py`、`check_domain_layout.py`、ADR 校验与索引。

**小精灵**

- 单元（22 项）：`cd sprite && PYTHONPATH=.:tests python3 -m unittest tests.test_driver tests.test_parts`
- 端到端（真 OC App 的 MCP over HTTP + 驱动器 + 假会话）：
  `PYTHONPATH=.:sprite:sprite/tests .venv/bin/python -m unittest sprite/tests/test_e2e_real_oc.py`
  覆盖：普通 Agent 被挡、小精灵领取、定时建任务且同一周期不重复、机器视图、多轮、改方向、问人等待与唤醒、
  带证据提交后结束会话、叫停、伪造令牌被拒。
- **精简 Omnigent 实测**：从锁定提交 `fc89a3ba` 打补丁构建，`omnigent start` 起本机 server 与 Host（免登录）；
  会话专属 Agent 包建会话、OC 的 MCP 只挂在该会话、发消息、查状态、停止、按标签找回都按预期。
  原版不含前端 494 MB / 94 个包 → 精简后 125 MB / 67 个包。
- **构建与安装**：`python3 sprite/packaging/build.py --out <dir> --uv <uv>` 产出 5.8 MB 压缩包；
  用本地文件服务器模拟官方站，`curl … | sh` 下载、校验、安装、`oc-sprite --version` 通过。
- **真实链路**：`real_chain.py --fixture`：进程内 OC → 小精灵 → 精简 Omnigent → 真 Claude Code。
  因开发机 Claude 未登录，会话回复「Not logged in」，小精灵重开一次后交回并在时间线写明原因——链路本身通。

**前端**：`frontend/workspace` 的 `tsc -b`、lint、单元测试（36 项，含新的 `tests/views/sprite.test.mjs`，
用服务器实际生成的接入合同做夹具）；`frontend/web` 的 `tsc -b`（除本机缺的 Playwright / Vite 插件类型）与 lint。

**开发机未通过、与本次无关**

| 检查 | 原因 |
|---|---|
| `check_single_facade_host` | 路由计数断言 141 而实际 124，`routes.py` 未改动，`origin/master` 上即如此 |
| `test_runtime_instruction_reviews_native` | 缺 Contexture 的 schema 文件（环境） |
| `product_source_boundary` | 只报本机旧 worktree（`.claude/worktrees/…`）里的文件 |

## 3. 测试部署机必须验证

准备：一台跑 Claude Code 且已登录的 Linux 机器（Ubuntu 22.04/24.04，`python3.12` 与 `python3.12-venv`），
最好再有一台装了 Codex 的机器；一个真实部署的 OC（私有云或本机），设置 `OC_OFFICIAL_HOME_ORIGIN`。

| # | 内容 | 通过标准 |
|---|---|---|
| T1 | 发布：在官方站 `/sprite/` 下放 `install.sh`、`LATEST`、`SHA256SUMS`、`oc-sprite-<版本>.tar.gz`（用 `build.py` 在发布机构建） | `curl -fsSL <官方站>/sprite/install.sh \| sh` 可下载并校验通过 |
| T2 | 安装：分别在有 `uv` 与没有 `uv` 的机器上安装 | `~/.local/bin/oc-sprite --version` 正常；`~/.local/share/oc-sprite/current/bin/omnigent` 存在；记录安装体积与用时 |
| T3 | 连接：`oc-sprite connect <OC 地址>` | OC 的 `/link` 页显示「OC 小精灵」与对应文案；贴回授权码后连接成功；`systemctl --user status oc-sprite` 运行；按提示执行 `loginctl enable-linger` 后退出登录仍运行 |
| T4 | `oc-sprite project add <项目> <文件夹>`，等最多 10 分钟或重启服务 | Work → Agent → 任务派发出现「无人值守的机器」，在线、Agent、并发、服务的项目正确；`oc-sprite doctor` 全绿 |
| T5 | Work 界面新建「无人值守」任务（任意机器 / 指定机器各一次） | 几秒内被领走；任务详情的持有者显示机器；时间线有「开工」；Claude Code 真正完成并通过验收，任务变为已完成 |
| T6 | `python sprite/tests/real_chain.py --project <项目> --agent claude`（在小精灵那台机器上，用 `current/bin/python`） | 退出码 0，任务 done |
| T7 | Codex：同 T5/T6，`--agent codex` | 记录 `codex-native` 在 `yolo: false` 下是否会卡在确认；见 D1 |
| T8 | 五种故障：①两台机器同时在线抢同一任务；②执行中叫停；③执行中 `kill` 掉 Agent 进程或在 Omnigent 里结束会话；④Agent 用 ask-human 提问，人回答后继续；⑤执行中重启小精灵服务 | ①只有一台领到；②5–10 秒内会话停止，任务阻塞；③小精灵重开会话并写时间线，超过次数交回；④回答后会话被唤醒继续；⑤重启后接着看护同一租约（或会话不在时重开） |
| T9 | 不在线：停掉小精灵服务 | 派发页显示离线；持有的租约到期后任务回到待领；新建无人值守任务时显示安装指引 |
| T10 | 定时：`oc-sprite schedule add --id nightly --project <项目> --title 夜间检查 --every 10` | 每 10 分钟建一张任务并被领走；项目「自动化」页显示该定时；同一周期不重复 |
| T11 | 升级：构建版本号 +1 的包再安装 | 服务不用重装，`current` 指向新版本，旧环境被删除 |
| T12 | 安全：检查 `~/.config/oc-sprite`、`~/.local/state/oc-sprite/omnigent` 的权限；`ss -ltnp` | 凭据与 Omnigent 数据只本人可读；Omnigent 只监听 127.0.0.1 |
| T13 | macOS（可选）：安装、`connect`、launchd 服务 | 同 T2–T5 |
| T14 | 浏览器：`frontend/web` 的 Playwright（`test:ui-contract`、`setup.spec.ts`）与人工走查 Work 界面 | `/setup` 页能显示（见 K1）；新建表单、安装指引的复制按钮、派发页机器列表、自动化页定时正常 |

## 4. 已知问题

| # | 说明 |
|---|---|
| K1 | **顺带修复**：删除 Omnigent 后服务器发 `oc.agent-setup/2` 且 agents 不再带 `native_daily_sessions`，而前端解析只认 `/1` 且要求该字段，`/setup` 页会判合同无效。已改为两版都认、字段可缺省；T14 请在真实部署上确认 |
| K2 | 精简补丁基于上游 0.14.0（Alpha）。升级上游要重跑：构建、`omnigent start`、`real_chain.py` |
| K3 | 会话专属 Agent 包里带 hand 凭据，存在 `~/.local/state/oc-sprite/omnigent`；T12 确认权限 |
| K4 | Host 启动时会探测所有适配，未装的 Agent（如 Codex）在 Host 日志里报 ImportError 警告；无害 |
| K5 | 小精灵安装包第一版带 Python 源码（创始人：先不考虑付费与保护） |
| K6 | 没有 `OC_OFFICIAL_HOME_ORIGIN` 时，`/api/setup` 的安装命令为空，界面提示联系管理员 |
| K7 | 未推送；GitHub Actions 额度紧张，推送前请先问创始人 |

## 5. 需要创始人决定

| # | 问题 | 当前默认 |
|---|---|---|
| D1 | 无人值守时 Codex 是否默认 `yolo`（不问确认、不沙箱） | 否（`full_access=false`），可能在确认处卡住后被交回；按 T7 结果再定 |
| D2 | Claude Code 默认权限模式 | `auto`（上游无人值守示例的做法）；`full_access=true` 时为 `bypassPermissions` |
| D3 | 小精灵发布放在官方站哪个路径、谁来发 | `<官方站>/sprite/`，由测试部署机构建并上传 |
