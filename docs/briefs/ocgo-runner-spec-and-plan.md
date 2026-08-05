# `oc run` —— 手侧 pull runner:规格与实施计划

> **状态:** ready-for-implementation(权威决策见 [ADR 0092](../adr/0092-ocgo-pull-runner-first-party-cli-declarative-escalation.md))
>
> **写给谁:** 接力实现的 agent。本文假定你已读过 ADR 0092;**判据在那边,机械在这边**。
>
> **本计划包含:** `oc run` 子命令、最小 MCP 客户端、CLI driver 与事件翻译、autonomy → 权限编译、
> 配置与默认关、装机集成、runlog、额度闸、六道 W 步与各自验收。
>
> **本计划不包含:** ① 沙箱(ADR 0092 §9.1 明确不做)② ACP driver(§3.2 保留插槽,本轮不实现)
> ③ 新的 slash 命令 ④ 任何第二套任务状态。
>
> ⚠️ **动手前先做一件事:** 以厂商**当日**文档重新核实一次计费/合规(ADR 0092 §3.1 的三行时间线),
> 把核实日期写进你的提交信息。这个领域 2026 年内已变更两次,其中一次是宣布后当天撤回。
> **在核实完成之前,不要跑任何会消耗订阅额度的测试。**

---

## 0. 一页纸

```
                     ┌──────────────── 核心机 ────────────────┐
                     │  Hermes Kanban  ←  brain-mcp work_*    │
                     └───────────────────▲───────────────────┘
                                         │ MCP over HTTP
                                         │ Authorization: Bearer <admission token>
┌────────────────────────────────────────┼────────────────────────────────────┐
│ 用户自己的机器                          │                                    │
│                                                                             │
│   oc run  ──①work_next──▶ 拿卡+run_id+board                                 │
│      │    ──②work_context──▶ 上下文                                          │
│      │                                                                       │
│      ├─③ spawn(ephemeral) ──▶ claude -p --output-format stream-json          │
│      │                        codex exec --json                              │
│      │         ◀── JSONL 事件流 ──┘                                          │
│      │              ├─ 全量 → runlog(本机落盘)                              │
│      │              └─ 筛过 → work_report                                    │
│      │                                                                       │
│      ├─④ work_alive 轮询 → false 则 SIGTERM 子进程                           │
│      └─⑤ 终止 → work_signal(done, result, summary) / (blocked, reason)       │
└─────────────────────────────────────────────────────────────────────────────┘
```

**一卡一进程,干完即退。永不常驻模型会话。**

---

## 1. 落点(文件与目录)

| 路径 | 是什么 | 新/改 |
|---|---|---|
| `team/materialize/client/oc` | 既有 shell 客户端;加 `cmd_run` 动词,**只做薄转发** | 改 |
| `team/materialize/client/runner/oc_runner.py` | runner 主体(循环 / 驱动 / 事件翻译) | 新 |
| `team/materialize/client/runner/mcp_client.py` | 最小 MCP over HTTP 客户端(stdlib only) | 新 |
| `team/materialize/client/runner/drivers/cli.py` | 第一方 CLI driver(claude / codex) | 新 |
| `team/materialize/client/runner/autonomy.py` | autonomy 档位 → 权限参数的编译表 | 新 |
| `team/materialize/client/runner/service/` | systemd user unit + Windows 计划任务模板 | 新 |
| `team/materialize/compile/*/apply.sh` | bundle 落地时把 `runner/` 铺到 `~/.oc/runner/` | 改 |
| `workitem/core/workitem.schema.json` | `autonomy` 枚举扩展(见 §4.1) | 改 |
| `brain-mcp/tests/selftest_runner.py` | 循环/编译/翻译的离线契约测试 | 新 |

**不新增顶级目录**(ADR 0058:根一级目录已收敛,「永不再有 scripts 筐」)。
runner 住在既有的 `team/materialize/client/` 下 —— 它本来就是「手侧客户端」的分发单元。

> ⚠️ `oc` 是 208 行 POSIX shell,**不要把 runner 逻辑写进去**。`cmd_run` 只做一件事:
> `exec python3 ~/.oc/runner/oc_runner.py "$@"`。JSON 解析、HTTP、进程管理全在 Python 侧。
> `_check_pydeps` 已经要求 python3 + pyyaml,不新增依赖。

---

## 2. 配置(默认关)

`~/.oc/runner.yaml` —— **用 YAML 不用 TOML**:`oc` 已硬依赖 pyyaml,而 `tomllib` 要 py3.11+。

```yaml
enabled: false            # ★ 默认 false。这一项归**这台机器的主人**
projects: []              # 空 = 不领任何项目;显式列 slug 才领
engine: auto              # auto = 从 admission token 的 engine 字段读;可覆盖 cc | codex
driver: cli               # cli(唯一实现) | acp(插槽,未实现 → 拒起并说明)
poll:
  idle_seconds: 30        # 空队列时的基础间隔
  max_backoff_seconds: 300
concurrency: 1            # 同时最多几张卡。>1 时每张卡仍是独立进程
limits:
  weekly_session_minutes: 600   # 额度闸;超了自停 + 上浮到收件箱
runlog:
  dir: ~/.oc/runlogs
  keep_days: 30
  push: false             # 默认不回传(数据驻留,ADR 0091 §6.3);按需用 oc run logs --push
```

**`enabled: false` 时 `oc run start` 必须明确报「本机 runner 未启用,改 `~/.oc/runner.yaml`」
并以 0 退出** —— 不是静默不动。静默会让人以为装坏了。

### 2.1 两道合取

| 层 | 落点 | 谁改 | 默认 |
|---|---|---|---|
| 装 | 随 bundle | repo 声明 | **无条件装** |
| 机器 | `~/.oc/runner.yaml` `enabled` | 机器主人 | **false** |
| 活 | WorkItem `autonomy` | 活的 owner | **mode-b** |

两道全为真才会自动执行。**不要做全局开关。**

---

## 3. 循环(`oc_runner.py`)

```python
def loop(cfg):
    assert_no_api_key()                    # §6.1 —— 硬断言,拒起
    while True:
        if over_budget(cfg): stop_and_escalate(); return
        cards = mcp.call("work_next", project=p)      # 逐个配置的 project
        if not cards["awaiting"]:
            sleep(backoff()); continue
        for card in cards["awaiting"][:cfg.concurrency]:
            run_one(card)                  # 独立子进程;失败不影响下一张
```

### 3.1 `run_one` 的九步

1. `work_context(task_id, board=card["board"])` —— **board 必须原样带回**(ADR 0087 一活一板)
2. 读这张卡所属 WorkItem 的 `autonomy`;**`mode-b` → 跳过这张卡**(不执行,继续下一张)
3. 准备工作区:`git worktree add` 一个 per-card 分支(§7.1);cwd 必须有 `.oc/project` 锚,没有则 `blocked`
4. `autonomy` 编译成权限参数(§4)
5. spawn driver 子进程,注入 `work_context` 的 `context` 字段作为首轮 prompt
6. 边读事件流边翻译(§5);全量写 runlog
7. 并行线程每 `min(30, …)` 秒 `work_alive(task_id, run_id, board=…)`;返回 `alive=False` → `SIGTERM` 子进程 → 收
8. 子进程终止:
   - 正常 + 有结构化输出 → `work_signal(done, result=…, summary=…)`
   - 非零退出 / 权限越界 / `turn.failed` → `work_signal(blocked, reason=…)`
   - driver 自己崩了(非 agent 原因) → `work_signal(failed, reason=…)`
9. 清理 worktree(保留分支,不删 —— 人要能去看它干了什么)

> **不要自己 complete/block 卡。** 手只 `work_signal`,bridge 做原生落地(ADR 0010)。
> runner 在这条纪律上与人手完全一致 —— 它就是一只手。

### 3.2 最小 MCP 客户端

brain-mcp 是 streamable HTTP MCP。手侧**不引入 `mcp` 包**,用 stdlib 写:

- `POST {OC_BRAIN}/mcp`,头:`Authorization: Bearer $OC_TOKEN`、
  `Accept: application/json, text/event-stream`、`Content-Type: application/json`
- JSON-RPC 2.0:`initialize` → `notifications/initialized` → `tools/call`
- 会话 id 从 `Mcp-Session-Id` 响应头取,后续请求带回
- **瞬断先重试一次再报错**(`work.md` F8 记过的实测:headless 会话偶发「工具已加载但调用不通」)

`OC_BRAIN` / `OC_TOKEN` 的解析**复用 `oc` 的既有优先级**(`OC_BRAIN` > 烙印 > `IP:PORT`),
由 `cmd_run` 以 env 传给 Python,**不在 Python 侧再写一份**。

---

## 4. autonomy → 权限编译(升级门)

### 4.1 枚举(复用 ADR 0048 的 Mode A/B 词汇,不造新词)

| 值 | 含义 | runner 行为 |
|---|---|---|
| `mode-b` **(默认)** | 人驱动 | **跳过**,不自动执行 |
| `mode-a-read` | 自闭环,只读 | 可自治,只给读工具 |
| `mode-a-edit` | 自闭环,可改本 worktree | 可自治,可写文件 + 白名单命令 |
| `mode-a-full` | 自闭环,放开 | 可自治,黑名单兜底 |

`workitem.schema.json` 的 `autonomy` 从二值扩成这四值;**仍是可选字段、非 identity**
(`workitem_store.IDENTITY_FIELDS` 是冻结集,不得加)。缺省按 `mode-b` 读。

### 4.2 编译表

| autonomy | `claude -p` | `codex exec` |
|---|---|---|
| `mode-a-read` | `--permission-mode dontAsk --tools "Read,Grep,Glob"` | `--sandbox read-only` |
| `mode-a-edit` | `--permission-mode acceptEdits --allowedTools "Read,Edit,Write,Grep,Glob,Bash(git *),Bash(npm test*),Bash(pytest*)"` | `--sandbox workspace-write` |
| `mode-a-full` | `--permission-mode bypassPermissions --disallowedTools "Bash(rm -rf *),Bash(sudo *),Bash(curl * | sh),Bash(git push *)"` | `--sandbox danger-full-access` |

**三档一律加:** `--max-turns`(防死循环)、`--append-system-prompt-file`(注入卡内收窄壳,
内容复用 `team/core/commands/work.md` A 段第 2 步那段,**不要重写第二份**)。

> **越界 = 运行中止,不是询问。** `claude -p` 撞到未授权动作时 run 直接终止;
> runner 把它翻成 `work_signal(blocked, reason="需要 <动作> 的授权")` → 收件箱。
> 这正是「升级条件必须是声明的」(ADR 0092 §5)。

### 4.3 交接必须是结构化的

两个 CLI 都支持强制结构化输出。**用它,不要指望 agent 自觉写 summary。**

- Claude:`--output-format json --json-schema '<schema>'` → `structured_output`
- Codex:`--output-schema <file>`

schema:

```json
{"type":"object","required":["result","handoff_summary"],
 "properties":{
   "result":{"type":"string","description":"一行交付结论,给人扫看板"},
   "handoff_summary":{"type":"string","description":"写给下游子卡:改了什么、关键决策与理由、留下的约束/坑、下一步从哪接"},
   "deviations":{"type":"array","items":{"type":"string"}}}}
```

→ `work_signal(done, result=result, summary=handoff_summary)`,`deviations` 逐条
`work_report(kind='discovery')`。

**这修掉一个存量静默失真**:`bridge.py:51` 的 `MISSING_HANDOFF` 占位符是为「外部手报了 done
却没回传交接」准备的。runner 走这条路时,交接由 schema **强制**,那个占位符不会再被触发。

---

## 5. 事件翻译表

| Claude Code 事件 | Codex 事件 | runner 动作 |
|---|---|---|
| `system/init` | `thread.started` | runlog 头。**`mcp_server_errors` / `plugin_errors` 非空 → 立即 `blocked`**(环境不对,别让它带病跑完再失败) |
| `assistant`(text) | `item.completed`(agent_message) | runlog |
| tool_use / tool_result | `item.*`(command_execution / file_change / mcp_tool_call) | runlog;**不逐条上报**(会淹掉看板) |
| `system/api_retry` | — | runlog;同一 run 内累计 ≥3 次 → `work_report(kind='status')` |
| 带 `parent_tool_use_id` 的消息 | — | runlog,按 id 归到子树(subagent 转录) |
| `result` | `turn.completed` | 取结构化输出 → `work_signal(done, …)` |
| — | `turn.failed` / `error` | `work_signal(failed, reason=…)` |
| 非零退出且无 `result` | 非零退出 | `work_signal(blocked, reason="…")` |

**判据:runlog 全量,看板只上「会改变人的判断」的那几条。** 这是两种分辨率
(CLAUDE.md 使命段)在这一层的落地 —— 别把 runlog 原样倒进看板。

---

## 6. 三条硬闸

### 6.1 `ANTHROPIC_API_KEY` 断言

```python
if os.environ.get("ANTHROPIC_API_KEY"):
    sys.exit("✗ 检测到 ANTHROPIC_API_KEY —— claude 会优先按 API 计费而不是走你的订阅。"
             "runner 拒绝启动。请 unset 后重试(ADR 0018 记过这个坑)。")
```

**必须是断言不是注释。** 记在文档里挡不住一台机器的环境变量。

### 6.2 额度闸

runner 自记每个 run 的墙钟时长,滚动 7 天累计;超过 `limits.weekly_session_minutes` →
停止领新卡 + `work_report(kind='status')` 上浮 + 本地 `oc run status` 显示原因。

**不要去解析厂商的用量端点** —— 那是会变的私有面。本地墙钟够用,且它衡量的正是
「周活跃算力」那个口径。

### 6.3 归属

不需要写代码:runner 用的就是这台手的 admission token,token 自签发起带 principal。
**但要在 `oc run status` 里显示当前 principal**,让人一眼看出这台机器在替谁干活。

---

## 7. 无沙箱下的三条边界

ADR 0092 §9.1:创始人明确不要沙箱。以下三条**不是沙箱**,是零成本的半径收窄:

1. **per-card git worktree** —— `git worktree add ../.oc-run/<card_id> -b run/<card_id>`;
   干完不删分支(人要能去看)。互不踩、不脏主分支。
2. **cwd 锚定** —— 起会话前校验 cwd 有 `.oc/project` 锚且 slug 与卡的 project 一致;
   不一致直接 `blocked`。锚是既有的唯一 opt-in 真相(`onboarding.md` §3),**不要引入第二个判据**。
3. **deny 规则** —— §4.2 的 `--disallowedTools` 黑名单。**明确记住这是降低误伤概率,不是安全边界。**

---

## 8. 装机集成(不增加步数)

现有链路一个字不改:

```
座舱「添加一台机器」→ hand_issue(label, engine) → curl -fsSL <座舱>/oc | OC_TOKEN=… sh
```

改的只有 bundle 的 `apply.sh`:**无条件**把 `runner/` 铺到 `~/.oc/runner/`,并写一份
`~/.oc/runner.yaml`(若不存在)—— **`enabled: false`**。

**不加勾选框、不加 env、不加提示。** 装了但没开,与没装对用户是同一种体验(ADR 0092 §6)。

`oc run` 的三个动词:

```
oc run start     # 前台跑循环(调试用)
oc run install   # 装 service(systemd user unit / Windows 计划任务)并 enable
oc run status    # 本机状态:enabled? principal? 本周已用? 最近 5 个 run
oc run logs [--push <run_id>]
```

---

## 9. 实施步骤

> 每步独立可回滚、独立可停下来用。**W0/W1 不碰厂商条款、不需要沙箱。**

### W0 —— 骨架 + 配置 + 装机(零风险)

1. `cmd_run` 薄转发;`oc_runner.py` 骨架;`mcp_client.py`。
2. 配置读取 + `enabled: false` 的明确报错路径。
3. `apply.sh` 无条件铺 `runner/`;`oc run install` 的 systemd unit。
4. 循环只做:`work_next` → 有卡就**桌面/飞书通知**,不起任何会话。
5. `oc run status`。

**验收:** 在核心机(Ubuntu)`oc run install` 后,新建一张派给自己的卡,30 秒内收到通知;
`~/.oc/runner.yaml` 的 `enabled` 改回 false 后 `oc run start` 明确报未启用并 0 退出。

### W1 —— CLI driver + 事件流 + runlog(只读,零风险)

1. `drivers/cli.py`:spawn `claude -p --output-format stream-json --verbose`(或 `codex exec --json`)。
2. 事件翻译表(§5)+ runlog 落盘。
3. **权限恒为只读**(硬编码 `mode-a-read` 那一行,先不读 autonomy)。
4. `work_alive` 轮询 + SIGTERM 收敛。
5. 结构化输出 schema(§4.3)+ `work_signal(done, result, summary)`。

**验收:** 一张只读的卡(如「读 X 并总结」)全自动跑完,看板上出现 done + 交接;
runlog 里能重建整条工具调用序列;中途 `kanban_cancel` 该卡 → 60 秒内子进程被 SIGTERM 且卡不被误 complete。

### W2 —— autonomy 编译 + `hand: hermes` 卡自治

1. `workitem.schema.json` 扩 `autonomy` 四值;`workitem_service` 校验放行。
2. `autonomy.py` 编译表;`mode-b` 跳过。
3. 座舱 WorkItem 详情页可读可改 autonomy(投影已带出,补写入)。

**验收:** 一件 `mode-a-edit` 的活里,`hand: hermes` 的卡自动跑完;同项目里一件 `mode-b`
的活的卡**一张都不动**。

### W3 —— 写代码的卡 + 三条边界

1. per-card worktree;cwd 锚校验;deny 规则。
2. `--max-turns` 与收窄壳注入。

**验收:** 一张真实的小改卡自动跑完并留下 `run/<card_id>` 分支;把 cwd 换到无锚目录 → `blocked`
且理由明确。

### W4 —— 额度闸 + logs push

**验收:** 把 `weekly_session_minutes` 调到 1,跑一张卡后 runner 自停并在收件箱出现一条。

### W5 —— 文档收口

1. `docs/design/execution-model.md` 增「2.c — runner 消费」小节,`adrs` 加 `0092`。
2. `docs/design/onboarding.md` 记 runner 随 bundle 无条件安装,`adrs` 加 `0092`。
3. ADR 0092 翻 `accepted`。
4. `docs/TODO.md` 关掉「完全自动化的架构机制」那条。
5. `docs/briefs/full-automation-runner-ocgo-discussion.md` 顶部加一行指针:已被 ADR 0092 定稿取代。

---

## 10. 闸(每步都要绿)

```
python3 docs/adr/scripts/validate-adr.py
bash brain-mcp/run-selftests.sh                 # 含新增 selftest_runner.py
python3 team/materialize/api.py validate        # 声明层(按仓内既有入口)
```

> ⚠️ **`selftest_mounts.py` 在本文写作时(2026-08-05)就是红的,与 runner 无关,别去追它。**
> 它仍在断言 `brain-mcp` 这个 compose 服务,而该服务已在 `4eb22cd`(退役 :8930)里删除
> —— `SERVICES = ("brain-mcp", "brain-mcp-orchestrator", "brain-mcp-cockpit-bot")` 的第一项
> 该去掉(18 过 7 败,7 条全是它)。**这是一道已经在骗人的闸**:红着的闸等于没有闸,
> 你在它下面做的任何回归都看不出来。建议开工第一件事就把它收掉(独立提交),
> 让 `run-selftests.sh` 恢复到"全绿即无回归"的状态,再开始 W0。

`selftest_runner.py` 必须**离线可跑**(不连脑、不起 CLI),覆盖三件事:

1. **autonomy 编译表**:四个档位各编译出预期参数;未知值回落 `mode-b`(跳过),不放行。
2. **事件翻译**:喂固定的 stream-json / JSONL 样本,断言产出的 `work_*` 调用序列。
   ★ 样本必须是**真实抓下来的**,不是手写的 —— 与生产形状不一致的测试正是
   `selftest_work_dispatch` 那次「测试一直绿而生产每张卡都判无主」的成因。
3. **`ANTHROPIC_API_KEY` 断言**:设了就必须拒起。

---

## 11. 已知会踩的坑(逐条写明,别重新发现)

| 坑 | 症状 | 对策 |
|---|---|---|
| 卡不在项目板上 | `work_context` 报 unknown task | `work_next` 给的 `board` 必须一路带回,三件工具都传 |
| `connect()` 对未知 board 静默新建空库 | 连到一块空板,查无此卡且不报错 | **不要猜板名**;board 只从 `work_next` 取 |
| MCP 瞬断 | 偶发「工具已加载但调用不通」 | 先原样重试一次(隔几秒),连续两次才报 |
| `work_next` 响应里的 `truncated`/`failed_boards`/`unattributed` | 表现成「没活了」 | 三者任一非空都要写进 runlog 并在 `oc run status` 显示 |
| 子进程 stdout 不进任何日志 | 出事查不到(`bridge.py` F11 踩过) | runner 自持日志,不依赖 spawn 方的 stdout |
| 结构化输出 schema 非法 | 旧版 Claude Code 会**静默忽略**并返回非结构化文本 | 启动时用一个最小 schema 自检一次;版本低于 v2.1.205 明确报错 |

---

## 12. 相关文档

- 权威决策:[ADR 0092](../adr/0092-ocgo-pull-runner-first-party-cli-declarative-escalation.md)
- 前身讨论稿:[`full-automation-runner-ocgo-discussion.md`](full-automation-runner-ocgo-discussion.md)(四级阶梯、pull 拓扑的来处)
- 自治档位:[`usage-depth-and-command-surface-spec-and-plan.md`](usage-depth-and-command-surface-spec-and-plan.md) §3
- 停摆升级与撤销:[`unhappy-path-and-surface-opening-spec-and-plan.md`](unhappy-path-and-surface-opening-spec-and-plan.md)
- 手侧协议的人版:`team/core/commands/work.md`(A 段就是 runner 循环的人类实现)
