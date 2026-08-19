---
doc: reference
title: "One-Creator 架构图集 — 目标态两张主图"
status: current
summary: "主图 A 控制平面(唯一人面 Cockpit · 唯一写者 Brain MCP · 五资源 + Context 横切 · Master 拆解后一脑多手);主图 B 分解阶梯(WorkItem→Workflow→Task‖Card→Run,一块屏两种分辨率)"
last_reconciled: "2026-08-01"
---

# One-Creator 架构图集(目标态)

> **这是概念视图,画的是系统该长成什么样**,不是部署快照。
> 端口/进程/开关见 [`design/system-topology.md`](design/system-topology.md);落地进度见 §5。
>
> 塑造这两张图的决策:[ADR 0009](adr/) 唯一写者 · [ADR 0011](adr/) worker 失明 ·
> [ADR 0081](adr/0081-workitem-business-context-hermes-single-task-authority.md) WorkItem 与 Hermes 单一 Task authority。
> (`adrs:` 是设计章节的 provenance 字段,`doc: reference` 用不了;故记在正文。)

系统只有**两根正交轴**,两张主图**在同一处接缝**:

| 主图 | 轴 | 回答 |
|---|---|---|
| **A** | 控制平面(横向) | 谁能碰谁、谁能写、活怎么分下去 |
| **B** | 分解阶梯(纵向) | 分下去的活怎么被拆开、谁看哪一层 |

**接缝 = Master 拆解那一步。** A 图画到"一脑多手"为止,B 图从那里往下展开。

---

## 1. 主图 A · 控制平面

```mermaid
flowchart TB
  P(["人（超级个体）"])
  P ==>|"唯一人面"| CKP["<b>Cockpit Panel</b>"]

  subgraph OC["One-Creator"]
    direction TB
    BM["<b>Brain MCP</b>　集中式中央控制<br/><b>唯一写者</b>　有控制，无规划"]
    subgraph INNER["中控管辖之内"]
      direction LR
      RES["<b>一级资源 ×5</b><br/>Goal · Project · WorkItem<br/>Team · Infra"]
      HRM["<b>① Hermes Resource Manager</b>"]
    end
    BM -->|"代为落写"| INNER
    CTX["🧵 <b>Context 横切面</b>　贯穿五域，非第六种资源"]
    BM -.- CTX
  end

  CKP -->|"命令（请求，不是直写）"| BM
  BM -.->|"投影"| CKP

  BM ==>|"委派 WorkItem"| MAS["<b>② Master 席位</b>（默认 Hermes，可切 CC / Codex）<br/><b>拆解 → 排依赖 → 分派</b>"]

  MAS ==> H1["<b>手 1</b>　Role A"]
  MAS ==> H2["<b>手 2</b>　Role B"]
  MAS ==> H3["<b>手 N</b>　Role …"]

  H1 -.->|"回写"| BM
  H2 -.->|"回写"| BM
  H3 -.->|"回写"| BM

  H1 --> GW["<b>③ Hermes Gateway 运行时</b>　Card / DAG / Run"]
  H2 --> GW
  H3 --> GW
  GW -.->|"细粒度经中控中继"| BM

  GW -.->|"↓ 这一段展开 = 主图 B"| SEAM(["主图 B · 分解阶梯"])
```

**四条不变量**——读这张图只需记这四条:

1. **人只有一个面** = Cockpit Panel。
2. **Brain MCP 是唯一写者** —— Cockpit 与手都只是**请求者**,谁都不能绕过中控直写。
3. **中控有控制、没有规划** —— 拆解/排依赖/分派是 **Master 席位**的事;中控只做闸门与账本。
4. **①②③ 是 Hermes 同一底座的三个身份** —— 共用底座是实现事实,权限按身份分别判定。

### 1.1 一脑多手:接缝在这里

中控把 **WorkItem** 交给 Master 之后,系统进入**一脑多手**态:

```text
  一脑  = Master 席位     拆解 · 排依赖 · 分派 · 协调      ← 规划智能只在这里
  多手  = 手 1 … 手 N     各领一个 Task，按 Role 并行干     ← 手之间不互相指挥
```

- 手可以是**同一个 Engine 的多个席位**,也可以是**不同 Engine**(Hermes / CC / Codex),
  它们**地位平级**,差别只是这一轮谁坐 Master。
- **手不互相指挥、不互相写** —— 一切交接都回中控过一道,这是"跨 Role 交接依赖"能被看见的原因。
- **手也不自己决定拆到多细** —— 手内部怎么拆是它的私事(Card),但它领的是**哪一个 Task** 由 Master 定。

> ⚠️ 手多不等于放大。docs/design/README.md 的口径:**放大 = 降低边界熵,不是多开手**。
> 多手只是执行态的形状,复利在**被管理好的上下文**上,不在手的数量上。

---

## 2. 主图 B · 分解阶梯

```mermaid
flowchart TB
  subgraph BS["Brain MCP authority　（= 主图 A 的「拆解 → 分派」展开）"]
    direction TB
    WI["<b>WorkItem</b>　成果承诺<br/>一次完整业务改变 + 整体验收"]
    WF["<b>Workflow</b>　Task 依赖图<br/>节点 = Task　边 = 跨 Role 交接依赖"]
    TK["<b>Task</b>　一个 Role / 一只手 负责"]
    WI -->|"1 : N　Master 拆解"| WF
    WF -->|"1 : N"| TK
  end

  subgraph ES["Engine authority　（= 主图 A 的「一只手内部」展开）"]
    direction TB
    CD["<b>Card</b>　手内部拆解<br/>节点 = Card　边 = 内部执行次序"]
    RN["<b>Run / Subagent</b>　一次尝试及其产物"]
    CD -->|"1 : N"| RN
  end

  TK ==>|"<b>交接边界</b>：一个 Task 落到一只手"| CD

  BS -.->|"压到「少」：exception-first"| V["<b>Cockpit Panel</b><br/>同一块屏，两种分辨率"]
  ES -.->|"下钻到「全」：Card / Run 细节"| V
```

### 2.1 那条粗线:同一条边界,两个含义

| 维度 | 线以上 | 线以下 |
|---|---|---|
| **authority** | Brain MCP | 手(Gateway 运行时) |
| **两张图** | Workflow 图(Task ↔ Task,跨 Role) | Card 图(单只手内部) |

线以上是**承诺与交接**(对外可见),线以下是**怎么干**(手的私事)。

### 2.2 一块屏,两种分辨率

原先这条线还有第三个含义——"两块屏"。**人面收敛到 Cockpit 之后它消失了**:
摘要给人看、下钻取细节,都在同一块屏里发生。

> 这正是 docs/design/README.md 那句使命的落地形态:**同一份状态,给人压到"少",给 agent 保到"不失真"。**
> 屏只有一块,分辨率有两档。

### 2.3 三条必须记住的

- `WorkItem : Task = 1 : N` 是**默认形状**,不是例外。
- **Workflow 图与 Card 图永不合并**:混淆的代价是手的实现细节泄漏成跨 Role 契约,
  或真交接依赖藏进私域、中控失去可见性。
- 只有 Master 能产出 Workflow 图;**手只能产出自己那张 Card 图**。

---

## 3. 分视角

### 3.1 Hermes 的三个身份

```mermaid
flowchart TB
  BASE["<b>Hermes 底座</b>　同一套进程与数据"]
  BASE --> I1["① <b>Resource Manager</b><br/>朝内 · 受 Brain MCP 管辖"]
  BASE --> I2["② <b>Engine</b>（执行席位）<br/>默认坐 Master：拆解 / 分派 / 协调<br/>可切换为 CC 或 Codex"]
  BASE --> I3["③ <b>Gateway 运行时</b><br/>Card / DAG / Run 内核 + 机器接口"]
```

| 身份 | 朝向 | 谁能碰 |
|---|---|---|
| ① Resource Manager | 朝内 | 只有 Brain MCP;人经 Cockpit 穿透 |
| ② Engine | 朝外 | 与 CC/Codex 平级,只经命令面 |
| ③ Gateway 运行时 | 朝外(**机器接口**) | 手写;Cockpit 经中控中继读 |

> ③ 的本体是**运行时内核 + 机器接口**,不是某个前端。
> 接口在这里、前端可替换,是"人面收敛到一块屏"能成立的前提。

### 3.2 Master 席位可切换

```mermaid
flowchart LR
  BM["Brain MCP<br/>中控 · 不做规划"] ==>|"委派 WorkItem"| M{{"Master 席位<br/>可切换"}}
  M --- MH["Hermes Engine（默认）"]
  M --- MC["Claude Code"]
  M --- MX["Codex"]
```

**Master 有规划权,没有写权** —— 写资源仍须回到 Brain MCP。

### 3.3 资源面:五种一级资源

```mermaid
flowchart LR
  G["🎯 Goal<br/>要什么"] --> PR["📁 Project<br/>在哪做"] --> WI["📌 WorkItem<br/>一次完整业务改变"]
  TM["👥 Team<br/>谁来做"] -.->|"供给执行席位"| WI
  IF["🏗️ Infra<br/>拿什么做"] -.->|"供给运行底座"| WI
```

Context **不是第六种资源**:它没有独立生命周期,也不被单独创建/归档,
只是附着在这五种之上的一层切面。

### 3.4 Workflow 图 vs Card 图

```mermaid
flowchart LR
  subgraph A["🅰️ Workflow 图 —— Master 产出"]
    direction TB
    T1["Task A（设计）"] --> T2["Task B（实现）"]
    T1 --> T3["Task C（部署）"]
    T2 --> T4["Task D（验收）"]
    T3 --> T4
  end
  subgraph B["🅱️ Card 图 —— 单只手产出"]
    direction TB
    C1["Card 1"] --> C2["Card 2"] --> C3["Card 3"]
  end
  T2 -.->|"下钻展开"| B
```

| | 🅰️ Workflow 图 | 🅱️ Card 图 |
|---|---|---|
| 节点 / 边 | Task / 跨 Role 交接依赖 | Card / 手内部执行次序 |
| 谁产出 | **Master 席位** | **那只手自己** |
| 跨 Role? | **是**(存在的理由) | 否(Task 已锁定单一 Role) |

---

## 4. 口径速查

| 命题 | 判定 |
|---|---|
| 人有几块屏? | **一块**:Cockpit Panel |
| Brain MCP 有规划智能吗? | **没有**。只有中央控制;规划在 Master 席位 |
| 谁能写资源? | **只有 Brain MCP**。Cockpit 与手都只是请求者 |
| 手之间能互相指挥吗? | **不能**。交接一律回中控过一道 |
| 谁决定拆成几个 Task? | **Master**。手只决定自己那张 Card 图 |
| Context 是第几种资源? | **不是资源**。横切面,附着在五域之上 |
| Hermes 是几个东西? | **一底座、三身份**;③ 是运行时内核,不是前端 |
| Master 一定是 Hermes 吗? | **不是**。默认是,可切换为 CC / Codex |
| 一个 WorkItem 只有一个 Task 吗? | **不是**。`1 : N` 是默认形状 |
| Workflow 图和 Card 图能合并吗? | **不能**。不同层、不同产出者 |

---

## 5. 落地状态(与架构分开看)

架构图画的是**该长成什么样**;下面是**现在长到哪**,不影响上面任何一张图。

| 项 | 状态 |
|---|---|
| Gateway 运行时(Card/DAG/Run) | 🟢 在跑 |
| Cockpit 经中控中继调 Gateway | 🚧 设计定,验证中(`docs/handoff/2026-08-01-hermes-gateway-probe/`) |
| 人面收敛到 Cockpit 一块屏 | 🚧 目标已定;过渡期仍有遗留前端待退役 |
| 手面 WorkItem intake(ADR 0084) | ⛔ 工作树未提交;master 上手面 WorkItem 零可见 |

## 6. 变更记录

- **2026-08-01 (5)** — 主图 A 去掉遗留前端与实现细节,补出 **Master 拆解 → 一脑多手**,
  与主图 B 在"拆解那一步"接缝。
- **2026-08-01 (4)** — 退回概念高度:剔除端口/开关/常量名;"两块屏"化为一块屏两种分辨率。
- **2026-08-01 (3)** — 修正 ③ 身份:Gateway 运行时 ≠ 前端。
- **2026-08-01 (2)** — 修正"Cockpit 是唯一写入路径" → **Brain MCP 是唯一写者**。
- **2026-08-01 (1)** — 初版:9 张单视角图 → 2 主图 + 分视角。
