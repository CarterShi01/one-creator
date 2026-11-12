# OC 自动驾驶：详细设计

> 状态：已接受，2026-11-10 与创始人逐轮讨论定稿。决策见
> [ADR 0155](../adr/0155-oc-autopilot-on-agent-machines.md)；前置是
> [ADR 0154](../adr/0154-agents-pull-work-under-a-lease-and-omnigent-exits.md) 的领任务合同。
> 实施见[计划](oc-autopilot-implementation-plan.md)，测试机清单见[交接](oc-autopilot-handoff.md)。
> Omnigent 的接口事实来自删除前 tag `pre-omnigent-prefect-removal-2026-11-10` 的 provider 代码，以及上游锁定版本
> `fc89a3ba`（0.14.0）的源码与开发机实测。

---

## 0. 结论

- **两层心智**：只用 MCP 接入 Agent，Agent 自己来领任务——不需要任何安装；想让 Agent 自己持续干活——装
  「OC 自动驾驶」。名字和入口都按这个区分。
- **执行器 = 领租约的特殊 Agent + 本机的精简版 Omnigent。** 对 OC 只说租约那几句话；对本机经 Omnigent 的
  server 与 Host 开、续、停、查会话。不自己重写执行器。
- **精简是改 Omnigent 的源码与依赖**：保留 server 与 Host；去掉 Web 前端、第二份 Claude Code、SDK 类适配依赖。
  安装后 125 MB（原版不含前端 494 MB）。
- **支持 Omnigent 能驱动的全部 Agent**，可用与否以本机 Host 的报告为准。
- **安装像 CI 自托管 Runner**：OC 页面「添加机器」→ 一条带一次性安装码的命令 → 实时上线。
- **租约是唯一权威**；每台机器各自管理，机器之间只经 OC 协调；OC 中心与 OC 客户端都不装 Omnigent。

## 1. 命名

| 场合 | 用词 |
|---|---|
| 产品名 | OC 自动驾驶；英文 OC Autopilot |
| 命令 | `oc-autopilot` |
| Work 里的推进方式 | 我来推进 / 交给 Agent（它来领取）/ 自动驾驶（在你的机器上持续执行到通过） |
| 管理页 | Agent → 自动驾驶 |
| 接入码种类、在线记录的 runner | `autopilot` |
| 唤醒级别 | `resident`，界面显示「随叫随到 · 自动驾驶」 |

## 2. 用户流程

### 2.1 添加机器（照 CI 自托管 Runner）

1. 在 OC 的 **Agent → 自动驾驶** 点「添加机器」。页面说明：只在想让 Agent 自己干活时才需要。
2. 点「生成安装命令」：OC 签发一次性安装码（1 小时，只能用一次），页面给出：

   ```text
   curl -fsSL <官方站>/autopilot/install.sh | sh -s -- --oc https://my-oc.example.com --token oc_bootstrap_…
   ```

3. 在跑 Agent 的机器上粘贴运行。脚本：下载并校验 → 装到 `~/.local/share/oc-autopilot` → 用安装码注册本机、
   拿到本机凭据 → 装成用户级服务并启动 → 在终端里逐个问「项目名 + 本机文件夹」。
4. 页面在等待时每 3 秒刷新一次，机器一上线就显示「已上线」。

没有浏览器在旁边时，`oc-autopilot connect <OC>` 走接入码流程（终端打印码，任意设备上确认后贴回授权码）。

### 2.2 日常

| 场景 | 发生什么 |
|---|---|
| 派活 | Work 新建任务选「自动驾驶」，可指定机器与 Agent。执行器几秒内领走，开会话开工；一轮结束自动续下一轮，直到提交通过验收 |
| 需要人 | Agent 用 ask-human 提问；人在 OC 回答；执行器把空闲的会话叫醒一次 |
| 叫停 / 改方向 | 叫停几秒内生效（执行器下一次 `check-lease` 就停会话）；改方向作为一条消息发进会话 |
| 卡住 / 失败 | 超过卡住时限或会话失败：停掉、开新会话重来；超过次数交回并阻塞，理由里写明会话最后一句话 |
| 机器离线 | 机器显示离线；它持有的租约到期后任务回到待领 |
| 定时 | 本机配置的定时到点在项目里建一张自动驾驶任务并自己领走；项目「自动化」页只读显示 |
| 移除机器 | 自动驾驶页「移除」：OC 忘掉这台机器并吊销它的凭据 |

### 2.3 装与不装

| | 只用 MCP 接入 | 装了自动驾驶 |
|---|---|---|
| 没开会话时 | 等 Agent 自己来领或你提醒 | 自动开工 |
| 一轮做完 | 停下 | 自动续到验收通过 |
| 卡住 | 租约过期后才知道 | 发现并换会话重来 |
| 叫停 | Agent 下次调用时生效 | 几秒内生效 |
| 同时做几件 | 每个 Agent 一件 | 每台机器 N 个并发槽 |

## 3. 架构

```text
跑 Agent 的机器（每台各一套）                         中心 OC（本机或私有云）
┌──────────────────────────────────────┐
│ oc-autopilot（驱动器，标准库 Python）    │  MCP work/claim（本机凭据）
│   ├─ 配置：项目→文件夹、并发、轮次…       ├──────────→  租约 / 时间线 / 机器在线记录
│   ├─ 每个并发槽一个驱动循环             │
│   └─ 引擎接口：开 / 续 / 停 / 查         │
│        │ HTTP 127.0.0.1                │
│   精简版 Omnigent server（单用户，SQLite）│
│        │                               │
│   Omnigent Host ─→ 各 Agent 的会话       │──MCP（同一张凭据，只挂在这个会话上）──→ work/claim、执行角色
└──────────────────────────────────────┘
```

每台机器一个只供本机用的 Omnigent，互不知道；它们不是会话权威，只是本地引擎。OC 是共享上下文空间，执行与循环
留在 Agent 那一侧。会话数据留在本机（`~/.local/state/oc-autopilot/omnigent/`），不上传。

## 4. OC 侧改动（全部追加）

### 4.1 任务字段

| 层 | 改动 |
|---|---|
| 存储 | 元数据 `oc_unattended`（`"1"`/空）、`oc_machine`（`machine://…`/空）、`oc_agent`（Agent 种类/空） |
| 投影 | `execution.unattended`（bool）、`execution.machine`、`execution.agent`（字符串或 `null`） |
| 写入 | `create_task` / `update_task` 的 `unattended`、`machine`、`agent`；自动驾驶只允许自动执行任务；机器与 Agent 只允许随自动驾驶出现；改成手动时清空 |
| MCP | `work` 角色的 `create-task`、`update-task` 增加同名参数 |

### 4.2 租约

| 项 | 改动 |
|---|---|
| 唤醒级别 | `WAKE_LEVELS` 最前面加 `resident`，属推送级 |
| `register-agent` | 可选 `machine`、`machine_label`、`capacity`、`version`、`schedules`；声明机器必须是 `resident`，反之亦然 |
| `next-task` | 可选 `machine`、`slot`。不带机器的调用者跳过自动驾驶任务（「runs on OC Autopilot」）；带机器的只拿自动驾驶任务，且机器为空或相同、Agent 为空或相同 |
| 持有者 | 带机器时记录 `machine`、`machine_label`、`slot`；持有者键含槽位，在线记录按「凭据 + Agent + 机器」一行 |
| `check-lease` | 新工具：读状态、指令、未送达回答；活动时顺延（每个汇报间隔最多写一次）；不写时间线 |
| `dispatch-status.machines` | 由 `resident` 在线记录按机器聚合：在线、版本、Agent、项目、并发、在做的租约、定时 |
| `forget_machine` | `POST /v1/work/machines/remove`：删除该机器的在线记录，返回它用的凭据标签 |

### 4.3 账户与接入

| 项 | 改动 |
|---|---|
| 一次性安装码 | `POST /v1/account/autopilot/registrations`（需登录的人）：签发 `bootstrap` 凭据，标签 `autopilot-reg-…`，1 小时 |
| 注册 | `POST /v1/account/autopilot/register`（Bearer 安装码）：先吊销安装码，再签发本机 MCP 凭据 `<机器>-autopilot`，返回凭据与 `principal_ref` |
| 接入码种类 | 加 `autopilot`（备用流程）；确认页显示「OC 自动驾驶」 |
| `/api/setup` | `autopilot` 段：安装命令模板（含 `{token}`，取 `OC_OFFICIAL_HOME_ORIGIN`）、`registration_path`、连接与项目命令、支持的 Agent 列表 |

### 4.4 界面

| 位置 | 内容 |
|---|---|
| Agent → 自动驾驶（新页） | 说明；机器卡片（在线/离线、版本、就绪的 Agent、并发占用、服务的项目、在做的任务、移除并吊销）；「添加机器」三步 |
| Work 新建任务 | 第三种推进方式「自动驾驶」：选机器（默认任意在线）与 Agent（默认任意就绪）；没有在线机器时只有一行提示与「去添加机器」链接 |
| 任务详情 / 租约面板 | 推进方式显示「自动驾驶 · 机器 · Agent」；持有者显示机器；叫停文案「几秒内生效」 |
| Agent → 任务派发 | 一行「自动驾驶：N 台在线 · 管理机器 →」 |
| 项目 → 自动化 | 「机器上的定时」只读 |

## 5. 执行器内部

### 5.1 目录与配置

```text
~/.config/oc-autopilot/config.json        配置（0600）
~/.config/oc-autopilot/credentials/machine 本机 MCP 凭据（0600）
~/.local/state/oc-autopilot/              在途租约、定时记录、日志、Omnigent 数据
~/.local/state/oc-autopilot/worktrees/    自动驾驶托管的逐任务 Git worktree（0700）
~/.local/share/oc-autopilot/              venv-<版本>/ 与 current 链接
```

| 字段 | 默认 | 含义 |
|---|---|---|
| `oc_url`、`machine_ref`、`machine_label` | 由连接写入 | 中心 OC 与本机身份 |
| `agents` | `[]` | 允许驱动的 Agent；空表示「本机 Host 报告就绪的全部」 |
| `projects` | `{}` | 项目 → 本机文件夹；**只为这里的项目领任务** |
| `concurrency` / `max_rounds` / `stall_minutes` / `max_restarts` / `poll_seconds` / `claim_seconds` | 1 / 8 / 20 / 2 / 5 / 10 | 并发、轮次、卡住、重开、问指令与领任务间隔 |
| `worktrees` | `auto` | 并发 > 1 且是 git 仓库时每份租约开独立 worktree |
| `full_access` | `false` | 完全放权（见 5.4） |
| `schedules` | `[]` | `{id, project, title, description, acceptance, every_minutes 或 daily_at}` |

### 5.2 驱动循环（每个槽一个）

每 `poll_seconds`：对每份在途租约调 `check-lease` → 已结束就停会话；有新方向就发进会话；等人时不发新一轮；
回答到达而会话空闲就叫醒一次；暂停时不发新一轮；会话空闲且未提交就发「继续」（第 N 轮，到 `max_rounds` 交回并阻塞）；
失败或超过卡住时限就重开（到 `max_restarts` 交回并阻塞）。然后处理到点的定时；每 10 分钟刷新一次可用 Agent 并登记；
空闲槽每 `claim_seconds` 按可用 Agent 依次领任务。里程碑用 `report-progress` 写进时间线；提交由会话里的 Agent 完成。
服务停止时交回在途租约（不阻塞）；重启后按本地状态接着看护仍有效的租约。

Git 隔离由 Autopilot 本机驱动器负责：按仓库和任务尝试生成确定的分支与托管路径，先通过 `git worktree`
创建或核验，再把**准确工作区路径**交给执行引擎。执行引擎的 bundle 会话不接收 Git 元数据。已有分支若在托管目录外签出，
或目标路径存在但未被 Git 登记，自动驾驶拒绝接管且不覆盖；重开会话复用同一个 worktree，以保留可审查的未提交修改。
正式安装器替换 `current` 后，若发现原有用户服务正在运行，会通过 `service install` 重新加载并显式重启；systemd 安装本身也总是
执行 `daemon-reload → enable → restart`，避免命令显示升级成功而后台仍运行旧机器码。

### 5.3 Agent 与可用性

| Agent | Omnigent 适配 | 完全放权 |
|---|---|---|
| Claude Code | `claude-native` | `permission_mode: bypassPermissions`（否则 `auto`） |
| Codex | `codex`（本机已登录的 Codex，headless wrapper） | `yolo: true`（否则 `false`） |
| Cursor | `cursor-native` | `yolo` |
| Kimi | `kimi-native` | `yolo`（上游默认关） |
| Antigravity | `antigravity-native` | `permission_mode: bypassPermissions` |
| OpenCode、Qwen Code、Kiro、Goose、Pi | `<名>-native` | 无开关，按该 Agent 自己的配置 |
| GitHub Copilot | `copilot`（SDK） | 无开关；`oc-autopilot agents --enable copilot` 时安装 `github-copilot-sdk` |

可用性读 `GET /v1/hosts` 的 `configured_harnesses`（就绪 / binary-missing / needs-auth / version-too-low），
不自己探测命令行。`oc-autopilot agents` 显示每个 Agent 的状态与是否允许。

### 5.4 Omnigent 引擎

| 动作 | 接口（0.14.0 实测） |
|---|---|
| 就绪 | 读 `<数据目录>/local_server.pid`，`GET /health`；不可用时运行同一环境里的 `omnigent start --non-interactive`（`OMNIGENT_DATA_DIR=~/.local/state/oc-autopilot/omnigent`）。绑回环时上游自动单用户免登录 |
| 开 | `POST /v1/sessions`（multipart）：`metadata` = `{host_id, host_type, workspace, title, labels, git?}`；`bundle` = 只含 `config.yaml` 的 tar.gz（适配 + 放权开关 + `tools.oc` 指向 OC `/mcp` 并带本机凭据）；返回 `session_id`；再发第一条消息 |
| 续 / 停 | `POST /v1/sessions/{id}/events`：`message` / `stop_session` |
| 查 | `GET /v1/sessions/{id}`；失败时读最后几条 items，把 Agent 的最后一句话写进理由 |

内置 Agent 只读，不能挂 MCP（实测「Built-in agents are read-only」），所以用会话专属包。

Codex 的 resident 路径刻意不用 `codex-native`：Omnigent 0.14 的 native terminal forwarder
不会把会话包中的 `tools.oc` 暴露给 Codex，只会继承用户全局 MCP；`codex` wrapper 使用同一份
本机 Codex 登录，并能正确注入会话专属 OC MCP。该选择已经用真实中心 OC 的
`contexture_discover` 调用验收。Autopilot 同时固定本版本实测可用的 Codex 模型基线，避免驻留任务
被开发者交互式会话中临时选择的模型拖垮。

### 5.5 精简构建（`autopilot/omnigent/`）

| 内容 | 文件 |
|---|---|
| 上游、锁定提交、构建与运行环境 | `upstream.json` |
| 补丁：Pillow、tiktoken、keyring 改为可选导入 | `patches/0001-oc-autopilot-slim.patch` |
| 补丁：把 CPython-only Unicode 名称改成 Cython 等价写法 | `patches/0002-native-cython-unicode.patch` |
| 最小依赖（67 个包，带哈希，跨平台） | `requirements.in` / `requirements.lock` |
| Web 前端 | 构建时 `OMNIGENT_SKIP_WEB_UI=true` |

### 5.6 安全

- 本地名单只在本机；OC 无法让执行器去别的目录。
- 凭据文件 0600；只发往配置的 OC 与本机回环的 Omnigent；不走代理、不跟随重定向。
- 安装码 1 小时、一次性，注册时先吊销再签发；页面只接受 `oc_bootstrap_` 格式拼进命令。
- 会话专属包里带本机凭据，存在本机 Omnigent 数据目录；Omnigent 列出时打码。
- 无人可答的权限确认计入卡住时限，超时按卡住处理。

## 6. 打包与发布

- `autopilot/packaging/build.py` 只生成受控构建的四个内部 wheel 输入，不再生成用户包；默认调用不会产出旧源码包。
- `deployment/official/autopilot_bundle.py` 为每个平台安装固定 CPython 与哈希锁依赖，把 `oc_autopilot`、Omnigent 及 SDK 的
  Python 模块统一交给原生保护器。Autopilot 私有层和本地修改的上游模块必须 100% native；Pydantic 兼容模块与 Alembic
  迁移使用有上限、收据可见的 sourceless `.pyc`。包内不含产品 `.py/.pyi`、C/C++ 中间源码、对象、wheel、源码压缩包或 source map。
- `deployment/official/autopilot_release.py` 生成 `oc-autopilot-<版本>-<平台>.tar.xz` 的签名矩阵与安装器。安装器内置公钥，校验
  Ed25519 清单、完整文件大小/SHA-256、机器码收据和源码泄漏，再原子切换 `current`；不调用系统 Python 或包仓库。
- 当前平台矩阵只有完成过机器码与真机验收的 Linux x86_64/arm64。macOS/Windows 不以源码 wheel 兜底。
- 官网 `/autopilot/*` 在首个保护包通过前全部 404；内测码只是访问控制，不是源码保护。

## 7. 测试

| 层 | 内容 | 位置 |
|---|---|---|
| OC | 任务字段、机器/Agent/槽位领取、`check-lease`、机器视图与移除 | `oc_app/tests/check_work_autopilot.py` |
| OC 账户 | 安装码签发、误用拒绝、一次性、换得本机凭据（真 OC App 进程） | `oc_app/tests/check_account_http_session.py` |
| 执行器单元 | 驱动状态机、Agent 选择、定时、配置、两种连接、Omnigent 引擎（multipart、Agent 包、各家放权、可用性） | `autopilot/tests/` |
| 端到端 | 真 OC App 的 MCP + 驱动器 + 假会话 | `autopilot/tests/test_e2e_real_oc.py` |
| 真实链路 | 进程内 OC + 安装好的精简 Omnigent + 真实 Agent | `autopilot/tests/real_chain.py` |
| 前端 | 字段、校验、安装命令拼装（服务器生成的合同作夹具）、迁移清单 | `frontend/workspace/tests/views/autopilot.test.mjs` 等 |

## 8. 不做与以后

- 跨机器现场工作台（创始人不需要）；Windows 原生包；收费；把手头已开的会话交给自动驾驶；自动升级。
