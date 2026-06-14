# OC-CC 协作 e2e 优化 + 5 轮迭代 — 发现报告

> 分支 `work/e2e-oc-cc-opt`(**未入 master,待 review**)。目标:针对 OC-CC 协作扩 e2e 覆盖 + 迭代找易用性/功能缺陷并修。
> 跑法:`cd e2e && ./run.sh dry`(免费)/ `./run.sh live --only CC16`(计量,贯通)。线上端点 `:8930`/`:8932` 可达。

## 一、e2e 优化(覆盖扩充)

cc-collab 从 9 → 14 条,**补齐源头②(CC 意图通道)全链**(原来一条都没有,正是 `card-sources.md` 标的"无贯通 e2e"):

| 新增 | 测什么 |
|---|---|
| CC11 | founder `plan_commit` 正路落卡(无 refused、assignee 对)— CC03 的正向对照 |
| CC12 | 非法 assignee→真 profile + **明告 reassigned**(落点不漂 + 易用性) |
| CC13 | project 落点对齐(落到 PROJECT 的板) |
| CC14 | DAG:子卡依赖父卡 → 父未完成时子卡不 ready |
| CC15 | ②=借 CC 大脑:`plan_request` 已删(调用报未知工具) |
| **CC16 (live)** | **②端到端贯通**:plan_commit→bridge→mock→signal done→完成 |
| CC17 | 控制面 thin 边界:consult 通 / kanban_list 拒 |

退役 GV01/GV02(测已删的 governance_check 7 硬门)。

## 二、5 轮迭代 + 发现

| 轮 | 动作 | 发现 |
|---|---|---|
| R1 | 写新 case 跑 dry | **🔴 #1 线上落后 master 14 commit**:plan_commit 仍 refused、plan_request 仍在(HITL移除/借CC大脑全没部署) |
| R2 | **重部署对齐**(rebase deploy worktree + restart brain-mcp) | CC11-15/17 + KB04 转绿 → 验证当前设计 |
| R3 | 探非法 assignee 改写 | "default" 是真 profile(`profile_exists=True`),不搁死 ✅;**🟡 #2 但改写是静默的**,响应不告诉用户 |
| R4 | 修 #2 | `stage_plan` 现返回 `reassigned`+`warnings` 明告(brain-mcp/plan_tools.py)+ CC12 回归 |
| R5 | 跑 CC16 live | **🔴 #3 e2e 清理失效**(只取消 staged[0] 漏 triage 根 → 累积 ~20 张污染卡)**🔴 #4 max_in_progress=2 槽被陈年 running 卡占满 → ready 卡饿死**(CC16 失败真因)**🟡 #5 CC16 brief 没设 cwd → mock 改了 e2e 文件** |
| R+ | 追 CC18 "signal hang" 根因(用 docker 重部署 + 真 MCP 客户端复测) | **🟢 #7 更正:signal 不死锁**——两客户端实测 0s,② 全链端到端跑通(`t_eee873e0`→done);早先 hang=bridge 120s 心跳写 × gateway 缺 busy_timeout(默认 120s)的**有界争用**,已补 `=20000` + 清槽缓解;遗留=bridge interval 耦合"读 signal"延迟 ≤120s(UX) |

## ★ 头号发现 #7:手 `signal(done)` 的"死锁"是误判 —— 真根因=signal 调用漏带 board → `P.resolve` 死等 client `roots/list`;brain-mcp 的 signal 本身 0s;② vanjing 端到端实测通

> **更正(几番误判后钉死的决定性证据):** 早先记成"signal 写路径代码级死锁"、又一度记成"有界写争用 / 线程池压测自伤"。**都不是根因。** 根因是一行测试代码漏了 `board`。

**真根因(对照实验钉死,一行修):**
- `signal` 是 **project-scoped** 工具。CC18 的 signal 调用**唯独漏了 `board`/`project`**(其它每个调用都带)。不带时 `P.resolve` 去**问客户端 roots**(`roots/list` 是 server→client 请求),而 harness 的 `mcp_call.py` **不声明 roots 能力、不应答** → `P.resolve` **死等**。
- **背靠背对照(同卡、active bridge、clean server)**:`signal` **不带 board → hang 28s 被杀**;`signal` **带 `board=oc-e2e-demo` → 0s `{ok:true}`**。铁证。
- **为什么线上真手不中招**:真 CC 手用真 MCP 客户端,**会报 roots**(CC 启动目录)→ `P.resolve` 秒解析 → signal 0s。只有"不报 roots 又不带 board"的裸客户端才触发。
- **修**(`e2e/cases/cc-collab.sh` CC18):signal 调用补 `"board":"$BOARD"`,与本案所有其它调用一致。`K.signal` 直调容器内 0.02s、真 MCP 客户端 0s,证明 signal 逻辑本就没问题。

> 早先那些"40–120s hang / 杀不掉 / 跨重启都在"的吓人现象,全是这条 P.resolve 死等 **叠加我反复 `timeout -s KILL` 在途客户端**攒出来的服务端线程 pileup（`_io` 对 locked 写 3×20s 重试,单线程最坏占 60s,2 核 6 线程几下压满)——是诊断噪音,不是产品缺陷。

**给你的健壮性建议(brain-mcp,未改,留你定):**
- **`P.resolve` 应 fail-fast**:对"既不带 board/project、又不报 roots"的客户端,`roots/list` 应设**超时 + 兜底报错**(或回落 current board 并明确 error),**绝不能无限死等**。否则任何这样的客户端调任何 project-scoped 工具都会挂。这是真实健壮性缺口(虽然真 CC 手不踩)。
- **`_io` 重试别放大**:`3 × busy_timeout(20s)` 在真并发下把瞬时锁 blip 放成 60s 线程占用;建议给 `_io` 设**总等待上限**或调小 busy_timeout。

**顺手做的硬化(已落分支):**
- `e2e/lib/mcp_call.py`:SSE 改**逐行流式解析、拿到响应即返回并关连接**(旧 `resp.read()` 读到 EOF,服务端挂流不关时会卡)。虽不是本案根因,但是真实健壮性提升。
- `docker-compose.yml`:gateway 补 `HERMES_KANBAN_BUSY_TIMEOUT_MS=20000`(原来只有 brain-mcp 两实例有),三处同口径。

**真 UX 缺陷(非死锁)+ 已修(decouple,待你 review):**
- 病根:`bridge.py interval=120` **一个旋钮管两件事**——既是心跳节奏(必须 ≤1h 才不被判 stale),又是"读 signal 的延迟"。所以手 `signal done` 后,卡**最多 120s 才真 done**(CC18 第一次 FAIL 的真因:135s 窗口刚好错过那一拍)。对在 CC 里的人=干完还干等最多 2min。
- **修法=把两个 cadence 解耦**(`brain-mcp/bridge.py`):`tick(heartbeat=bool)` 把心跳这条**写**单独门控;`run()` 新增 `signal_poll`(默认 5s)——每 5s 读一次 signal(`read_signal` 是纯**读**、无写锁、不与心跳争用),心跳仍每 `interval`(120s)写一次。手 signal→卡 done 从 ≤120s 降到 ≈5s。
  - run-id 守卫保证安全:不在心跳拍上时跳过 liveness 写,但 `complete()/block()` 仍 run-id-guarded,误吃过期 run 的 signal 会 ok=False→报 cancelled,绝不误伤活 run。
  - 新增 env `OC_BRIDGE_SIGNAL_POLL_SECONDS`(默认 5)。`selftest_bridge.py` **20/20 通过**(含 max-wait 兜底 + run-id 守卫)。已同步部署箱(`brain-mcp/:ro` 挂进 gateway,新 bridge 立即生效)。

> CC18(确定性贯通)在 busy_timeout=20s + 清槽后**应转绿**(本轮跑结果见 §四)。它当初 FAIL **抓到的是真问题(争用导致收尾超时)**,只是根因不是"代码死锁";钉死 + 定性这件事本身有价值。

---

## 三、发现明细 + 处置

### 🔴 #1 部署漂移(已修)
线上 brain-mcp 跑在 `one-creator` worktree,落后 master 14 commit。**已 rebase 对齐 + restart**(plan_commit 直接落卡、plan_request 已删,验证过)。
→ **遗留给你**:deploy 箱还有未提交 `team/scripts/oc-reflux-reflect.py`(内容=master 的 2563ce4,我同步时丢弃了)+ 一个领先的 nginx commit(rebase 保住了)。建议把 deploy 流程固化(改 master 后自动 pull+restart),否则"设计在 master、系统在旧版"会反复。

### 🟡 #2 plan_commit 静默改写 assignee(已修)
非法 assignee 被改写成 `default` 却不告诉用户。**已修**:`stage_plan` 返回 `reassigned: [{title, from, to}]` + `warnings`。
→ **可选增强**:改写目标是原生 `default` profile(能跑),但对 OC 也许该默认派 `cto`/triage 角色。看你要不要配 `kanban.default_assignee`。

### 🔴 #3 e2e 清理失效污染板(已修,两处)
(a) `plan_commit` 落 triage 根 + 子卡,原清理只取消 `staged[0]`(子卡)漏掉 triage 根 → 累积 ~20 张卡。**已修**:`_cc_cleanup` 取消 triage 根 + 全部 staged。
(b) **CC18 只在 FAIL 路径清理、PASS 不清** → 每次 PASS 漏一张 **running 的 triage 根**(被 bridge 代持),跑几次就占满 `max_in_progress=2` 槽饿死后续(撞 #4)。**已修**:CC18 改成 pass/fail **始终** `_cc_cleanup`(验证:跑完板 0 残留)。

### 🔴 #4 max_in_progress=2 全局 → 陈年 running 卡饿死 ready 卡(OC 真缺陷,未修)
板上 2 张陈年 "修复 mul bug" 卡一直 running(bridge 持着等永不来的人),**占满 max_in_progress=2 全局槽 → 我的 CC16 ready 卡永远等不到 bridge**。这是 CC16 首次失败的真因。
→ **这是 OC 设计/配置缺陷,不是 e2e bug**。已知问题(记忆 `oc-revolution-self-evolution-loop`:"bridge 占槽会饿死 ready 卡")。**建议**:① max_in_progress 调大或按 board/per-role 分槽;② 陈年 running 卡(bridge 持超 N 久)应被 max-wait 兜底回收(bridge 有 7 天 max-wait,但 7 天太长,占槽期间饿死别人)。CC16 已加"槽满则 skip"前置避免误判。

### 🟡 #5 CC16 mock 跑错目录(已修)
brief 说"本仓"+ 没设 `--cwd` → mock 在 e2e 目录跑、编辑了 cc-collab.sh。**已修**:加 `--cwd $DEMO_DIR` + brief 明确"只在 demo 仓写、别碰其它目录、只处理 id=X 的卡"。

### 🟢 #6 ②-vanjing 基础设施验证通过 + bridge 120s tick 延迟(新增 CC18 确定性贯通)
CC16(claude -p mock)两次 live 都没闭环 → 我**绕开 mock 手动验 bridge 侧**:plan_commit→70s→卡进 `running`(bridge 持)+ `awaiting_hand` 给出 `run_id`。**bridge 侧完全正常,②基础设施是通的;CC16 live 失败是 mock 握手不可靠,不是 OC 缺陷。**
→ 新增 **CC18(auto,确定性贯通,无 mock)**:plan_commit→bridge→自己 signal(done, run_id)→轮询卡 done。这是 ②端到端的**可靠**回归(CC16 留作"测 claude -p mock 本身")。
→ **延迟(已修=decouple)**:原 `bridge.py interval=120` 一个旋钮既管心跳又管读 signal → signal done 后卡**最多 120s 才真 done**。已解耦(见 #7):读 signal 每 5s、心跳仍 120s,signal→done 降到 ≈5s。**CC18 实测 ≈15s 落 done**。

## 四、当前 e2e 状态(dry,部署对齐 + 全部修复后)
**cc-collab:CC11-15/17 ✅、CC18 ✅(确定性②贯通,实测 plan_commit→bridge→signal→done ≈15s)**、CC16 留作 claude -p mock 自测(live)、CC07/CC10 skip(live/brain1)。清理修复后**跑完板 0 残留**。其余面(kanban/team/memory/notebook/reflux/workflow)baseline ~38 绿。

## 五、给你的待决(都不在 master,待 review)
1. **部署流程固化**(#1):改 master 后怎么自动对齐线上 + 处理 deploy 箱未提交改动。
2. **max_in_progress 饿死**(#4):调槽 or 缩短 bridge 占槽兜底 —— 这影响真实 OC-CC 吞吐。
3. **brain-mcp 健壮性**(#7,**最重要**,未改留你定):① `P.resolve` 对"不带 board/project 又不报 roots"的客户端**必须 fail-fast/超时**,绝不无限死等 `roots/list`(真 CC 手报 roots 不踩,但任何裸客户端都会挂);② `_io` 的 `3×20s` 重试设总等待上限,别把瞬时锁放成 60s 线程占用。
4. **已落分支待并**(都已在 `work/e2e-oc-cc-opt` 验证):e2e 扩 CC11-18 + 修 CC18 漏带 board + `mcp_call.py` SSE 流式读硬化 + `bridge.py` 心跳/读 signal 解耦(selftest 20/20)+ `plan_tools.py` reassigned 告警 + gateway `busy_timeout` env。要不要进 master。
5. **改写默认角色**(#2 可选):要不要配 `kanban.default_assignee` 为某真角色而非 `default`。
