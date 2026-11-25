# 自动化两条线：实现交接（给部署测试机）

Date: 2026-11-24，最后更新 2026-11-25 · 已合并到 master · 决策 [ADR 0171](../adr/0171-automation-has-two-lines-hosting-drives-over-acp-router-pulls-over-mcp.md)

设计：[概要](automation-two-lines-design.md)、[详细设计](automation-two-lines-detailed-design.md)。
原来的 [第 0 步交接](automation-two-lines-step0-handoff.md) 已并入本文第四节；以本文为准。

## 〇、现状一览（先读这一节）

**代码全部完成并在 master 上**：托管（ACP 引擎，Omnigent 已删）、中控（一句话加一次同意）、定时（OC 里的数据，被取时结算）、
自动化四页前端，测试全绿（已知基线失败除外，见三）。

**已在真实 Agent 上验证过的**

| 项 | 结果 | 在哪里 |
| --- | --- | --- |
| 托管 · Claude Code | 全链路完成一个真实托管任务；途中发现并修掉 3 个缺陷（见三） | 开发机 |
| 托管 · Codex | 复用 ChatGPT 登录完成真实的读、写、执行任务 | 发布机 |
| 中控 · Claude Code 充当常驻 Agent | 签到、读收件箱、记录处理；发现并修掉「任何 Agent 都当不了中控」的老缺陷 | 开发机 |
| 两个适配器的协议形状 | `initialize`、`session/new`、`-32000` 登录要求，均与实现一致 | 开发机、发布机 |

**还没验证、要测试机做的**：Windows 与 Mac 客户端（H5、H6、H11）、OpenClaw 与 Hermes 当中控（H8）、其余 Agent 与目录核实（H1、H3）、
最新 Claude 适配器的权限模式修复（H14）、推送与定时的真实时序（H9、H10）。

**账号安全（创始人 2026-11-25 规定）**：真实 Agent 的测试只用**专门的测试账号**，在测试机上跑；绝不用任何人的个人账号，
尤其不在创始人的机器上驱动他的 Claude 登录——经适配器、Agent SDK 或 `claude -p` 使用订阅登录可能违反厂商条款并导致封号。
`hosting/tests/real_agent_chain.py` 与 `oc_app/tests/real_router_chain.py` 开头都有这条警告。

## 一、做了什么

### 服务端（`oc_app/`、`hands/`、`distribution/`）

| 内容 | 位置 |
| --- | --- |
| Agent 目录：一份数据给出托管启动方式、接入命令、能否当中控与定时配方；12 条，全部 `verified: false` | `hands/adapters/directory.json`、`directory.py` |
| 接入合同升 `oc.agent-setup/4`：`autopilot` 段改为 `hosting`，新增 `router`、`directory`；`direct_mcp.after_connect` 删除；客户端命令由目录生成 | `distribution/bundle/setup.py`；公开 `/setup` 页同步改 |
| 租约改名：`wake="resident"` → `hosted`；`register-agent` 去掉 `schedules`；机器视图不再带定时 | `oc_app/modules/work/**`、`capabilities/work/claim.py` |
| `ask-human` 加 `kind="permission"` 与 `tool`；权限问题的选项固定为 `allow_once / allow_always / reject`，回答只能是其一 | `work/application/leases.py` |
| 登记路由改名 `/v1/account/hosting/registrations`、`/register`，凭据标签 `hosting-reg-*` / `*-hosting` | `http_api/account.py`、`public_surface.py` |
| 中控：签到历史与间隔、健康六态（加「来得慢」）、复制那句话时记意向、同意页绑定席位、值守时延后推送 | `automation/router/**`、`http_api/oauth.py` |
| 同意页：「这是哪个 Agent」与「干活 / 当我的中控」；所选种类记在 OAuth 客户端上，名册用它 | `http_api/oauth.py`、`account/adapters/oauth.py`、`agent/application/roster.py` |
| 定时组件：两张表、四种时间、在 `next-task`（带 machine）、`check-in`、`GET /v1/attention` 里结算 | `automation/schedules/**` |
| 中控工具 `schedules`、`set-schedule`、`start-schedule`（改定时必须带原话）；角色说明要求每 5 分钟签到 | `capabilities/automation/router.py` |
| 消息条目带 `answer`：提问、权限确认、到点的「先问我」 | `router/application/service.py` |
| 人用路由 +8：`seat/intent`、`schedules`、`schedule`、`schedule/state|remove|run-now|answer` | `http_api/routes.py` |
| 迁移尾追加 `automation.v2`（只建三张新表） | `bootstrap/retired_schemas.py` |
| 重新生成：图种子 253 节点、角色地图、能力清单；契约 116 个工具；指令审阅 pin | `oc_app/runtime/graph-seed.runtime.json` 等 |

### 托管组件与桌面客户端（`hosting/`、`frontend/client/host/`、`deployment/`、`official/site/`）

| 内容 | 位置 |
| --- | --- |
| 改名 `autopilot/` → `hosting/`、`oc_autopilot` → `oc_hosting`、命令 `oc-hosting`；发布脚本改为 `deployment/official/hosting_*` | 全包 |
| 删除 Omnigent（钉版、补丁、依赖锁、引擎、构建步骤）、本地定时、Codex 固定模型、Copilot SDK 路径、`full_access` | — |
| ACP 引擎：标准库 JSON-RPC over stdio，一个会话一个子进程；全部消息形状集中在 `engine/acp_protocol.py` | `engine/acp.py` |
| stdio→HTTP 的 MCP 转发器 `oc-hosting mcp-bridge`，给不接受 HTTP MCP 的 Agent | `mcp_bridge.py` |
| 目录副本 `oc_hosting/catalog.json`（测试保证与 `hands/adapters/directory.json` 一致）；适配器钉版 `hosting/adapters.json`（已钉，见「适配器」一节） | — |
| 驱动器：三档确认（`ask` / `project-files` 默认 / `never`）经 `ask-human kind=permission` 问人；等确认不算停滞；需要登录时交回而不是重开；状态变化即汇报；提示词改英文 | `driver.py`、`prompts.py` |
| 状态行：`run` 写 `starting / ready / degraded / stopping` 与闭集原因；`agents` 动作按目录逐行报告 | `hosting.py`、`cli.py` |
| 客户端：只显示组件报告的状态（1.5 秒计时器删除）；开启时自动检查 Agent；`openLogin` 打开系统终端；开机自启；页面合同 | `lib/hosting.cjs`、`main.cjs`、`preload.cjs`、`workspace/src/platform/hosting.ts` |
| 打包：Windows x64、macOS arm64、Linux x64/arm64 的桌面构建**必须**带托管组件、两个适配器与目录，缺了发布门禁失败 | `scripts/stage-hosting.cjs`、`build-runtime.cjs`、`release-gate.cjs`、`electron-builder.config.cjs` |
| 官网下载路径改为 `/hosting/`，四个平台的 `oc-hosting-*` 包 | `official/site/**` |

### 前端（`frontend/workspace`、`frontend/web`、`frontend/contract`）

| 内容 | 位置 |
| --- | --- |
| 接入合同 v4 的严格校验（`hosting`、`router`、`directory`）；`resident` → `hosted`；机器不再带定时；租约问题带 `kind` 与 `tool` | `contract/agent-setup.ts`、`work-dispatch.ts`、`automation.ts` |
| 起步条 | `surfaces/automation/start-strip.tsx` |
| 中控页：Agent 选择器 + 一句话（点之前就看得见）+ 已接入的 Agent；值守状态一行（含间隔）、三个数、暂停与更多；说明书和「它最近做了什么」折叠；各状态修法 | `router-surface.tsx` |
| 消息页：新筛选词；列表行内回答（权限确认、提问、到点的定时）；详情串起 来自定时 → 任务 → 问题；如实的空状态 | `messages-surface.tsx`、`answer-buttons.tsx` |
| 执行页：这台电脑一块里走完开启两步；常态一行；六种故障各一个修法；设置三档确认与开机自启；其他电脑；任务三态 | `machines.tsx`、`running-surface.tsx` |
| 定时页：OC 的定时 + 四行表单 + 空状态三个例子 + 详情最近 10 次 + 页顶提示；另列「Agent 那边的定时」（只读） | `schedules-surface.tsx` |
| 连带：新建任务选项「交给托管的电脑 / 我自己安排」；任务页显示来源（来自定时「…」或中控按你的话建的）；Agent 页接入去掉登记；手机「等你」行内回答；界面上不再有「自动驾驶」 | `work/`、`agent/`、mobile |
| 修掉一个已知缺陷：移除托管电脑时撤销凭据走 `DELETE /v1/account/credentials/hand/<label>`（原来调了不存在的路由） | `query/agent.api.ts` |

## 二、与设计稿的差异

| 设计稿 | 实际 | 原因 |
| --- | --- | --- |
| 3.4：中控 11 个工具 | 12 个，多一个 `start-schedule` | 中控要能代用户回答「先问我」的定时，且必须带原话；用 `decide` 表达不了 |
| 4.1：`automation_seat_intent` 未列 | 意向单独一张表，归 router | 同意页在请求上下文之外读它 |
| 3.3：「超过 10 分钟未处理 → 推送」由派发清扫顺带 | 照此实现；延后的推送记在席位文档里（最多 200 条） | 不新增循环 |
| 2.5：`ask-human` 的 `kind` | 另加 `tool` 参数 | 消息里要显示工具种类与标题 |
| 5.3：复制时记意向 | 在中控页**选中**一个 Agent 时就调用 `seat/intent` | 针对某个 Agent 的那句话由这个接口生成；意向 30 分钟后自动失效，无副作用 |
| 5.6：定时操作在功能区 | 页面上的普通按钮 | 自动化模块的动作目录里还没有直接动作；之后可补 |
| 5.5：「调整上限」 | 只打开设置 | 桥接的 `configure` 没有每日上限这一项（上限只在命令行改） |
| 改名「不留别名」 | 旧链接 `agent_view=autopilot` 不再跳转；组件不再读旧的 `oc.autopilot-*` 配置 | 按所有者规则，现有数据都是测试数据 |
| 2.6：适配器版本 | 已钉：`@agentclientprotocol/claude-agent-acp` 0.110.1、`@agentclientprotocol/codex-acp` 2.10.0 | 发布机实测后更新 |
| 2.2：会话的权限模式 | 新会话若不在「会问人」的模式，切到 Agent 的 `default` 模式（`session/set_mode`），本机设为「都不问」时不切 | 新版 Claude 适配器默认以 Claude 的 `auto` 模式开会话，会自己批准动作，OC 的确认档位就失效了 |

## 三、开发机上跑过的检查

开发机：Linux arm64，无 root、无 Electron、无真实 Agent。

| 命令 | 结果 |
| --- | --- |
| `oc_app/tests` 全部 126 个模块（`.venv/bin/python -m oc_app.tests.<name>`；2026-11-25 在 master `800b2f762` 上最后一次全跑） | 125 通过；只剩 `test_runtime_instruction_reviews_native` 失败，属已知基线（需要 `OC_RUNTIME_REVIEW_NATIVE_STORAGE`） |
| 新增 `check_automation_schedules` | 通过：时间规则、定时结算幂等与错过、先问我、暂停恢复、来得慢、同意页绑定、延后推送 |
| 新增 `check_oauth_consent_roles` | 通过 |
| `check_work_hosting`（原 `check_work_autopilot`） | 通过，含权限问题 |
| `distribution.tests.selftest_single_facade_bootstrap` | 通过 |
| `cd hosting && .venv/bin/python -m unittest discover -s tests` | 72 个，1 个跳过（需要 OC 在路径上） |
| `PYTHONPATH=.:hosting:hosting/tests .venv/bin/python -m unittest hosting.tests.test_e2e_real_oc` | 通过：真实 OC MCP + 假 ACP Agent，含权限确认经 `ask-human` 回答后送回 Agent |
| `.venv/bin/python -m unittest deployment.tests.test_hosting_release` | 9 个通过 |
| `frontend/client/host`：`node --test tests/*.test.cjs` | 206 通过、11 失败；在合并前的 master（`ede5b1116`）上逐个对照，失败的是同样 11 个，与本次无关 |
| `official/site`：`node --test tests/entry.test.mjs` | 10 通过 |
| `frontend/workspace`：`npx tsc -b`、`npm test` | 干净；126 通过 |
| `frontend/web`：`npx tsc -b`、`check:migration`、脚本测试 | 通过 |
| Playwright：web 的 smoke / agent-adapters / layout（自动化与 Agent 相关）、a11y 的自动化页、human-wait-message、core、mobile-independent；客户端 hosting.spec | 通过 |
| Playwright：`mobile-pwa.spec.ts`（`npm run test:pwa`，从当前源码重新构建） | 通过；之前的超时是环境问题 |
| 真实适配器：`@agentclientprotocol/claude-agent-acp@0.110.1`、`@agentclientprotocol/codex-acp@2.10.0`，用 `acp_protocol.py` 的形状发 `initialize` 与 `session/new` | 两者都接受；协议版本 1；都声明支持 HTTP MCP 与载入会话；Claude 带请求头的 HTTP MCP 会话建成；Codex 未登录时 `session/new` 回 `-32000 Authentication required`；Claude 未登录时 `session/new` 成功、第一次 `session/prompt` 回 `-32000`（不调用模型） |
| 发布机真实登录探针（Client 自带 Node 24.19） | Codex 复用 ChatGPT 登录并完成读、写、执行的真实临时仓库任务，收到 `read/edit/execute/think` 工具更新；Claude 新适配器能建会话，但 prompt 回 `-32000`。同机 `claude auth status` 虽显示 Pro，Claude CLI 自身也回 `401 OAuth access token has been revoked`，所以这里不能判定 Claude Pro 订阅兼容性，仍需 workstation 用有效登录完成 H4。 |
| 真实适配器 + `AcpEngine.probe`（PATH 上放会失败的替身 `claude`、`codex`） | 引擎用客户端的 Node 启动两个适配器，并把用户的可执行文件经 `CLAUDE_CODE_EXECUTABLE` / `CODEX_PATH` 交给适配器；替身失败时报告「launch-failed」 |

**真实 Agent 全链路（开发机 Linux arm64，已登录的 Claude Code）**：`hosting/tests/real_agent_chain.py claude`——
真实 OC MCP → 托管驱动器 → ACP 引擎 → `claude-agent-acp` → 本机 `claude`。一个托管任务 49 秒完成并提交，`hello.txt` 内容正确；
确认档位「每次都问我」下，人只被问了两次（写文件、跑命令），在 OC 里回答后送回 Agent。跑这条链时发现并修掉两个缺陷：
（1）Agent 调用 OC 自己的 MCP 工具（Claude 记作 `mcp__oc__*`）也被当成权限问题去问人——现在一律放行，OC 对每次调用自己做校验；
（2）Agent 并行调用两个工具时会同时发来两个权限请求，引擎只留最后一个，第一个永远没人答，会话卡住直到 10 分钟后重开——现在排队逐个回答。

**真实中控（开发机，已登录的 Claude Code 充当常驻 Agent）**：`oc_app/tests/real_router_chain.py`——真实 OC MCP（work + automation 两个根），
Claude Code 经一条 hand 凭据连上，人把它设为中控。第一次运行发现一个早已存在的缺陷：组合根读取调用方凭据时只认 `dict`，
而 Contexture 给的是只读映射，于是**任何 Agent 连接都被当成人本人，中控工具从来没有对真实 Agent 应答过**（单元测试直接构造身份，所以没暴露）。
修好后（`oc_app/bootstrap/services.py`，回归测试 `check_automation_actor`）：Claude 签到两次、读收件箱、对一条「执行受阻」记下转达，
席位显示正在值守；它也读懂了角色说明里「每 5 分钟回来」的要求。

**新版 Claude 适配器（0.110.1）重跑一次（开发机）**：任务 32 秒完成，但全程没有一个权限问题——查明是该版本默认以 Claude 的 `auto` 模式开会话。
已修：引擎在新会话后切到 `default` 模式（见二），用假 Agent 的测试验证；**没有**再用真实 Claude 验证（见〇的账号安全），留给测试机 H14。

开发机上没跑：Codex（没装）、其他 Agent、Electron 真机、Windows 与 Mac、受保护的原生构建、`official/site/scripts/test-edge.mjs`（要 Docker）。

## 四、测试机清单

在测试部署机上用 Codex 执行。凡是要用真实 Agent 的项，只用测试账号（见〇）。每项做完在这一节把结果补在后面，并提交到 master（提交信息带 `[skip ci]`，推送前先 fetch）。

可直接发给测试机 Codex 的话：

> 请拉取 one-creator 的 master，阅读 `docs/briefs/automation-two-lines-handoff.md`，从第〇节开始。按第四节的清单逐项在这台测试机上验证；
> 需要真实 Agent 的项只用专门的测试账号，绝不用个人账号。发现问题就修，修完跑相关测试；每项的结果写回第四节对应行的末尾。
> 不要为验证去触发 CI。最后提交到 master，提交信息带 `[skip ci]`，推送前先 fetch。

| # | 检查 | 依据 |
| --- | --- | --- |
| H1 | Claude、Codex 已在真机上核对（见三）。其余 Agent 照做——第 0 步 A 组：用 `tools/spikes/acp/` 的探测脚本核对 `hosting/oc_hosting/engine/acp_protocol.py` 的每个形状（`auth_required` 的错误码与出现时机、HTTP MCP 的 `headers` 格式、stdio 服务器是否省略 `type`、工具调用 `kind` 与 `locations` 的取值、`allow_always` 是否写进 Agent 的全局设置）；不一致就改这一个文件 | 托管子任务的 11 条待验证 |
| H2 | 已钉版（见三）。还要：在 `ELECTRON_RUN_AS_NODE` 下跑两个适配器；运行时不联网下载；Windows 上 `CLAUDE_CODE_EXECUTABLE` / `CODEX_PATH` 指向 npm 的 `.cmd` 垫片能否启动，不能就改为解析到真实入口 | 详细设计 2.6 |
| H3 | 核实 `hands/adapters/directory.json` 每一条的启动命令、探测名、安装与登录命令，并把核实过的改成 `verified: true` | 目录 12 条全部未核实 |
| H4 | **已定（创始人 2026-11-25）：与 T3 Code、Paseo 对齐。** 两者都经 Anthropic Agent SDK 驾驶本机已安装、已登录的 `claude`，用量计入用户自己的 Claude 套餐，不要求 API key（API key 只是可选的另一种接入）。本实现正是这样：`claude-agent-acp`（Agent SDK）+ `CLAUDE_CODE_EXECUTABLE` 指向用户的 `claude`。测试机只需确认：登录过期时任务交回、页面显示「需要登录」，重新登录后能继续 | 已定 |
| H5 | Windows：`.cmd` 垫片的 `cmd /d /s /c` 包装、UTF-8；打开终端登录；开机自启后托管自动恢复 | — |
| H6 | 用真实客户端在 Windows 与 Mac 上走一遍：开启 → Agent 就绪列表 → 选文件夹 → 完成 → 建一个托管任务 → 权限确认出现在消息里 → 允许一次 → 任务提交 | 执行页与消息页 |
| H7 | 每个 Agent 的「检查」会开一个从不发提示的空会话来判断是否要登录：确认不花钱、留下的历史可以接受。已知：Claude 适配器不声明登录方式、未登录也能建会话，所以「检查」显示就绪，第一个任务时才得到 `-32000` 并转为「需要登录」、任务交回 | 托管子任务第 4 条 |
| H8 | 中控工具已用真实 Claude Code 跑通（见三）。第 0 步 B 组：OpenClaw 与 Hermes 按新流程接入（中控页选 Agent → 复制一句话 → 粘贴 → 同意页选「当我的中控」），计动作数；跑 2 小时看间隔与「来得慢」 | 中控页 |
| H9 | 中控值守时：非紧急消息不推送，10 分钟没处理才推；中控暂停时立即补推 | 延后推送 |
| H10 | 定时：在定时页建一条每 15 分钟、一条先问我；开着托管时准点出任务；关掉托管与中控、只打开 OC 时才结算；错过的格子显示「当时没有人来取」 | 定时 |
| H11 | 发布：三个桌面平台的构建都带 `resources/hosting`，缺了门禁失败；体积 | 2.6 |
| H12 | ~~`mobile-pwa.spec.ts` 超时~~ 已解决：重新构建后通过，是环境问题 | 已完成 |
| H13 | Hermes（测试用中控）与 OC 一起升级 | 中控工具增加了三个 |
| H14 | 用测试账号的 Claude Code 跑 `hosting/tests/real_agent_chain.py claude`：在「每次都问我」下，写文件和跑命令都应出现权限问题；把本机设为「都不问」时不应出现 | 二、三的权限模式修复 |

## 适配器

`hosting/adapters.json` 钉了两个适配器；`hosting/packaging/fetch_adapters.py --out <dir>` 在受控构建机上按钉版安装（不跑安装脚本），
按声明省略可选依赖、删掉 `prune` 列出的路径，写 `adapter.json`，产物交给 `OC_HOSTING_ADAPTERS`。Codex 适配器自带一份 Codex（422 MB），
`prune` 把它删掉，靠 `CODEX_PATH` 用用户自己装的 Codex；删后约 18 MB。Claude 新适配器省略可选的内置 CLI，约 76 MB，
经 `CLAUDE_CODE_EXECUTABLE` 使用用户自己安装并登录的 Claude Code；两个适配器都不会在用户机器上安装或下载 Agent。
目录行的 `hosting.launch.executable_env` 决定用哪个变量。

## 五、改这一块时要记住

- 新迁移追加到 `oc_app/bootstrap/retired_schemas.py` 的 `RETIRED_DROPS`（唯一的迁移尾）；本次是 `automation.v2`，只建表。
- 加减 MCP 工具后：`tools/architecture/generate_graph_seed.py --write`、`generate_mcp_role_map.py`、`tools/distribution/compile_capability_manifest.py`、
  `capabilities.yaml` 的工具数与列表、`wire-baseline.json`、`runtime_instruction_reviews.py` 的 pin，以及各测试里的计数（253 节点、116 工具、91 条人用路由）。
- `hands/adapters/directory.json` 改了要同步 `hosting/oc_hosting/catalog.json`（测试会提醒）。
- 页面只按目录声明的字段渲染，不要按 Agent 的 id 写分支。
