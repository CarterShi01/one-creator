# OC 小精灵：详细设计

> 状态：已接受，2026-11-10 与创始人逐轮讨论定稿。决策见
> [ADR 0155](../adr/0155-oc-sprite-unattended-runner-on-agent-machines.md)；前置是
> [ADR 0154](../adr/0154-agents-pull-work-under-a-lease-and-omnigent-exits.md) 的领任务合同。
> 实施顺序见[实施计划](oc-sprite-implementation-plan.md)，测试机清单见[交接](oc-sprite-handoff.md)。
> Omnigent 的接口事实来自删除前 tag `pre-omnigent-prefect-removal-2026-11-10` 的 provider 代码与
> 上游锁定版本 `fc89a3ba`（0.14.0）的源码。

---

## 0. 结论

- **小精灵 = 领租约的特殊 Agent + 本机的 Omnigent。** 对 OC，它只说租约那几句话；对本机，它经 Omnigent
  开、续、停、查 Claude Code / Codex 的会话。
- **OC 中心不装 Omnigent，OC 客户端也不装。** Omnigent server 与 Host 都在小精灵里，只监听 127.0.0.1。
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
│   Omnigent server（单用户，SQLite）     │
│        │                              │
│   Omnigent Host ─→ claude / codex 会话 │──MCP（同一张 hand 凭据，按会话注入）──→ work/claim、执行角色
└─────────────────────────────────────┘
```

- 机器之间互不知道，都只认 OC。
- 会话数据（对话、终端）留在本机 Omnigent 里，不上传。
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
~/.local/share/oc-sprite/                程序与 Omnigent 环境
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

### 5.5 Omnigent 引擎

| 动作 | Omnigent 接口 |
|---|---|
| 就绪 | 读本机 server 地址（`omnigent` 的 pidfile / 配置），`GET /health`；不可用时执行 `omnigent start --non-interactive`（本机 server + 注册本机 Host，绑回环，单用户免登录） |
| 选 Agent | `GET /v1/agents` 按名字取 `claude-native-ui` / `codex-native-ui` |
| 选 Host | `GET /v1/hosts` 取本机在线的那台 |
| 开 | `POST /v1/sessions {agent_id, host_id, workspace, title, labels, git?}` → `POST /v1/sessions/{id}/agent/mcp-servers {name:"oc", transport:"http", url, headers}` → `POST /v1/sessions/{id}/events {type:"message", …}` |
| 续 | `POST /v1/sessions/{id}/events {type:"message"}` |
| 停 | `POST /v1/sessions/{id}/events {type:"stop_session"}` |
| 查 | `GET /v1/sessions/{id}`：`status`（launching / running / waiting / idle / failed）、`updated_at`、`pending_elicitations` |

标签固定带 `oc.sprite=1`、`oc.lease=<lease_id>`，重启后可按标签找回会话。

### 5.6 安全

- 本地名单（项目 → 文件夹）只在本机配置里；OC 无法让小精灵去别的目录。
- 凭据文件 0600；凭据只发往配置里的 OC 地址与本机回环的 Omnigent；不走代理、不跟随重定向。
- Omnigent 只绑 127.0.0.1；绑到其他地址时上游会强制登录，小精灵不这样做。
- 会话的权限确认在无人值守下无人可答：`waiting_input` 计入卡住时限，超时按卡住处理并写进时间线。

## 6. 打包与发布

- 小精灵本体是纯标准库 Python（3.10+），不依赖 OC 的任何模块。
- 安装脚本 `sprite/install.sh`：建 `~/.local/share/oc-sprite`，用 `uv tool install`（没有 uv 时用 pip 建 venv）
  安装锁定版本的 Omnigent（`sprite/omnigent.lock.json` 记录上游提交与补丁），再放置 `oc-sprite` 命令。
- 构建脚本 `sprite/packaging/build.py` 产出 `oc-sprite-<版本>.tar.gz`（本体 + 安装脚本 + 锁文件）。
- 发布由官方站的下载通道承担（`/sprite/install.sh` 与压缩包），属于测试部署机与官方站运维的事。

## 7. 测试

| 层 | 内容 | 位置 |
|---|---|---|
| OC 单元 | 字段写入与投影、过滤、槽位、`check-lease`、机器聚合、接入码种类 | `oc_app/tests/check_work_sprite.py` 等 |
| 小精灵单元 | 配置、驱动状态机（假 OC + 假引擎）、定时、Omnigent 引擎（假 HTTP） | `sprite/tests/` |
| 端到端（开发机可跑） | 真 OC App 的 MCP over HTTP + 小精灵驱动器 + 假引擎：领、多轮、问人、叫停、卡住重开、提交 | `sprite/tests/test_e2e_real_oc.py` |
| 真机（测试部署机） | 真 Omnigent + 真 Claude Code / Codex，见交接 | `docs/briefs/oc-sprite-handoff.md` |

## 8. 不做与以后

- 跨机器的现场工作台、手机看终端。
- 把用户手头已开的会话交给小精灵（Omnigent 有 `import`，第二版再接）。
- Windows。
- 收费、源码保护。
