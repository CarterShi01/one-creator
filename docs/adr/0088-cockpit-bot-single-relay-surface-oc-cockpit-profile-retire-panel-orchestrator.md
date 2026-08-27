---
id: "0088"
title: "座舱 Bot 终态:退役 Panel 本地编排器 · 唯一入口=行动面单会话面 · 固定对齐 `oc-cockpit` profile · 写权限只在确定性写路"
status: superseded
date: 2026-08-03
deciders: [founder, architect]
tags: [cockpit, bot, agent-relay, profile, function-calling, retire, action-plane, capability-gate, simplification]
decision: "座舱 Bot 的终态由两条规则完全决定,不设第三条。**规则①(分流)**:『这次操作需不需要判断?』—— 不需要(人已判断完,只差执行)走**确定性写路、零模型**;需要(开放式/要综合/要多轮/要执行)则**整句原样**经中继交给后台 Hermes。**规则②(写权限)**:**bot 永不执行业务声明写**,它只能把人**送到**既有确认门并**预填**(`ui.navigate` + 预填)。据此:①【退役 0079】删除 `cockpit/panel/src/bot/` 整棵(orchestrator/tools registry/router/provider/manifest/run-store/input/context/schema ≈ 2.3k 行)、`gate/persona.py::BOT_SURFACE`(其定义注释即『ADR 0079:Panel 专用 Function surface』)、以及 panel 自持的 LLM provider key(`OC_LLM_API_KEY` 从部署摘除)—— **座舱侧不再有任何一行 LLM 代码**;②【单会话面】三个会话面(`ChatRail` 常驻窄栏 452 行 / `ActionConversation` 260 行 / `AgentChat`)收敛为**行动面一个**,`ChatRail` 整个删除,故 action-plane §6『浮窗零写权限』这条边界由规则②结构性接管、不再需要两套代码;③【固定 profile】座舱中继**永远只发一个常量 profile `oc-cockpit`**(roster 新增,`hand: hermes` · `division: meta`),公网契约**删除** `profile`/`model`/`provider`/`toolsets` 四个自由字段 —— 它们此前是浏览器可自由指定的字符串(仅长度校验),与 `contract/consult.ts`『白名单是常量不是参数』铁律相悖;④【路由在脑侧不在座舱】`oc-cockpit` 不无所不能,它持 `profile_ask` **自动转交**给 A 类(零写工具)profile;座舱**不建第二个路由器**;⑤【下拉只放 B 类】profile 下拉是**逃生舱不是分诊菜单**,闭集构建期上架,只收**带写工具**的 meta profile(`team-builder`/`workflow-builder`/`infra-manager`/`info-interaction-officer`),A 类(`project-learner`/`oc-revolution`/`ambient-officer`/`team-consult`)**不进菜单**——它们该被自动转交;切 profile = **换会话**,不假装上下文连续;⑥【L1 兑现】`ActionFlowDescriptor` 补 `prompt`/`skill` 字段并加构建期断言(`runtime: agent` 必须有 `prompt`),因为编排器一删,『把 flow 编译成 prompt』那一环就没有落点;`ACTION_RUNTIMES` 语义从『哪台机跑 LLM』改为『要不要模型』(`deterministic | agent`)。"
why: "第一性:0079 立的是『Panel 按轮编译 Function Calling』,它的前提是『座舱要自己回答问题』。创始人 2026-08-03 推翻了这个前提 —— **后台拥有一切数据,座舱拥有的只是一张 60s 缓存的 metadata 投影**;让 panel 自建编排器去回答那类问题等于拿投影冒充真相,而且永远追不上后台的能力(shell/文件/MCP/子 agent 全在那边)。这个推翻此前只活在 `docs/design/3-surfaces/surfaces.md`(status: draft)与一份交接简报里,而 0079 仍挂 `accepted`/`superseded_by: null` —— **一份草稿在事实上推翻一篇正式 ADR,照 ADR 索引读会建错东西**,本 ADR 就是把它变成一次有署名的决定。选『两条规则』而不是逐条枚举,是因为 `action-plane.md §5.9` 已经把判据写死了:panel 的三类职责里**只有第三类(推理编排)该被替换**,前两类(读模型投影、写路/控制面)不变且**必须不变**,四条理由 —— partner scope 会失效(Hermes 不知道 partner 是谁,是安全回归不是取舍)、延迟差**一个数量级**、确定性动作不该过概率模型、双写路径让审计分叉。故『新增项目/新增 WorkItem』这类**不**路由给 profile:它们是人已判断完的操作,正解是直调 authority,不是『请 agent 帮我调一下』。至于 profile 该不该做成大总和:**profile 不是人格,是资源包**(SOUL+MEMORY+skills+sessions+凭证),把 `team_apply`+`wf_run`+对外发飞书/Notion+改 infra 全绑到同一个被公网文本驱动的身份上,等于拆掉 ADR 0075 铁律④那道能力闸 —— 而同步直调**没有卡那道 HITL 缓冲**,唯一能兜住注入的就是『被调 profile 根本没有写工具』这个结构事实(`project-learner` 的 roster 注释与 `profile_ask` 的启动期断言已经把它钉死)。反过来,把全部 meta profile 摊成下拉让人先选帽子,是把分类工作推给**带宽最贵的接收者**,且 meta 线按 `/brain profiles` 原话『会越来越长』,必然重演 action-plane §3.4 点名的菜单地狱。故取中间解:**转交是默认(系统比人清楚该问谁,roster 就是它的),下拉是逃生舱且只收带写工具的那一类** —— 后者天然有界,A 类怎么长都不进菜单。这个 A/B 之分不是新发明:`contract/consult.ts` 早就把 `CONSULT_PROFILES`(自动分诊可选)与 `MANAGEMENT_PROFILES`(founder 显式,不能由自动分诊选择)分开了,本 ADR 只是把后者显性化成 UI。"
design_refs: ["cockpit"]
project: "one-creator"
supersedes: ["0079"]
superseded_by: "0120"
depends_on: ["0037", "0072", "0075", "0079", "0082", "0083"]
---

<!-- ADR-STATUS-BANNER:START (auto, gen-adr-index.py) -->
> ⚠️ **历史决策,已被取代([0120](0120-three-usage-lines-and-resident-hermes-terminal-position.md))——不代表现行设计。** **现状真相在 `docs/design/`,别把本文当 live 约束**(ADR-0023:ADR 是按需查的档案,不是推理上下文;当时对、今天未必)。
<!-- ADR-STATUS-BANNER:END -->

# 0088. 座舱 Bot 终态:一条中继、一个会话面、一个常量 profile

> **一句话**:在「后台拥有一切数据、座舱只有一张 metadata 投影」的前提下,面对「panel 自建编排器
> 永远追不上后台能力、且三套会话面与两份互相矛盾的架构文字并存」,我们决定**退役 Panel 本地
> Function Calling 编排器、把座舱收敛成「确定性页面 + 一个经中继的 bot」、并让该 bot 固定对齐一个
> 新的 `oc-cockpit` profile**,放弃「继续把 panel 编排器做厚」与「捏一个无所不能的大总和 profile」,
> 以达成**座舱侧零 LLM 代码 + 能力闸不被拆 + 概念数下降**,接受**座舱失去「不经后台的秒级本地问答」**。

## 1. 两条规则(终态的全部)

> **规则①(分流)** 这次操作**需不需要判断**?
> 不需要(人已判断完,只差执行)→ **确定性写路,零模型**。
> 需要(开放式 / 要综合 / 要多轮 / 要执行)→ **整句原样**送后台 Hermes。
>
> **规则②(写权限)** **bot 永不执行业务声明写。**
> 它只能把人**送到**既有确认门并**预填**。

两条规则推导出整个架构,不需要第三条。

```text
座舱 = 四频道页面(确定性导航,零模型)
         +
       行动面 = 唯一的 bot
         ├── 问 / 让它干  ──▶ oc-cockpit profile(一条中继,一个常量 profile)
         └── 业务 button ──▶ 确定性写路(零模型;需澄清/草稿时走同一条中继)
```

### 1.1 三种「干」,只有一种回确认门

| 类型 | 例子 | 谁执行 | 依据 |
|---|---|---|---|
| ① 问 / 理解 | 「infra 现在什么状态」「这条 ADR 为什么这么定」 | `oc-cockpit` 直接答 | 读全图 |
| ② 让 OC 去执行 | 「跑一次项目体检」「拆个卡派给 architect」 | `oc-cockpit` 直接干(原生 shell/文件/子 agent/拆卡) | 它就是 orchestrator |
| ③ **改 OC 的声明** | **新增项目 · 新增 WorkItem** · 加角色 · 改 goal | **升到 button + 确认门** | `action-plane.md §5.9` 四条 |

③ 不路由给 profile,理由是 §5.9 已写死的四条:partner scope 失效 · 延迟差一个数量级 ·
确定性动作不该过概率模型 · 双写审计分叉。**bot 不是不管它们,是把你送到那个门并预填。**

## 2. `oc-cockpit` profile

### 2.1 它补的是一个空位

ADR 0037 立的模式是**一个交互面 ↔ 一个大脑侧 profile**(`/team consult` ↔ `team-consult`、
`/team discuss` ↔ `team-discuss`)。座舱是第四个交互面,**唯独它没有对齐的 profile**。补上即可,
不是新发明。

### 2.2 它与 `/brain` 的关系:后者降为它的薄入口

| | `/brain`(现状) | `oc-cockpit`(本 ADR) |
|---|---|---|
| 轴 | 第 4 轴**理解**,只读非功能 | **理解 + 执行** |
| 读者 | 操作**这只手**的人 | 座舱前的**创始人** |
| 视角 | 「OC 给**这只手**加了什么」 | 「OC **整体**现在什么状态、下一步该干什么」 |
| 住哪 | 投到手侧,**frontmatter 明写不进 Hermes** | **就在 Hermes 里** |
| 做事 | **永不做事** | 起 run · 拆卡派活 · shell/文件/子 agent |

`/brain` 结构上到不了这个位置,所以不是「扩展 /brain」。且 `/brain` 全文在反复叮嘱
「别背旧值」「以活工具面为准」——**静态文档必然漂移**;`oc-cockpit` 有活数据,该毛病结构上消失。
故后续 `/brain` 降级为薄入口、章节实时生成(不在本轮范围,记在 §6)。

### 2.3 知识面:索引 + 按需拉,不靠 prompt 塞

它要覆盖全部一级公民(五海拔 `使命/Area/Goal/Project/WorkItem` × 能力层 `Team/Infra`
× 横切承载 `Context/记忆/记录/语义卡`)。但**全量塞进系统提示 = 每轮烧几万 token 且必然过期**,
直接违反 CLAUDE.md 第一性(「给太多会在海量信息里捞不到最核心的意图、被淹没」)。

故 SOUL 只放三样:**概念轴地图 · 每类实体的真相源与读法 · 什么时候读哪个的判据**;
实体内容一律按需拉。这与「大脑当索引,不是仓库」的记忆分层原则**同构**。

### 2.4 能力面

```text
Hermes 原生   ── shell · 文件 · 子 agent · skill · 记忆 · 看板写(拆卡派活)
brain-mcp 面  ── 全部一级公民【读】工具 + profile_ask(转交)
                 ★ 业务声明【写】不给 —— 回 panel 确认门(规则②)
```

## 3. Profile 下拉:逃生舱,不是分诊菜单

### 3.1 判据 = 既有的能力闸

| 类 | 谁 | 座舱怎么接触 |
|---|---|---|
| **A · 零写工具** | `project-learner` · `oc-revolution` · `ambient-officer` · `team-consult` | `oc-cockpit` **自动转交**(`profile_ask`),人不用选 |
| **B · 带写工具** | `team-builder`(`team-ops.apply`) · `workflow-builder`(`wf_run`) · `infra-manager`(改 infra 声明) · `info-interaction-officer`(对外发飞书/Notion) | **显式下拉切换** |

B 类必须显式:让 `oc-cockpit` 自动转交给它们 = **LLM 决定把公网文本送进有写权限的身份**,
正是 `consult.ts` 铁律与 ADR 0075 ④ 要挡的。而**人手动切 ≠ LLM 选** —— 这个区分
`consult.ts` 早已存在(`CONSULT_PROFILES` 自动分诊可选 vs `MANAGEMENT_PROFILES`
「founder 显式管理闭集,不能由自动分诊选择」),本 ADR 只是把后者显性化成 UI。

### 3.2 三条纪律(防菜单地狱)

1. **闭集,构建期上架** —— 不许运行时增删(同 action-flow 铁律)。
2. **默认永远 `oc-cockpit`**,它是唯一不需要选的。
3. **只有 B 类进下拉;A 类不进** —— A 类塞进菜单等于把系统该干的活推给人。
   这条让下拉**天然有界**:A 类怎么长都不进菜单。

### 3.3 切换 = 换会话

profile 是资源包,memory/session 本来就分开。UI 必须明说,否则人会以为它记得刚才那段。

## 4. L1 ActionFlow 兑现 `prompt + skill`

`contract/action-flow.ts` 逐字写着 `L1 行动 ActionFlow 引导流程 = prompt + skill + 编排`,
但 `ActionFlowDescriptor` **没有 `prompt`/`skill` 字段** —— 那段 prompt 一直由 panel 编排器
隐式合成(`ACTION_FLOW_CATALOG.find(...).tools` → manifest → SYSTEM)。**编排器一删,
这一环就没有落点**,故本 ADR 一并补上:

- 加 `prompt?: string` 与 `skill?: string`;
- 构建期断言(同铁律①形式):`runtime` 为后台档且无 `prompt` → 报错;反向亦然
  (零模型档带了 `prompt` = `runtime` 标错)。**本轮即落**,好处是届时退役变成**纯删除**:
  catalog 里每条后台行动都已自带 prompt,不必在拆编排器的同时补内容。
- `ACTION_RUNTIMES` 语义改为 **`deterministic | agent`**(「要不要模型」),
  原 `panel | hermes`(「哪台机跑 LLM」)在座舱零 LLM 之后已无意义。
  ⚠️ **但改名刻意与退役(§6 步骤)同批落地,不在本轮改**,两条理由:
  ① 编排器还在跑,`panel` 这个值**今天仍然是真的**,提前改名等于换个方向说假话;
  ② 该枚举被 `contract/session.ts` 复用,而私域 `native/sessions` 的闭集是
  `("panel","hermes") else "panel"` —— 一个**静默回落**。单改 TS 侧会让所有会话被悄悄存成
  `panel`、读回来又不在闭集里,正是本仓 2026-08-03 刚付过一次代价的那类跨语言漂移
  (见 ADR 0088 同日的 `message.delta` 事件)。改名要**两侧同批 + 迁移存量行**。

安全上这是免费的:契约已写死行动**不可运行时增删改**(「能运行时注册行动 = 任意 prompt 注入面」),
闭集 + 构建期上架,加字段不扩攻击面。

> **本轮不定**:高频主动 action 的**具体清单**与各自 prompt 内容。那是内容会一直长,
> 与结构解耦;结构(本节)现在定,省一轮返工。

## 5. 后果

### 好

- **座舱侧零 LLM 代码**;panel 退回三件本分:读模型投影 · 确定性写路 · 鉴权配额审计。
- **净删约 2.7k 行**(`panel/src/bot/` ≈ 2.3k + `ChatRail` 452),少一个 provider key、少一份配额。
- **概念数下降**:三个会话面 → 一个;`BOT_SURFACE` 退役;「升舱」概念随 `ChatRail` 删除一并消失。
- 两份互相矛盾的架构文字(0079 vs agent-relay §0)归一。

### 坏 / 代价

- **失去「不经后台的秒级本地问答」**。所有问答至少一跳中继;Gateway 不可达时座舱**只能明说不可达**
  (agent-relay §0 硬要求:**不得降级成本地假答**)。这是知情取舍。
- **对后台可用性的依赖上升**:后台挂 = bot 整个不可用(此前 panel 本地还能答一点)。
- `oc-cockpit` 是新 profile,其记忆与判断质量需要一段真实使用期才能校准。

### 前置(不是可选)

- **中继必须先有可复核的跑通证据**,否则会造出「旧链路已拆、新链路未通」的空窗。
  剩余两条见 `docs/handoff/2026-08-01-hermes-gateway-probe/003-dev-brief.md`。
- **`records_sweep` 必须先能按来源(座舱 vs 本地)识别并清理 `profile_ask` 产生的 profile 记忆。**
  ADR 0075 ⑤ 的三层缓解里 ③ 定期清理**至今待做**(见 `docs/TODO.md`),而本 ADR 的自动转交 +
  下拉会**放大**座舱→profile 的调用量。故该条从「待做」升为**前置**。

### 后续动作(记账,不在本轮)

- `/brain` 降级为薄入口,直连 `oc-cockpit`,章节实时生成。
- 高频主动 action 清单与各自 prompt(§4 末)。
- `action-plane.md` §5.10/§6/§9 与 `agent-relay.md` §7 的重叠段合并去重。
