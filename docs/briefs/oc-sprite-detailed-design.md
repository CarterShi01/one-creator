# OC 小精灵：详细设计

> 状态：已接受，2026-11-10 与创始人逐轮讨论定稿。决策见
> [ADR 0155](../adr/0155-oc-sprite-unattended-runner-on-agent-machines.md)；前置是
> [ADR 0154](../adr/0154-agents-pull-work-under-a-lease-and-omnigent-exits.md) 的领任务合同。
> 实施顺序见[实施计划](oc-sprite-implementation-plan.md)，测试机清单见[交接](oc-sprite-handoff.md)。
> Omnigent 的接口事实来自删除前 tag `pre-omnigent-prefect-removal-2026-11-10` 的 provider 代码与
> 上游锁定版本 `fc89a3ba`（0.14.0）的源码。

---

## 0. 结论

- **小精灵 = 领租约的特殊 Agent + 本机的精简版 Omnigent。** 对 OC，它只说租约那几句话；对本机，它经 Omnigent
  的 server 与 Host 开、续、停、查 Claude Code / Codex 的会话。不自己重写执行器。
- **精简是改 Omnigent 的源码与依赖，不是换掉它。** 锁定上游提交 + 精简补丁 + 最小依赖锁：保留 server 与 Host，
  去掉 Web 前端、第二份 Claude Code、SDK 类适配等用不上的部分。安装后 125 MB（原版不含前端 494 MB）。
  OC 中心与 OC 客户端都不装 Omnigent。
- **每台机器各自管理，机器之间只通过 OC 协调。** 不设中心 Omnigent server，也不做跨机器统一查看会话的界面
  （创始人 2026-11-10 确认不需要）。
- **租约是唯一权威。** 会话、轮次、重试都是小精灵的内部细节；OC 只看到租约状态与时间线。
- **普通用户不知道它。** 只有在 Work 里选了「无人值守」、又没有可用机器时，才出现安装指引。
- **正向接入不改。** 小精灵自己的会话由它注入 OC 连接，与用户在这台机器上是否接入过 OC 无关。

## 1. 命名

| 场合 | 用词 |
|---|---|
| 产品名 | OC 小精灵；英文 OC Sprite |
| 命令 | `oc-sprite` |
| 界面上描述它带来的能力 | 无人值守 |
| 接入码种类、执行者取值 | `sprite` |
| 唤醒级别 | `resident`（常驻），界面显示「随叫随到 · 无人值守」 |

不用 Host、Runner、Daemon，也不与 Hand、Agent 撞名。

## 2. 用户流程

### 2.1 什么时候遇到它

平时用 OC 的人看不到「小精灵」。入口只有一个：Work 里新建任务时选推进方式。

| 推进方式 | 存储 | 谁来做 |
|---|---|---|
| 我来推进 | `execution_mode=manual` | 人 |
| 让 Agent 自动执行 | `execution_mode=automatic`，`runner=agent` | 来领任务的 Agent（0154） |
| 无人值守 | `execution_mode=automatic`，`runner=sprite`，可选 `machine` | 某台机器上的小精灵 |

选「无人值守」且还没有在线的小精灵时，表单下方出现安装指引：两条命令，OC 已填好自己的地址。

### 2.2 安装与连接（在跑 Codex / Claude Code 的机器上）

```text
curl -fsSL <官方站>/sprite/install.sh | sh      # 装到 ~/.local/share/oc-sprite，命令放 ~/.local/bin
oc-sprite connect https://my-oc.example.com     # 连中心 OC
```

`connect` 依次完成：

1. **接入码**：向 OC 申请种类为 `sprite` 的接入码，终端打印确认地址与码；人在任意设备的 OC 里确认，
   把页面给出的授权码贴回终端（与 `oc enroll` 同一套 PKCE 流程）。
2. **换凭据**：用授权码换得这台机器的 client 凭据，再为每种要驱动的 Agent 各签一张 hand 凭据
   （标签 `<机器>-sprite-<agent>`）。凭据存 `~/.config/oc-sprite/credentials/`，权限 0600。
3. **检测本地 Agent**：查 `claude`、`codex` 是否在 PATH 上，报给 OC；用户不用配。
4. **选文件夹**：`oc-sprite project add <项目> <文件夹>`。只为映射过的项目领任务。
5. **装后台服务**：Linux 写用户级 systemd 单元并启用；macOS 写 launchd plist；也可前台 `oc-sprite run`。
6. **实测**：小精灵登记为 `resident` 级并立刻领一次，OC 的「叫一声」由它几秒内应答；机器出现在 Work 的
   机器列表里，状态「随叫随到 · 无人值守」。

### 2.3 日常

| 场景 | 发生什么 |
|---|---|
| 派活 | 在 OC 任意设备新建「无人值守」任务。小精灵几秒内领走，开会话开工；一轮结束自动续下一轮，直到提交通过验收 |
| 需要人 | Agent 用 ask-human 提问；人在 OC 或手机通知里回答；小精灵把会话叫醒继续 |
| 叫停 | OC 里点停止。租约立即撤销，小精灵下一次问指令（默认 5 秒）就停掉会话 |
| 改方向 | OC 里「改方向」。小精灵把新方向作为一条消息发进会话 |
| 卡住 | 会话超过「卡住时限」没有动静，或进程失败：小精灵停掉它、开新会话重来；超过重试次数就把任务交回并阻塞，通知人 |
| 机器关机 | 机器列表显示离线；它持有的租约到期后任务回到待领 |
| 定时 | 本机配置的定时到点后，小精灵在对应项目里建一张无人值守任务并自己领走；定时清单显示在 OC 的项目「自动化」页 |

### 2.4 装与不装的区别

| | 不装 | 装了 |
|---|---|---|
| 没开会话时 | 等心跳或等人提醒 | 自动开工 |
| 一轮做完 | 停下 | 自动续到验收通过 |
| 卡住 | 租约过期后才知道 | 发现并换新会话重试 |
| 叫停 | Agent 下次调用时生效 | 几秒内生效 |
| 同时做几件 | 每个 Agent 一件 | 每台机器 N 个并发槽 |

## 3. 架构

```text
跑 Codex 的机器（每台各一套）                         中心 OC（本机或私有云）
┌─────────────────────────────────────┐
│ oc-sprite（驱动器，纯标准库 Python）    │  MCP work/claim（hand 凭据）
│   ├─ 配置：项目→文件夹、并发、轮次…      ├──────────→  租约 / 时间线 / 机器在线记录
│   ├─ 每个并发槽一个驱动循环            │
│   └─ 引擎接口：开 / 续 / 停 / 查        │
│        │ HTTP 127.0.0.1               │
│   精简版 Omnigent server（单用户，SQLite）│
│        │                              │
│   Omnigent Host ─→ claude / codex 会话 │──MCP（同一张 hand 凭据，只挂在这个会话上）──→ work/claim、执行角色
└─────────────────────────────────────┘
```

- 机器之间互不知道，都只认 OC。
- 会话数据（对话、终端）留在本机的 Omnigent 里（`~/.local/state/oc-sprite/omnigent/`），不上传。
- 每台机器各有一个只供本机用的 Omnigent。它们互不知道，不是会话权威，只是各自的执行引擎；
  这是有意的：OC 是共享上下文空间，执行与循环都留在 Agent 那一侧。
- OC 中心的进程集合不变（`oc-app`，私有云加 `edge`）。

## 4. OC 侧改动

全部是追加；已有调用者行为不变。

### 4.1 任务字段

| 层 | 改动 |
|---|---|
| 存储 | 任务元数据新增 `oc_runner`（`""`/`sprite`）与 `oc_machine`（`machine://…` 或空） |
| 投影 | `execution.runner`（`agent`/`sprite`）、`execution.machine`（字符串或 `null`） |
| 写入 | `create_task` / `update_task` 新增 `runner`、`machine`；`runner=sprite` 只允许与 `automatic` 同时出现；改成手动时两者清空 |
| MCP | `work` 角色的 `create-task`、`update-task` 增加同名参数 |
| 前端 | `TaskExecution` 类型、建任务表单与客户端校验 |

### 4.2 租约

| 项 | 改动 |
|---|---|
| 唤醒级别 | `WAKE_LEVELS` 最前面加 `resident`；属于推送级，实测响应 120 秒内即「随叫随到」 |
| `register-agent` | 新增可选 `machine`、`machine_label`、`capacity`、`version`、`schedules`，写进在线记录 |
| `next-task` | 新增可选 `machine`、`slot`。带 `machine` 的调用者只拿 `runner=sprite` 且机器为空或相同的任务；不带的调用者跳过 `runner=sprite` 的任务（原因「在指定机器上无人值守」） |
| 持有者 | 带 `machine` 时，持有者记录 `machine`、`machine_label`、`slot`；持有者键加入 `slot`，一台机器 N 个槽各持一份 |
| `check-lease` | 新工具：凭令牌读状态、指令、未送达的回答；租约活动时顺延到期；**不写时间线**。驱动器几秒调一次 |
| `dispatch-status` | 新增 `machines`：由 `resident` 级在线记录按机器聚合，含在线与否、能驱动的 Agent、并发、正在做的租约、定时清单 |

`check-lease` 返回：

```json
{"ok": true, "state": "active", "lease_id": "wl_…", "expires_at": "…",
 "control": {"desired": "continue", "note": "", "pause_reason": "", "revision": 0},
 "answer_pending": false, "task_status": "running"}
```

租约已结束时与其他工具一致返回 `{"ok": false, "ended": true, "state": …}`。

### 4.3 接入

- 接入码种类加 `sprite`；确认页显示「OC 小精灵」。
- `/api/setup` 新增 `sprite` 段：安装命令（`<官方站>/sprite/install.sh`，取自 `OC_OFFICIAL_HOME_ORIGIN`）、
  连接命令（本 OC 的地址）、说明。Work 的安装指引读这一段。

### 4.4 界面（Work 模块）

| 位置 | 基础版 | 有小精灵后追加 |
|---|---|---|
| 建任务 · 推进方式 | 我来推进、让 Agent 自动执行 | 无人值守；可选机器（默认任意在线机器） |
| 无可用机器时 | — | 表单内安装指引：两条命令 + 「复制」 |
| 任务详情 · 租约 | 谁领了、进展、问答、控制 | 持有者显示机器与槽位；进展里有「第 N 轮」「重试」等由小精灵写的条目 |
| 停止 | 下次调用时生效 | 几秒内生效（文案按持有者是否为小精灵区分） |
| Agent · 任务派发 | 派发总览 | 「机器」区：每台机器在线状态、Agent、并发占用、在做的任务 |
| 项目 · 自动化 | 登记 Agent 那边的自动化 | 「机器上的定时」：各机器报来的定时清单，只读 |

## 5. 小精灵内部

### 5.1 目录与配置

```text
~/.config/oc-sprite/config.json          配置（0600）
~/.config/oc-sprite/credentials/         client 与各 Agent 的 hand 凭据（0600）
~/.local/state/oc-sprite/                运行状态：在途租约、定时上次触发时间、日志
~/.local/share/oc-sprite/                程序本体（纯标准库 Python）
```

配置字段：

| 字段 | 默认 | 含义 |
|---|---|---|
| `oc_url` | — | 中心 OC 地址 |
| `machine_ref` / `machine_label` | 由主机名生成 | 本机身份 |
| `agents` | 检测到的 | 允许驱动的 Agent（`claude`、`codex`） |
| `projects` | `{}` | 项目 → 本机文件夹；**只为这里的项目领任务** |
| `concurrency` | 1 | 并发槽数（1–8） |
| `max_rounds` | 8 | 一份租约最多发动几轮 |
| `stall_minutes` | 20 | 会话多久没动静算卡住 |
| `max_restarts` | 2 | 卡住或失败后最多重开几次会话 |
| `poll_seconds` | 5 | 问指令的间隔 |
| `worktrees` | `auto` | 并发 > 1 且文件夹是 git 仓库时，每份租约开独立 worktree |
| `schedules` | `[]` | 定时：`{id, project, title, description, agent, every_minutes 或 daily_at}` |

### 5.2 驱动循环（每个槽一个）

```text
空闲 ──next-task(有任务)──→ 开会话(第1轮) ──→ 看护 ──┬─ 会话空闲且租约仍活动 → 发「继续」(第 n+1 轮)
  ↑                                              ├─ 租约等人回答 → 等；回答到达 → 发「有回答」
  │                                              ├─ 指令 pause → 不再发新一轮
  │                                              ├─ 指令 steer（版本变化）→ 把方向发进会话
  │                                              ├─ 卡住/失败 → 停会话，重开（≤ max_restarts）
  │                                              ├─ 轮次或重开用尽 → release-task(blocked) 
  └──────────────── 租约结束（提交、叫停、过期）→ 停会话 ←┘
```

- 每 `poll_seconds` 调一次 `check-lease`；它顺延租约，所以会话自己忘了汇报也不会过期。
- 里程碑（开工、第 N 轮、重开、轮次用尽、本机停止）用 `report-progress` 写一句，进入时间线。
- 提交由会话里的 Agent 完成（它持有同一份令牌，经执行角色发布证据后 `submit-task`），小精灵不代交。
- 小精灵停止（服务停、关机前）时，对在途租约 `release-task`（不阻塞），任务回到待领。
- 进程意外退出后重启：读本地状态里的在途租约，`check-lease` 仍活动的接着看护（会话还在就续上），
  已结束的清理掉。

### 5.3 给会话的第一条消息

固定模板，包含：任务标题与描述、上游交接（`inherited`）、租约令牌、OC 返回的 `instructions` 原文，以及
无人值守的补充规则：「你在无人值守模式下运行；不要等人在终端里回答；需要人决定时用 ask-human；每轮结束前
汇报进展；完成后发布证据并 submit-task；无法继续时 release-task」。后续轮次的「继续」消息只提醒检查状态与收尾。

### 5.4 引擎接口

```python
class Engine(Protocol):
    def ensure_ready(self) -> None: ...                  # 本机引擎可用（必要时启动）
    def open(self, spec: SessionSpec) -> str: ...        # 开会话并发第一条消息，返回会话引用
    def send(self, ref: str, text: str) -> None: ...     # 续：发一条消息
    def stop(self, ref: str) -> None: ...                # 停
    def state(self, ref: str) -> SessionState: ...       # 查：running / idle / waiting_input / failed / gone，及最近活动时间
```

`SessionSpec`：Agent 种类、工作目录、标题、标签、首条消息、OC MCP 地址与凭据、可选 worktree 分支名。

### 5.5 引擎：精简版 Omnigent

| 动作 | Omnigent 接口（锁定版本 0.14.0 上实测） |
|---|---|
| 就绪 | 读 `<数据目录>/local_server.pid` 取端口，`GET /health`；不可用时执行 `omnigent start --non-interactive`，带 `OMNIGENT_DATA_DIR=~/.local/state/oc-sprite/omnigent`、`OMNIGENT_SEED_NATIVE_AGENTS=claude,codex`。上游绑回环时自动单用户免登录 |
| 选 Host | `GET /v1/hosts` 取在线的本机 Host |
| 开 | `POST /v1/sessions`（`multipart/form-data`）：`metadata` = `{host_id, host_type: external, workspace, title, labels, git?}`；`bundle` = 只含 `config.yaml` 的 tar.gz，`executor.config` 为 `{harness: claude-native, permission_mode: auto}` 或 `{harness: codex-native, yolo: false}`，`tools.oc` 为指向 OC `/mcp` 的 MCP 并带 hand 凭据。返回 `session_id`。再 `POST /v1/sessions/{id}/events {type: message}` 发第一条消息 |
| 续 | `POST /v1/sessions/{id}/events {type: message}` |
| 停 | `POST /v1/sessions/{id}/events {type: stop_session}` |
| 查 | `GET /v1/sessions/{id}`：`status`（running / idle / failed …）、`updated_at`、待确认数；失败时读最后几条 items，把 Agent 的最后一句话写进交回理由 |

为什么用会话专属 Agent 包：上游的内置 Agent 只读，不能给它挂 MCP（实测返回「Built-in agents are read-only」）；
会话专属包让 OC 的连接只属于这一个会话。

`full_access`（默认 false）：false 时 Claude Code 用 `auto` 权限模式、Codex 遇到风险命令会等确认（无人可答时按卡住处理）；
true 时 Claude Code 用 `bypassPermissions`、Codex `yolo`，只建议在专用虚拟机或容器里用。

标签固定带 `oc.sprite=1`、`oc.lease=<lease_id>`，可按标签找回会话。

### 5.6 精简构建（`sprite/omnigent/`）

| 内容 | 文件 |
|---|---|
| 上游与锁定提交 `fc89a3ba`（0.14.0，Apache-2.0）、构建与运行环境变量 | `upstream.json` |
| 补丁：Pillow、tiktoken、keyring 改为可选导入（品牌图片校验关闭、token 粗估、只用 0600 文件存密钥）；内置原生 Agent 按 `OMNIGENT_SEED_NATIVE_AGENTS` 只注册 Claude Code 与 Codex | `patches/0001-oc-sprite-slim.patch` |
| 最小依赖（67 个包，带哈希，跨平台）：去掉 claude-agent-sdk（自带一份 327 MB 的 Claude Code）、openai、openai-agents、tiktoken、pillow、keyring 与 uvicorn 的可选加速包 | `requirements.in` / `requirements.lock` |
| Web 前端 | 构建时 `OMNIGENT_SKIP_WEB_UI=true`，不打包 |

开发机实测：精简版能 `omnigent start` 起本机 server 与 Host；建会话、挂 OC 的 MCP、发消息、查状态、停止、按标签找回都按预期；
真实 Claude Code 在会话里收到消息（未登录所以回复 Not logged in），小精灵据此重开一次后交回并写明原因。

### 5.7 安全

- 本地名单（项目 → 文件夹）只在本机配置里；OC 无法让小精灵去别的目录。
- 凭据文件 0600；凭据只发往配置里的 OC 地址与本机回环的 Omnigent；不走代理、不跟随重定向。
- 会话专属 Agent 包里带 hand 凭据，存在本机 Omnigent 的数据目录里（只本机可读）；Omnigent 列出时会打码。
- Omnigent 只绑 127.0.0.1；绑到其他地址时上游会强制登录，小精灵不这样做。
- 会话的权限确认在无人值守下无人可答：`waiting_input` 计入卡住时限，超时按卡住处理并写进时间线。

## 6. 打包与发布

- 小精灵本体是纯标准库 Python，不依赖 OC 的任何模块；与精简版 Omnigent 同装一个 Python 3.12+ 环境。
- 构建脚本 `sprite/packaging/build.py`：取锁定提交、打补丁、构建 Omnigent 三个包与 oc-sprite 的 wheel，打成
  `oc-sprite-<版本>.tar.gz`（开发机实测 5.8 MB），并写 `SHA256SUMS`、`LATEST`、`install.sh`。
- 安装脚本 `sprite/install.sh`：读 `LATEST`、下载、校验 sha256，在 `~/.local/share/oc-sprite/venv-<版本>` 建环境，按
  哈希锁装依赖，`current` 链接指向新版本，自检通过后才删旧版本；命令放 `~/.local/bin/oc-sprite`。开发机实测安装后 125 MB。
- 后台服务通过 `current` 链接启动，升级不需要重装服务。
- 发布由官方站的下载通道承担（`/sprite/install.sh` 与压缩包），属于测试部署机与官方站运维的事。

## 7. 测试

| 层 | 内容 | 位置 |
|---|---|---|
| OC 单元 | 字段写入与投影、过滤、槽位、`check-lease`、机器聚合、接入码种类 | `oc_app/tests/check_work_sprite.py` 等 |
| 小精灵单元 | 配置、驱动状态机（假 OC + 假引擎）、定时、接入、Omnigent 引擎（假 HTTP，校验 multipart 与 Agent 包） | `sprite/tests/` |
| 端到端（开发机可跑） | 真 OC App 的 MCP over HTTP + 小精灵驱动器 + 假引擎：领、多轮、问人、叫停、卡住重开、提交 | `sprite/tests/test_e2e_real_oc.py` |
| 真实链路（开发机已跑） | 进程内 OC + 真精简版 Omnigent + 真 Claude Code（未登录，验证到交回） | `sprite/tests/real_chain.py --fixture` |
| 真机（测试部署机） | 已登录的 Claude Code / Codex 跑到完成、五种故障、安装与发布，见交接 | `docs/briefs/oc-sprite-handoff.md` |

## 8. 不做与以后

- 跨机器的现场工作台、手机看终端（创始人不需要；以后若要，可让各机器的 Omnigent Host 连到用户自己选的
  一个 Omnigent server，仍不进 OC）。
- 把用户手头已开的会话交给小精灵（Omnigent 有 `import`，第二版再接）。
- Windows。
- 收费、源码保护。
