# OC + CC 端到端测试报告（首轮）

- **日期**：2026-06-13
- **测试者视角**：初次上手这套系统的高级测试开发
- **被测系统**：one-creator（Hermes 大脑 + Claude Code 手 + webui 看板/Team/pure-chat + brain-mcp 桥）
- **Demo 项目**：`workspace/oc-e2e-demo`（一次性 fixture，故意埋了 `mul()` bug 让 pytest 红）
- **运行栈状态**：live（auto-dispatch=ON，dispatch_in_gateway=true）；brain-mcp orchestrator @ :8932 在线；Windows a-browser 桥在线；webui 公网 enjoyapier.cloud 在线（已登录）
- **harness**：`e2e/`（50 条用例，git 维护，可回归）

---

## 0. 一句话结论

**这套 oc+cc 协作流程是真能端到端跑通的。** 最关键的一环——用 `claude -p` 自动 mock「人坐在 CC 前完成卡」——**已实测打通**：headless `claude -p` 连上 brain-mcp、在 demo 仓做真实改动、把红测试改绿，全程成本门只在这一批打开、跑完自动复位。50 条用例里 **31 条已通过**（26 auto + 1 live + 4 browser），**2 条失败**（均为真实可用性发现），其余为待播种的 live / 待跑的 browser / 便宜 LKEAP 路由用例（按设计默认不在免费 dry 里跑）。

---

## 1. claude -p mock 方案（按创始人定调实现：大脑零改动）

> 关键认知（创始人纠偏后）：**不要改任何现有逻辑**。auto-dispatch 下，dispatcher 已经为每张外包卡 spawn 一个 `bridge.py` holder 进程——它认领卡、持有 run_id、每 120s 心跳保活、**阻塞等手的终态信号**，并发一条飞书通知。这个常驻、心跳的 bridge holder 就是「等人来干活的假 spawn」。mock 要做的只是**扮演那个收到飞书、打开 CC 把卡干完的人**。

```
创始人发 GOAL（webui 聊天，a-browser）
      │
      ▼  Hermes(cto) 原生 decompose
   todo 卡 ──(dispatcher 60s)──► ready ──► spawn bridge.py holder
                                              │  claim+持 run_id
                                              │  每120s 心跳保活
                                              │  发飞书「有卡来了」
                                              ▼  阻塞等 signal
   ┌──────────── claude -p MOCK（= 人）────────────┐
   │ awaiting_hand(project) → 拿到卡 + run_id       │
   │ kanban_get 读卡 → 在 demo 仓做真实活 → 自测    │
   │ signal(task_id, run_id, sig='done', result)    │
   └────────────────────────────────────────────────┘
                                              ▼
   bridge 下一 tick read_signal → 原生 complete()（run-id 守卫）→ 退出 → 下游卡 promote
```

- **mock 跑的是 claude-user 自己的 `claude -p`**（Max 凭证，~/.claude），不是 dispatcher 的 per-profile headless 凭证 → 不碰创始人的凭证 lock 态。
- **三重成本门**（`lib/cc-mock.sh`）：① `OC_E2E_ALLOW_CC=1`（仅 `run.sh live` 在 trap 里临时置位）② `team/.cc-allow-headless` 开关文件存在 ③ `E2E_MODE=live`。任一不满足 → 拒绝 + exit 3 + **零调用零花费**。`run.sh live` 跑完无论成败都在 trap 里复位 OFF。
- **为什么是 claude -p**：6-15 新政后 `claude -p` 计入按量 Agent-SDK 池（非订阅）→ 必须默认关、只测试时开，创始人接受这点计量成本。
- **实测证据（CP10, live）**：transcript 显示 mock 真的 `ToolSearch → Read → mcp__brain-mcp__awaiting_hand → Edit → Bash`，把 `mul` 从 `a+b` 改成 `a*b`，pytest `3 passed`，回 `FIXED_DIRECT`。成本门开→跑→自动复位全链路验证。

---

## 2. 结果总览（按面）

| 面 | 通过 | 失败 | 跳过/待跑 | 说明 |
|---|---|---|---|---|
| **pure-chat** | PC03/PC05 + PC01/PC02(auto) | **PC04** | PC06/PC07 | 登录/多轮/鉴权 OK;**pure-chat 切换语义存疑(见 BUG-3)** |
| **kanban** | KB01-10(auto)+KB15(UI) | — | KB11/KB13/KB16, KB12/KB14(live待播种) | 读/列/取/留痕/digest/守卫全过;看板UI 6列+dispatcher控件 |
| **cc-collab** | CC01/CC03/CC04/CC05/CC06(auto) | — | CC07/CC08(live待播种), CC02/CC10(brain1) | **成本门拒绝√、persona门√、headline mock 见 CP10** |
| **team-mgmt** | TM01/02/03/04/05/06/08/09 + TM10(UI) | — | TM07(brain1) | roster/manifest/gen-profiles/advisor/checkup/磁盘profile 全过;Team面板25角色×12division |
| **core-profiles** | CP09(auto) + **CP10(live,headline)** | — | CP01/02/03/05/06/08(brain1) | **dev 核心 profile 真执行→pytest 转绿√** |

- **auto（免费 dry）**：26 通过 / 0 失败。
- **live（计量,本轮代表性子集）**：CP10 通过（claude -p mock 真干活）。
- **browser（a-browser 公网真点）**：PC03/PC05/KB15/TM10 通过、PC04 失败、PC06/PC07/KB16 跳过。

---

## 3. 发现的问题（按严重度）

### 🔴 BUG-3 [需复核·偏高] pure-chat 切换语义存疑
在 composer「Pure Chat」按钮 **pressed** 状态下发消息，回复却带 **「Worklog Done in 4s」** affordance + **大脑 SOUL 身份**回答（"我是 one-creator 的大脑…"）。真正的 pure-chat 应是**无脑直连**（无 worklog、无 SOUL persona、只透传历史给无状态 router）。
- **可能**：① 切换是 per-message 且我这条没生效 ② pure-chat 并非完全 bypass 大脑。
- **影响**：用户以为在用"无脑省钱聊天"，实际走了大脑/agent 路 → 既费钱又泄漏 persona。**建议优先复核**（对比 pressed/unpressed 两条消息的后端路由 + 是否有 worklog/工具调用）。
- 旁证：同会话第一条"请只回复在线"→"在线"（Done in 20s，**无** worklog）像 pure-chat;我这条有 worklog → 两条行为不一致，强烈提示切换态没稳定生效。

### 🟠 BUG-2 [中] `plan_commit` 的逃生口在 MCP 上够不到（误导性报错）
auto-dispatch 下 `plan_commit` 正确拒绝铺卡（ADR-0002 守卫，✓ 这是对的），但**报错信息让你"显式 allow_live_dispatcher=True"**——而 MCP 工具签名 `plan_commit(subtasks,goal,root_assignee,project,board)`（`server.py:274`）**根本没暴露这个参数**。底层 `plan_tools.stage_plan` 支持，wrapper 丢了。
- **影响**：照报错做的人会一直失败、找不到出路;真正解锁只有创始人改 config。
- **修**：要么 wrapper 透传 `allow_live_dispatcher`，要么把报错改成"只能由创始人改 dispatch_in_gateway"。

### 🟠 BUG-1 [中] `roster_query` 对执行角色返回 `hand=null`（声明↔接口漂移）
`roster.yaml` 顶层有默认 `hand: claude-code`，执行角色靠继承（只有编排角色显式写 `hand: none`）。但 MCP `roster_query` **不解析这个默认**，对 22 个执行角色一律返回 `null`。
- **旁证/隔离**：webui Team 面板**直接读 roster.yaml、正确显示 claude-code**（dev/qa/architect… 都对），所以问题**仅在 roster_query 这个工具**，不在数据。
- **影响**：任何消费 roster_query 的工具/路由都分不清谁是 CC 执行手。
- 正属创始人常踩的"声明契约↔现实漂移"类，建议补一条 CI 不变式（resolve 默认后断言 hand 非空）。

### 🟡 BUG-4 [低] webui Team 面板「does」列空白
roster 表里 role/tier/autonomy/hand/skills 都渲染了，但 **does（角色描述）列对所有角色为空**——而 roster_query/roster.yaml 里描述是有的。面板没把它渲染出来，新用户看不到每个角色"到底干啥"。

### ⚪ 设计取舍 [info] auto-dispatch 下"手不能建卡"
现栈 auto-dispatch=ON，卡的产生只能由大脑 decompose（聊天入口）→ 正确执行 ADR-0009"大脑是 board 控制结构唯一写者"。**但**对测试/新用户意味着：从手侧（MCP）没有 create-card 路径，确定性播种要么走 webui 聊天、要么创始人临时把 `dispatch_in_gateway` 设 false。建议在文档里点明这条"卡从哪来"。

---

## 4. 可用性评估（作为初次用户）

**顺手的地方**
- 端到端是真通的，不是 demo-ware。webui 仪表盘信息密度高、响应快（pure-chat 4s、brain 模式有 worklog 可追溯）。
- 成本门设计周到：默认关、只测试开、自动复位，且 mock 用自己的凭证不碰 dispatcher 锁态——这套"一人公司↔CC 手动切换"很克制。
- bridge holder + `signal` 握手很优雅：mock 不需要改大脑任何逻辑就能替代人。
- Team 面板把 25 角色×12 division 一屏讲清楚，Graph/Roster/Reuse/Calibrate 四视图齐。

**有摩擦的地方**
- pure-chat 切换到底有没有生效，肉眼难判断（BUG-3）——这是最影响"省钱聊天"信任感的点。
- `plan_commit` 报错把人引向死路（BUG-2）。
- 新用户在 auto-dispatch 下"想往某个板放张卡"会一头雾水（没有手侧建卡口）。
- roster_query 的 null-hand 会让对接的人困惑（BUG-1）。

---

## 5. 本轮未覆盖 / 待续（诚实清单）

| 项 | 状态 | 怎么补 |
|---|---|---|
| 完整 bridge 信号握手 live（awaiting_hand→signal done→bridge complete） | **设计+bridge.py 生命周期已验证;live 未跑**（本轮无 bridge-held 卡） | 经 webui 在 oc-e2e-demo 板发个 goal 播种 → 再 `run.sh live --only CC07,KB12` |
| 7 硬门经 mock 拦截（CC08） | 待播种 gate 卡 | 发一张"上线生产"卡 → 断言 mock `signal sig='blocked'` |
| run-id 守卫独立用例（KB13）/ cancel（KB14） | 跳过(需 live run_id 快照) | 在 KB12 transcript 内已隐含;可加独立快照 |
| 路由/consult 质量（CP01-08, TM07, CC02/CC10, brain1） | 默认 dry 跳过(便宜 LKEAP、慢) | `E2E_BRAIN1=1 e2e/run.sh dry` 或 `run.sh live` |
| pure-chat 零痕迹断言（PC07）、brain/pure 切换对比（PC06） | 跳过 | a-browser 做干净 before/after + 切换对比 |

---

## 6. 给创始人的建议（优先级）

1. **先查 BUG-3（pure-chat 切换）**——直接关系"省钱无脑聊天"这个卖点是否成立。
2. 修 BUG-2 的误导报错 / BUG-1 的 roster_query 默认解析（都小、都属"声明↔现实漂移",可顺手补 CI 不变式）。
3. 把"auto-dispatch 下卡从哪来"写进上手文档；并决定 e2e 回归时是否提供一个 `dispatch_in_gateway=false` 的测试档（能让 harness 全自动播种、跑完整生命周期）。
4. 后续每次改动跑 `e2e/run.sh dry`（免费秒级回归）+ 偶尔 `live --only <子集>` 验 claude -p 闭环；harness 已 git 化、`run.sh audit` 守"目录↔代码"一致。

---

### 附：怎么复跑
```bash
cd one-creator-work
e2e/run.sh audit               # 目录↔harness 一致性
e2e/run.sh dry                 # 免费回归(26 auto)
E2E_BRAIN1=1 e2e/run.sh dry    # + 便宜 LKEAP 路由/consult
e2e/run.sh live --only CP10    # claude -p mock 闭环(计量,~1次sonnet会话)
# 公网 webui 用例:a-browser 真点后 e2e/run.sh record <id> pass|fail "note"
```
（详见 `e2e/DESIGN.md` 与 `e2e/README.md`）

---

# 第二轮（+20 用例,共 70)— 新发现的问题

新增 20 条覆盖第一轮的盲区:memory 分层(5)· notebook(2)· reflux 学习回流(2)·
kanban housekeeping/attachment(3)· workflow 定义层(3)· 路由/治理(5)。结果 **19 通过 / 2 失败** + 1 个跨切面发现。

## 🔴 BUG-6 [高] brain-mcp 在「连发」MCP 会话下会串行阻塞
连续背靠背调用 MCP 工具(尤其 memory_*/reflux_*)时,后续调用会**阻塞数十秒~分钟**;同样的调用**单发/间隔 2-3s 就 0.1s 返回**。harness 跑套件(连发)反复卡死,直接探针(带 sleep)全过 → 证明是**服务端在并发/连发 MCP 会话下串行化**(我的客户端每次新开 initialize 会话;一个被中断的流式会话似乎挡住下一个)。并发 webui agent 活跃(如 J01 的 execute_code)时更明显。**影响**:多手/多会话并发时记忆与工具调用会互相饿死。已给 harness 每个 MCP 调用加 SIGKILL 硬超时兜底,避免单卡拖垮全套件。

## 🟠 BUG-7 [中] reflux_replay 端点不可达(Connection refused)
`reflux_replay`(ADR 0021 每周学习回放注入)直接 `URLError: Connection refused` —— 它要连的端点(gateway?)在当前栈里没起/没通。学习回流的"replay 喂回大脑"这一半是断的(deposit 写入正常,replay 读出失败)。

## 🟠 BUG-8 [中] 原生路由准确率跌破回归门(65-70% < 75%)
`gate.py probe-20` 实跑 **65-70%**,低于 floor 75%。第一轮这条是 brain1 默认跳过,这轮才真跑出来。可能 probe-20 样本小波动大,但已**低于既定回归门**,需用 probe-200 复测 + 看混淆矩阵(很可能仍是 gtm 簇/researcher 重叠那批老债)。

## 通过的(确认可用)
memory 分层(list/write/read/搜索/隔离,单发下 0.1s)· notebook 检索+读 · reflux_deposit 写入 ·
kanban sweep/digest/attachment 容错 · workflow list/validate/show · 路由(蒙文→mongolist、小红书→gtm)·
治理(花钱/删数据均被标 7 硬门)。

## 小 UX
- `workflow.py show` 要 `.yaml` 文件名而非工作流名(给名报"文件不存在")。

## 第二轮结论
新增 20 条让覆盖从 50→70。**新增 3 个真问题(BUG-6 连发串行阻塞=最值得查、BUG-7 reflux_replay 断、BUG-8 路由跌破门)**,叠加第一轮的 BUG-1/2(已修待部署)、BUG-3(pure-chat 不无脑,已确认)、BUG-5(default profile 建不了卡)。memory/notebook/reflux/workflow/治理 这些第一轮没碰的面,机制本身大多是通的,主要问题在**并发健壮性(BUG-6)**和**两个断点(BUG-7/8)**。
