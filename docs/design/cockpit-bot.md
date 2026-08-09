---
doc: design
title: "座舱 Bot — 一条中继、一个会话面、一个常量 profile"
status: current
summary: "座舱的 bot 终态:两条规则(分流=这次操作需不需要判断;写权限=bot 永不执行业务声明写)推导出全部结构。Panel 本地 Function Calling 编排器整体退役(净删 3920 行),座舱侧零 LLM 代码;唯一入口是行动面那个经 brain-mcp 中继到后台 Hermes 的 chat,固定对齐 `oc-cockpit` profile;L0 能力表退化为纯声明(供 L1 出口契约与语义卡),L1 行动自带 prompt;`BOT_SURFACE` 重定义为 `PANEL_SURFACE`(= 被攻陷的 panel 进程的爆炸半径),顺带修好中继与会话工具从未注册的结构性 bug。"
canon: cockpit-bot
adrs: ["0011", "0037", "0072", "0075", "0079", "0082", "0083", "0088"]
last_reconciled: "2026-08-08"
---

# 座舱 Bot(Cockpit Bot)

> **这是现状文档。** 决策档案在 [ADR 0088](../adr/0088-cockpit-bot-single-relay-surface-oc-cockpit-profile-retire-panel-orchestrator.md);
> 中继的链路细节在 [`agent-relay.md`](agent-relay.md);行动面(L1/L0)的设计在 [`action-plane.md`](action-plane.md)。
> 本章回答一个问题:**「座舱的 bot 现在到底是什么」**。

## 0. 一句话

**座舱只做两件事:确定性页面导航(零模型)+ 一个 bot 入口(全部经中继交给后台 Hermes)。**
座舱侧不再有任何一行 LLM 代码。

## 1. 两条规则(全部结构由此推出)

> **规则①(分流)** 这次操作**需不需要判断**?
> 不需要(人已判断完,只差执行)→ **确定性写路,零模型**。
> 需要(开放式 / 要综合 / 要多轮 / 要执行)→ **整句原样**送后台 Hermes。
>
> **规则②(写权限)** **bot 永不执行业务声明写。**
> 它只能把人**送到**既有确认门并**预填**。

判据不是「深浅」,是「需不需要判断」—— 这条来自 `action-plane.md` §5.9:
panel 的三类职责里**只有第三类(推理编排)被替换**,前两类不变且**必须不变**。四条理由:
partner scope 会失效(Hermes 不知道 partner 是谁,是安全回归不是取舍)· 延迟差**一个数量级** ·
确定性动作不该过概率模型 · 双写路径让审计回执分叉。

## 2. 现在长什么样

```text
座舱(公网 panel)
├── 四频道页面 ─────────── 确定性导航 · ⌘P 全量目的地索引 · 零模型
│
└── 行动面(v=act)= 唯一的 bot 入口
    ├── 自由提问 ────────▶ AgentChat ──┐
    ├── L1 行动:agent 档 ▶ AgentChat ──┤ 同一个组件、同一条链路、同一个 session
    │      (flow.prompt 当开场白)      │
    └── L1 行动:deterministic 档        │
           零模型表单 ──▶ 确定性写路 ───┼──▶ panel authority(/api/intent · /api/work-items …)
                                        │
                                        ▼
              /api/agent/* ──MCP──▶ brain-mcp(:8933)──HTTP /v1──▶ Hermes Gateway(:8643)
                                                                        │
                                                                   oc-cockpit profile
```

**三跳一个都不能省**(`agent-relay.md` §1):浏览器→panel 是公网面(鉴权/审计);
panel→brain-mcp 是因为 **:8643 不发布端口**,公网机物理够不到;brain-mcp→Gateway 是唯一同网落点。

### 2.1 只有一个会话面

`ChatRail`(常驻窄栏)与 `ActionConversation`(行动流程内)都已删除。

`action-plane.md` §6 当年给过保留浮窗的两条正当理由(导航天然全局、canvas 需要宽空间),
但它们跑在本地编排器上;编排器退役后再造一个"窄栏版中继"等于把同一个会话面实现两遍。
**「浮窗零写权限」这条边界因此不再需要代码去守** —— 规则②把它结构性接管了。
「升舱」这个概念也随之消失:没有窄栏,就没有从窄栏升上去这回事。

⌘K 从"聚焦对话栏"退化成"跳到行动面"——一次确定性导航。

## 3. 三种「干」,只有一种回确认门

| 类型 | 例子 | 谁执行 |
|---|---|---|
| ① 问 / 理解 | 「infra 现在什么状态」「这条 ADR 为什么这么定」 | `oc-cockpit` 直接答 |
| ② 让 OC 去执行 | 「跑一次项目体检」「拆个卡派给 architect」 | `oc-cockpit` 直接干(原生 shell/文件/子 agent) |
| ③ **改 OC 的声明** | **新增项目 · 新增 WorkItem** · 加角色 · 改目标 | **确定性表单 + 确认门** |

③ 不路由给 profile。bot 不是不管它们,是把你送到那个门并预填。

## 4. `oc-cockpit` profile

座舱是 OC 的第四个交互面,ADR 0037 的模式是**一个面 ↔ 一个大脑侧 profile**
(`/team consult` ↔ `team-consult`);此前唯独座舱没有对齐 profile,`oc-cockpit` 补的是这个空位。

声明:[`team/core/roster.yaml`](../../team/core/roster.yaml)(`hand: hermes` · `division: meta`)·
SOUL:[`team/core/roles/oc-cockpit.md`](../../team/core/roles/oc-cockpit.md)。

**它的工作纪律是「索引,不是仓库」**:SOUL 只放概念轴地图 + 每类实体的真相源与读法 +
什么时候读哪个的判据;实体内容按需拉。全量塞进上下文 = 每轮烧几万 token 且必然过期,
更要命的是核心意图被淹没 —— 那正是 OC 要解决的问题本身。

**刻意不 bind 任何写工具 MCP。** 它是唯一被公网座舱直接驱动的 profile,输入不全可信;
把 `team-ops.apply` / `wf_run` / `lark`+`notion` 绑上来 = 拆掉 ADR 0075 铁律④那道能力闸,
而同步直调**没有卡那道 HITL 缓冲**。

### 4.1 转交是默认,切换是逃生舱

`oc-cockpit` 不无所不能,它**知道该找谁,并且自己去找**(`profile_ask`)。

| 类 | 谁 | 怎么接触 |
|---|---|---|
| **A · 零写工具** | `project-learner` · `oc-revolution` · `ambient-officer` · `team-consult` | **自动转交**,人不用选 |
| **B · 带写工具** | `team-builder` · `workflow-builder` · `infra-manager` · `info-interaction-officer` | **显式下拉切换** |

B 类必须显式:让模型决定把公网文本送进有写权限的身份,是提示注入的直接放大器。
而**人手动切 ≠ 模型选** —— 这个区分 `contract/consult.ts` 早已存在
(`CONSULT_PROFILES` 自动分诊可选 vs `MANAGEMENT_PROFILES` founder 显式)。

下拉三条纪律:**闭集构建期上架** · **默认永远 `oc-cockpit`** · **只有 B 类进菜单**
(第三条让菜单天然有界 —— A 类怎么长都不进去,这就是防菜单地狱的那道闸)。
切 profile = **换会话**,不假装上下文连续(profile 是资源包,memory/session 本就分开)。

## 5. L0 / L1 现在是什么

三层模型(`action-plane.md` §3)保留,但每层的含义都被澄清过:

| 层 | 是什么 | 住哪 |
|---|---|---|
| **L2 会话** | 长周期容器,索引存私域 | `contract/session.ts` + brain `session_*` |
| **L1 行动** | 引导流程 = **prompt + skill + 编排** | `contract/action-flow.ts` |
| **L0 能力** | 座舱**有哪些原子能力**的纯声明 | `panel/src/capabilities.ts` |

### 5.1 L0 从「LLM 工具表」退化成「能力声明」

前身是 830 行的 `BOT_TOOLS`:每条带 JSON Schema `inputSchema`、`executor` 路由、
`authorization` 语义,供本地编排器按轮编译 manifest。**那三样随编排器一起删掉。**

留下的 `L0_CAPABILITIES` 只有两个消费者,都与 LLM 无关:
① `actions/registry.ts` 的出口契约断言(`commits` 必须是既有 L0 **写**能力);
② 语义目录的 `action` 卡(系统自描述,给人和后台 agent 读)。

**为什么不随编排器一起删干净**:ADR 0088 否定的是「座舱自己挑工具、自己跑循环」,
不是「座舱知道自己有哪些能力」。权限审计只在 L0 做 —— 行动长到 50 个攻击面也不涨,
正因为它们只能从这张表里挑;删掉它,L1 的出口契约就失去可断言的依据。

### 5.2 L1 兑现了 `prompt`

契约开头一直写着「L1 = prompt + skill + 编排」,但 descriptor 里**没有 prompt** ——
那段一直由编排器隐式合成(`ACTION_FLOW_CATALOG.find(...).tools` → manifest → SYSTEM)。
编排器一删这一环就没有落点,故补 `prompt?` / `skill?` 两个字段 + 构建期断言
(后台档无 prompt → 报错;零模型档带 prompt → 也报错,说明 `runtime` 标错了)。

`prompt` 是**构建期闭集的一部分**(§7.1「不可运行时增删改」):能运行时注册行动 = 任意 prompt 注入面。

> 📌 `ACTION_RUNTIMES` 的语义应改名 `deterministic | agent`(「要不要模型」),
> 但**刻意与存量会话行迁移同批**:该枚举被 `contract/session.ts` 复用,
> 而私域 `native/sessions` 是 `("panel","hermes") else "panel"` 的**静默回落**,
> 单改 TS 侧会让会话被悄悄存错。见 ADR 0088 §4。

## 6. `PANEL_SURFACE`:一次重定义,顺带修好两个哑掉的功能

旧名 `BOT_SURFACE` 回答的是「**panel 里那个 LLM** 本轮最多能调什么」。LLM 删除后,
它只剩一个含义:「**一个被攻陷的公网 panel 进程**最多能调到的 brain 工具」= 爆炸半径。

| | 变化 | 为什么 |
|---|---|---|
| −3 | `profile_ask` · `context_read` · `recall_notebook` | 当年只为喂 LLM 的 manifest;panel 的确定性路由一个都不调 |
| **+7** | `agent_run_*` | ⚠️ **修 bug** |
| **+5** | `session_*` | ⚠️ **修 bug** |

⚠️ **那两组是修 bug,不是放宽。** panel 一直在调它们,而它们**从来不在这个面里** →
`server.py` 的 `if PERSONA.AGENT_INTENTS & _surface` 在 :8933 上恒不成立 →
**工具根本没注册**。后果:会话功能与整条中继的 panel→brain 那一跳**结构上就跑不通**。
这是中继迟迟交不出 panel 侧证据的原因之一(另一个是 web reducer 静默丢正文,已于同日修复)。

安全前提也随之改变:旧注释「永不进 BOT_SURFACE —— 给 LLM 起一个有 shell 的 run
等于把注入面接到执行面上」,**主语是 LLM**,而 panel 里已经没有 LLM 可被注入。
剩下的风险(panel 进程被攻陷)由三道既有闸兜:founder-only(partner 连 GET 都 403)·
登录会话签名 · 隧道/tailnet。**这是一次有署名的权衡。**

守它的断言现在是**正向**的:`AGENT_INTENTS ⊆ PANEL_SURFACE`、`SESSIONS ⊆ PANEL_SURFACE`
(`selftest_persona` / `selftest_layering` / `selftest_agent_relay` 三处)。
反向断言(`isdisjoint`)正是让这个 bug 活下来的东西 —— 它只守了一个方向。

## 7. 退役清单(这次删了什么)

**净删 3920 行(−4644 / +724),17 个文件消失。**

| 删掉的 | 行数 |
|---|---|
| `panel/src/bot/`(orchestrator · tools/registry · router · provider · run-store · manifest · input · context · schema) | 2273 |
| `web/src/components/{ChatRail,ActionConversation,BotTurnBody,AnswerProvenance}.tsx` | ~1000 |
| `panel/src/quota.ts` · `web/src/chat.ts` · `contract/{bot-run,bot-tool}.ts` | ~350 |
| smoke 的 bot 层 + e2e 9 个 bot 用例 | ~600 |

顺带摘掉:`OC_LLM_BASE_URL` / `OC_LLM_API_KEY` / `OC_LLM_MODEL` / `OC_LLM_MAX_*` /
`OC_BOT_PER_MINUTE` / `OC_BOT_PER_DAY`(panel 不再持有可计费凭据),以及公网契约里
`profile` / `model` / `provider` / `toolsets` 四个浏览器可自由指定的字段。

## 8. 已知缺口(写在这里,不假装没有)

1. **中继的生产证据还差两条**:没有任何一次 run 调起过工具;panel→浏览器那一跳没有登录态证据。
   复验用 `tools/verify_agent_relay_live.py`。**本次退役是在证据补齐前做的**(创始人裁定)。
2. **e2e 覆盖缺口**:「预览→确认→零写」这条写路此前只有 bot 驱动的 e2e,现在入口改成确定性表单,
   需要补一组新用例;中继那条路的 e2e 需要 `/api/agent/*` mock,尚未写。
3. **`records_sweep` 按来源识别未做** —— ADR 0075 §6.2 三层缓解的第③层。
   自动转交与下拉会放大座舱→profile 的调用量,这条已从「待做」升为前置。
4. **`ACTION_RUNTIMES` 改名待迁移**(见 §5.2 的 📌)。
5. **`index.css` 里 `[data-chat]` 的多处 grid/drawer 规则**仍在,`data-chat` 现恒为 `collapsed`。
   属样式重构,未夹带进本次退役。
