# OC 自动驾驶：交接清单（给测试部署机）

Date: 2026-11-10
Branch: 已合并进 `master` 并推送（开发分支 `feat/oc-sprite`，「小精灵」是早期名字；产品已改名 OC 自动驾驶）
Design: [详细设计](oc-autopilot-detailed-design.md) · [实施计划](oc-autopilot-implementation-plan.md) ·
[ADR 0155](../adr/0155-oc-autopilot-on-agent-machines.md)

---

## 0. 结论

- **OC 侧**：任务可选「自动驾驶」（`unattended`，可指定 `machine`、`agent`）；租约支持机器、并发槽、Agent 过滤，
  新增 `check-lease`、`resident` 唤醒级别、机器视图与移除；账户新增一次性安装码与注册；`/api/setup` 的 `autopilot`
  段；Agent → 自动驾驶管理页；新建任务第三种推进方式。已有调用者行为不变。
- **执行器**：`autopilot/` 下独立程序（标准库 Python）+ 精简版 Omnigent（锁定提交 + 补丁 + 哈希依赖锁，保留 server
  与 Host，只绑 127.0.0.1）。支持审核过的 Agent（10 个原生 + 按需的 Copilot）；已退役的 Hermes 不重新启用。
- **开发机做不到的**：已登录的 Agent 把任务真正做完；除 Claude Code 外的各家 Agent（开发机没装）；浏览器里点界面；
  官方站发布；macOS / 多台机器；真实部署的 OC。

## 0.1 测试机从哪开始

1. `git pull` master；按主仓库惯例跑一遍 OC 的检查（§2 列表），确认合并后在测试机上也是绿的。
2. 在真实部署的 OC 上设 `OC_OFFICIAL_HOME_ORIGIN`，重启后看 `/api/setup` 有 `autopilot` 段（T1 之前，页面会提示联系管理员）。
3. 构建并发布执行器（T1）→ 用 OC 页面「添加机器」在一台已登录 Claude Code 的 Linux 上安装（T2–T4）。
4. 跑真实任务（T5–T7），这是开发机唯一做不到、也最关键的一步；再做其余各项。
5. 把结果写回本文件 §3 的「通过标准」旁（或新开一节「测试机结果」），需要创始人定的写进 §5。

关于安装码：它只在**第一次注册机器**时用一次（1 小时内有效）。注册后机器拿到长期凭据，重启、断网恢复、升级都自动连回，
不需要再认证；只有在 OC 里移除机器、吊销凭据或删掉 `~/.config/oc-autopilot` 后才需要重新「添加机器」。创始人已确认这个设计。

## 1. 提交（`git log origin/master..feat/oc-sprite`）

| 提交 | 内容 |
|---|---|
| `c583df22` | OC：首版任务字段、租约（机器、槽位、`check-lease`、`resident`、机器视图）、接入码、生成物 |
| `d7772ac1` `d475b6c3` | 首版执行器与精简 Omnigent、文档 |
| `598a51c6` `3938efae` | 首版界面；修复接入合同解析（K1）；重建发布包 |
| `d0505529` | 首版交接 |
| `484dd7ab` | **改名 OC 自动驾驶**；字段改为 `unattended`/`machine`/`agent`；一次性安装码；机器移除 |
| `17c4fb76` | 执行器：全部 Agent、一机一凭据、安装码连接、`install.sh --oc --token` |
| `771ceb96` | 界面：Agent → 自动驾驶页、新建任务三种方式 |
| 之后 | 重建发布包；文档改为最终形态；合并 `origin/master`（冲突两处：`lease-panel.tsx` 两边都保留，`test_graph_managed.py` 用上游新断言、节点数 428） |

## 2. 开发机已验证

**OC（主仓库虚拟环境，全部通过）**：`check_work_autopilot`（字段、机器/Agent/槽位领取、普通 Agent 被挡、
`check-lease` 不写时间线、改方向与回答可见、叫停、过期回收、机器视图与移除）、`check_account_http_session`（真 OC App
进程：安装码签发、误用 403、坏机器 422、注册得本机凭据、用过的码 401）、`check_work`、`check_work_leases`、
`check_work_lease_composition`、`test_work_objectdb_store`、`test_runtime_instruction_reviews`、`test_graph_managed`、
`check_application_root`、`check_routing_surface`、`check_http_api`、`check_public_surface`、`test_agent_setup_entry`、
`test_agent_entry_adapters`、`test_distribution_entrypoints`、`check_distribution_facade`、`selftest_v2.py`、
`check_oc_app_contracts.py`（125 条路由）、三个生成器 `--check`、三个发布包 `--check`、`check_repository_hygiene.py`、
`check_domain_layout.py`。

**执行器**：单元 23 项（`cd autopilot && PYTHONPATH=.:tests python3 -m unittest tests.test_driver tests.test_parts`）；
端到端（`PYTHONPATH=.:autopilot:autopilot/tests .venv/bin/python -m unittest autopilot/tests/test_e2e_real_oc.py`）。

**旧源码原型（已作废）**：曾由 `python3 autopilot/packaging/build.py` 产出 5.8 MB wheel 压缩包，并在本地文件服务器
完成安装；该包包含可恢复的产品 Python 源码，不能作为商业发布证据，构建入口和官网路由均已 fail closed。当前接棒任务
必须以 `deployment/official/autopilot_bundle.py` 的自包含平台机器码包重新完成以下运行证据。旧原型安装后的 Omnigent 曾能 `omnigent start` 起
server 与 Host 免登录；会话专属 Agent 包建会话、OC 的 MCP 只挂在该会话、发消息、查状态、停止、按标签找回都按预期；
真实 Claude Code 在会话里收到消息。Host 的可用性报告实测：隔离环境里 Claude 为 `needs-auth`、其余为未安装，执行器
据此不领任务（不白开会话）。**用这台开发机的真实 Claude 登录跑完任务会消耗创始人额度，没有做。**

**前端**：`frontend/workspace` 的 `tsc -b`、lint、36 项单元测试（含 `autopilot.test.mjs`，用服务器生成的接入合同作夹具）；
`frontend/web` 的 `tsc -b`（除本机缺的 Playwright / Vite 插件类型）、lint、`check:migration`（22 个界面、52 个动作、
62 条路由样例）、`build-handbook` 测试。

**开发机未通过、与本次无关**：`check_single_facade_host`（路由计数断言在 origin/master 上即失败）、
`test_runtime_instruction_reviews_native`（缺 Contexture schema 文件）、`product_source_boundary`（只报本机旧 worktree）。

## 3. 测试部署机必须验证

准备：一台或多台装好并登录了 Agent 的 Linux 机器（Ubuntu 22.04/24.04；不预装 Python/venv/uv），尽量覆盖
Claude Code、Codex 与至少一个其他 Agent（OpenCode / Qwen Code / Cursor …）；一个真实部署的 OC，设置
`OC_OFFICIAL_HOME_ORIGIN`。

| # | 内容 | 通过标准 |
|---|---|---|
| T1 | 发布：在干净 `master` 上运行 `build-autopilot-release.sh`，发布签名清单、安装器与 Linux x86_64/arm64 `.tar.xz` | 私有层全 native；无产品源码/wheel；两个归档、Ed25519、大小与 SHA-256 一致 |
| T2 | 添加机器：OC → Agent → 自动驾驶 → 添加机器 → 生成安装命令 → 在无 Python/uv 的干净用户目录粘贴运行 | 自包含安装、注册、用户服务启动成功；页面一分钟内显示「已上线」；记录下载/安装体积与用时 |
| T3 | 安装码安全 | 同一条命令在第二台机器上运行被拒（码已用过）；超过 1 小时的码被拒 |
| T4 | 机器页 | 显示就绪的 Agent（与 `oc-autopilot agents` 一致）、并发、服务的项目；`oc-autopilot doctor` 全绿 |
| T5 | 各 Agent 跑完任务：新建「自动驾驶」任务，依次指定 Claude Code、Codex、另一个 Agent | 几秒内被对应 Agent 领走；时间线有「开工」；Agent 真正完成并通过验收；或运行 `current/bin/python autopilot/tests/real_chain.py --project <项目> --agent <agent>` 退出码 0 |
| T6 | 完全放权：`oc-autopilot set full_access true` 后重复 T5 的 Codex 与 Claude | 记录不放权时是否会卡在确认（见 D1、D2） |
| T7 | 五种故障：①两台机器抢同一任务；②执行中叫停；③执行中结束 Agent 进程或 Omnigent 会话；④ask-human 后回答；⑤执行中重启执行器服务 | ①只有一台领到；②5–10 秒内停止并阻塞；③重开并写时间线，超过次数交回且理由含 Agent 最后一句话；④回答后被叫醒继续；⑤重启后接着看护 |
| T8 | 离线与移除：停掉服务；再在页面「移除」 | 页面显示离线；租约到期后任务回到待领；移除后机器消失，该机器的凭据失效（`oc-autopilot doctor` 报 OC 拒绝凭据） |
| T9 | 定时：`oc-autopilot schedule add --id nightly --project <项目> --title 夜间检查 --every 10` | 每 10 分钟建一张自动驾驶任务并被领走；项目「自动化」页显示该定时；同一周期不重复 |
| T10 | Copilot：`oc-autopilot agents --enable copilot` 后重启服务 | SDK 安装成功；Host 报告 Copilot 就绪后能领任务（记录是否需要额外登录） |
| T11 | 升级：版本号 +1 重新构建并安装 | 服务不需重装；`current` 指向新版本；旧环境被删除 |
| T12 | 安全：`~/.config/oc-autopilot`、`~/.local/state/oc-autopilot/omnigent` 权限；`ss -ltnp` | 只本人可读；Omnigent 只监听 127.0.0.1 |
| T13 | 浏览器：Playwright（`test:ui-contract`、`setup.spec.ts`、`core.spec.ts`）与人工走查 | `/setup` 正常（K1）；自动驾驶页三步、复制、实时上线、移除确认；新建任务三种方式与选择器；没有机器时的提示链接 |
| T14 | macOS（可选） | 同 T2–T5，launchd 服务 |

## 4. 已知问题

| # | 说明 |
|---|---|
| K1 | **顺带修复**：删除 Omnigent 后服务器发 `oc.agent-setup/2`、agents 不带 `native_daily_sessions`，前端解析原先只认 `/1` 且要求该字段，`/setup` 页会判合同无效。已修；T13 确认 |
| K2 | 精简补丁基于上游 0.14.0（Alpha）；升级上游要重跑构建、`omnigent start` 与真实链路 |
| K3 | 会话专属 Agent 包里带本机凭据，存在本机 Omnigent 数据目录；T12 确认权限 |
| K4 | Host 启动时探测所有适配，未装的 Agent 在 Host 日志里报警告；无害 |
| K5 | **已关闭**：旧 wheel 原型含 Python 源码，已删除发布物并关闭路由；新发布门禁要求私有层 100% native、产品树无 `.py`/wheel/构建中间源码，签名和安装时都会复验 |
| K6 | 未设置 `OC_OFFICIAL_HOME_ORIGIN` 时，添加机器页提示联系管理员 |
| K7 | 开发分支名仍叫 `feat/oc-sprite`，已合并进 master，不再使用 |

## 5. 需要创始人决定

| # | 问题 | 当前默认 |
|---|---|---|
| D1 | 不放权时 Codex / Cursor 是否默认 `yolo` | 否（`full_access=false`），可能卡在确认后被交回；按 T6 结果定 |
| D2 | Claude Code 不放权时的权限模式 | `auto`（上游无人值守示例的做法） |
| D3 | 发布路径与负责人 | `<官方站>/autopilot/`，测试部署机构建上传 |
