# 记忆横切面 —— 意图与目标(讨论用,尚未实现)

> **这份文档给谁**:未来讨论"记忆这一层怎么建"的人(创始人 + architect)。
> 它**不是实施规格** —— 形态未定,写规格为时过早。它只把**意图、目标、已知约束、现状缺口、未决点**
> 一次说清,免得下次讨论从零开始。
>
> **状态**:概念层已给它命名并标"待建"
> ([`docs/design/1-citizens/citizens.md`](../design/concept-hierarchy.md) §2),实现整体延后。
> 当前卡在哪见 [`docs/TODO.md`](../TODO.md)。
>
> **创始人 2026-07-27 定的方向**:双源(bot 交互 + cron 对项目采集)· 分级(默认落 runlog,经门上浮为记忆)。

---

## 一、意图:为什么必须有这一层

### 1.1 使命层的理由

CLAUDE.md 的使命段里只有一处提到"复利":

> **"复利仍在,但复利的是**被管理好的上下文**。"**

**记忆就是那个被复利的东西。** 没有这一层,整台上下文编译器每次都是无状态的 ——
编译完就扔,下一次从头再来。

### 1.2 概念层的位置

按 [`concept-hierarchy.md`](../design/concept-hierarchy.md),三个实体海拔向上溢出成**消息**
(注意力外显),向下沉淀成**记忆**(上下文复利)。**一出一进,两个横切面,都不持真相。**

```
              ┌──────── 消息(向上 · 瞬时 · 给人看) ────────┐
              └──────────────△───────────────────────────┘
   领域 ──────▶ 目标 ──────▶ 项目 ──────▶ 能力
              ┌──────────────▽───────────────────────────┐
              └──────── 记忆(向下 · 累积 · 给未来编译用) ──┘
```

消息已建,记忆没有 —— **这个横切面现在是空的一半。**

### 1.3 三条硬证据:它是缺的,不是想加的

1. **私域快照里有,编译到人分辨率时被整个丢掉。**
   `oc-cockpit/contract/snapshot.ts` 的 `BrainSnapshot` 有一等键
   `learning: { memory: IndexEntry[]; notebook: IndexEntry[] }`;
   而 `CockpitSnapshot`(read-model)**没有任何对应字段**。
   讽刺的是该文件的注释自己写着:两者之间的转换发生在 `panel/src/project.ts`,
   "**那里正是『上下文编译』发生的地方**"。**编译器把自己的产出扔了。**

2. **`memory` 是可写意图的一等 target,却不是任何频道。**
   `dumper/intents.py` 的 `TARGETS = ("memory", "team", "project", "goal")`。
   → **座舱能写记忆,但没有一处能看记忆。** 这是五频道里唯一的写读不对称。

3. **双向 bus 的 scope 恰好是 `team + memory`**(ADR 0063 裁决 E)。
   两者在跨域协议里是平级的两个对象;team 有频道,memory 没有。

---

## 二、目标:要达成什么

### 2.1 双源(创始人 2026-07-27 原话)

| 源 | 内容 | 触发 |
|---|---|---|
| **① bot 交互** | 座舱对话过程中产生的东西 | 每次会话 |
| **② cron 对项目采集** | 周期性从项目跑出来的实况里提炼 | 定时 |

### 2.2 分级:默认 runlog,经门上浮

```
runlog(无门槛全收 · 不进系统提示注入 · 自动 git)
   │
   ├── 门:只有"会改变未来跨任务决策"的才上浮
   ▼
记忆(有界精选 · 每轮注入系统提示 · 有字数上限)
```

这条**与 CLAUDE.md 的记忆分层教条一字不差**:

> "大脑记忆…是**有界、精选**的快照…只放:跨项目长期有效的高层事实、用户画像、全局约定,
> 以及**指针**…只有『会改变未来跨任务决策』的高价值结论才**上浮**进大脑。"

**分级不是新发明,是把已经写在纲领里的纪律落成机制。**

### 2.3 副作用收益:缓解一条已知的记忆污染

ADR 0075 §6 已指出:`profile_ask` 的每次调用都会写进该 profile 的记忆,且
**CLI 没有 skip-memory 开关,关不掉**。三层缓解是 ① 能力闸 ② SOUL 写死 ③ 定期清理。

分级落地后天然多一层:**公网来源的内容默认只进 runlog,不进记忆** ——
攻击者即使污染了 `verbatim`,脏数据也停在归档层,不进注入层。

> ⚠️ 在分级建起来之前,这一层缓解**不存在**。当前依赖的是 ②③ 两层,
> 而 0075 自己说过"prompt 纪律挡不住提示注入,能力闸能"。见 TODO 里的相关条目。

---

## 三、已知前置与硬约束(讨论时不要绕过)

### 3.1 ⚠️ 硬前置:cron 必须先可观测

`docs/design/7-selfcheck/learning.md` 记着一次实证:

> 2026-07-02:原生 cron 调度器 6-23 起停摆 → deposit 队列(`.reflux/pending.md`)
> **只进不出 10 天、39 条积压**;同期 hermes-home 每 10 分钟备份 commit 一并停 ——
> "没学到东西"和"学习环坏了"**外观一致**,无人知。

→ **任何靠 cron 产记忆的东西上线前,那个 cron 必须先进 `infra/system.yaml` 并被 `doctor` 检查。**
不做这条就是重蹈覆辙。这是本层的第一个门,不是可选项。

### 3.2 runlog 不进系统提示注入

`MEMORY.md` / `USER.md` 每轮注入系统提示、有字数上限,是**精选层**。
runlog 是无门槛全收的**归档层**,量级完全不同,混进注入会挤爆预算。

### 3.3 出境纪律不动

`dumper/whitelist.py` 的硬规则:「只带索引,不带正文 —— memory / notebook / team 只出名字与时间,
**绝不出正文**」。记忆切面接进 read-model 时**只出索引与计数**,这条一个字不改。

### 3.4 `USER.md` 手/agent 绝对禁写(ADR 0021 红线)

分级机制的上浮门**不得**把任何东西写进 `USER.md`。

---

## 四、现状缺口(事实清单)

### 4.1 已实现的四条产生路径

| 路径 | 落点 | 触发 |
|---|---|---|
| `learn_deposit` | `projects/<slug>/memory.md` + `.reflux/pending.md` | 人/手明确上报 |
| `oc-reflux-reflect.py` | 各 role profile 的 `skills/` | 周 cron |
| `ingest_adr` | 项目记忆的 `## ADRs` 段 | CC 读 ADR 时调用 |
| 公网 memory 意图 | 项目记忆(scope 限 project) | 座舱提交 |

### 4.2 未实现的

- **runlog-export** —— CLAUDE.md 曾声称 `runlogs/`(自动抽取 + 自动 git)存在,
  **代码里查无此物**;已于 2026-07-27 改标"待建"(ADR 0076 配套)。
- **记忆切面接进 read-model** —— `CockpitSnapshot` 无任何记忆字段(见 §1.3)。
- **上浮门** —— 现有 promote 线(`learn_deposit` → `pending.md` → 周 reflect → promote)
  是**学习漏斗**,不是**记忆分级门**;两者形状相似,可复用但不等同。

---

## 五、未决(留给下次讨论)

1. **独立 tab 还是横切?**
   - PAI/LifeOS 做成独立的 Knowledge 路由(还配了 Knowledge Graph)。
   - 本文倾向**横切**:它不回答"我能/我在/我为什么"型问句(五频道的轴),
     且没有独立真相源(项目记忆归项目、全局记忆在 hermes-home)。做成域立刻是第二真相源。
   - 但"看记忆"确实需要一个落点 —— 横切面的 UI 形态未定。
2. **runlog 的 schema 与触发机制** —— hook / 定时 / event-driven?一条 runlog 长什么样?
3. **上浮门是人工策展、机械规则、还是 LLM 判?**
   参考:ADR 0052 的 LLM 五维质量门至今留 backlog,现有 promote 门只有安全 regex 否决 + 人审。
4. **是否扩 ADR 0074 的 `project-learner`** —— 它现在只产**建议**(给人看);
   要不要加一路产**结论**(沉淀成 runlog → 经门 → 记忆)?
   它的 `checkup.py` 是纯派生器(读快照九源,零新采集器),这条扩展不破 glue-only。
5. **形态参考**:PAI 的 Memory 三层(Session 30 天原始全收 → Work 结构化含 ISC →
   Learning 含 FAILURES/SYNTHESIS/SIGNALS)与本文的两层(runlog → 记忆)差一层。
   要不要中间那层"结构化的工作记忆"?

---

## 六、相关

- 概念层定位:[`docs/design/1-citizens/citizens.md`](../design/concept-hierarchy.md) §2(两横切)
- 现有学习环:[`docs/design/7-selfcheck/learning.md`](../design/learning-loop.md) ·
  [`docs/design/learning-lines.md`](../design/learning-lines.md)
- 记忆污染威胁模型:[ADR 0075](../adr/0075-cockpit-bot-synchronous-profile-ask-capability-gate.md) §6
- 出境纪律:[`docs/design/cross-domain-data-plane.md`](../design/cross-domain-data-plane.md)
- 纲领:[`CLAUDE.md`](../../CLAUDE.md) 记忆分层段
