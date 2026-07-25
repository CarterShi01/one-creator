---
id: "0068"
title: "Infra 能力注册表:五桶产能视角(category/domain)extends system.yaml,双读面永不合并"
status: accepted
date: "2026-07-26"
decision: "把 `infra/system.yaml`(ADR 0058 的五层拓扑清单)升级成**同时服务两个正交组织维度**的能力注册表:
①拓扑视角(现有 `layer` + `doctor` + `gen-system-view.py`,给 doctor/恢复用,不动)、②新增的**产能视角**——
每条组件加 `category ∈ {machine, hardware, agent, mechanism, account}`(五桶,封闭集,additive);
`category: mechanism` 的条目再加 `domain ∈ {scheduling, knowledge-storage, io-access, routing,
runtime-substrate}`(机制内功能域,前期写死不做可配置,含新增的 `runtime-substrate` 兜底 brain 核心运行时/
宿主容器引擎这类'其余机制隐式坐落其上'的条目);`doctor.check: declared` 且无自动化核验手段的硬件/账号条目
加自由文本 `presence` 字段表达存量状态。新增 `infra/ops/infra_view.py` 作为按 category(+domain)分组的
声明读面,直接 `import doctor.run_check` 复用检查逻辑、不改 `doctor.py`/`gen-system-view.py`。同时摸排现有系统,
把五桶实体(CC/Codex 作为'手'、windows-vps/北京公网机作为'机器'、TicNote 录音笔作为'硬件'、
router-config/lark 凭证作为'账号')**填进 `system.yaml`**(现有 28 条组件加字段,零改动其余内容;
新增 6 条五桶实体,其中数据不全的用 `presence: TODO(创始人确认)` 显式占位而非编造)。"
why: "ADR 0065 把 cockpit 顶层重组成四频道,其中『基础设施』频道要回答『我能调动什么』,按五桶
(机器/硬件/手/脑的机制/账号)+ 机制内四个功能域组织,给创始人一瞥;但 `system.yaml` 现有的 `layer`
字段是**拓扑视角**(给 doctor/恢复用,按 L0 宿主 → L4 数据分层),两者是 ADR 0065§『一实体多切面』
讲的两个不同问句、不能合并进一棵树——`category`/`domain` 必须是**叠加在同一份声明上的第二组正交字段**,
而不是重新建一份清单(违反『system.yaml 单一声明源』)或者改写 `layer`(会连带打乱 doctor 的检查分组、
违反 ADR 0058 硬约束)。选 additive 新字段 + 只读的新声明脚本(`infra_view.py`)而不是就地扩写
`gen-system-view.py`,是因为拓扑读面(给 doctor/裸机恢复用)和产能读面(给 cockpit 一瞥用)的消费者、
更新频率、展示形态都不同,硬塞进同一个生成器会让两条关注点纠缠,复用 `doctor.run_check` 而非拷贝
检查逻辑,避免以后两处检查分叉。"
design_refs: ["system-topology"]
deciders: [founder, architect]
project: "one-creator"
tags: [architecture, infra, capability-registry, cockpit, system-topology, glue-only]
depends_on: ["0058", "0065"]
related_to: ["0055"]
supersedes: null
superseded_by: null
kanban: ""
---

# 0068. Infra 能力注册表:五桶产能视角(category/domain)extends system.yaml

> **一句话(Y-statement)**:在"ADR 0065 给 cockpit 基础设施频道定了五桶(机器/硬件/手/脑的机制/账号)+
> 机制内四功能域的产能视角,但 `infra/system.yaml`(ADR 0058)现有字段全是给 doctor/恢复用的**拓扑视角**
> (`layer`)"的背景下,面对"另建一份产能清单 / 把 `layer` 改造成兼职产能字段 / 在同一份声明上叠加一组
> 正交的新字段"三条路,我们决定**第三条**:加 `category`(五桶)+ `domain`(机制内功能域,新增
> `runtime-substrate` 兜底 brain 核心运行时)+ `presence`(declared 条目的自由文本存量态)三个 additive
> 字段,现有条目内容一字不改;新增 `infra/ops/infra_view.py` 作为产能视角的声明读面,`import doctor`
> 复用检查逻辑;同时摸排补全五桶实体,以达成**同一份 `system.yaml`、两个读面各投各的、doctor 漂移检测和
> `gen-system-view.py` 拓扑全景零改动**,接受**数据不全的新条目(北京公网机接入方式、TicNote 在手状态、
> lark 凭证有效期、model provider 额度清单)先用 `presence: TODO(创始人确认)` 占位、留给创始人补真实数据**
> 的代价。

## 为什么 / 取舍

**问题结构**:ADR 0065 定了 cockpit 四频道,基础设施频道的组织轴是"五桶 × 机制内功能域"(产能视角);
但这批实体已经在 `system.yaml` 里按"五层拓扑"(`layer`,给 doctor/恢复)声明过一次。ADR 0065 §『一实体
三切面』的原则是"同一批原子,`system.yaml` 存一次,两个读面各投各的",故这不是新建清单的问题,是**加哪些
字段、字段是否复用现有值**的问题。

| 选项 | 为什么不 |
|---|---|
| C(选中)additive 新字段(`category`/`domain`/`presence`)+ 独立读面 `infra_view.py` | — |
| A 另建 `infra/capability-registry.yaml` 单独一份清单 | 违反"system.yaml 单一声明源";同一批实体两处声明,漂移风险(改一处忘另一处) |
| B 把 `layer` 直接映射/复用当 `category` | `layer`(五层拓扑)和 `category`(五桶产能)是两个不同的问句轴,值域对不上(如 `router-config` 是 `layer: data-store` 但 `category: account`;`playwright-mcp` 是 `layer: compose` 但 `category: agent`)——硬映射会两头都不准 |
| D 功能域直接复用 `area` 字符串、读面内置映射表 | 创始人拍板要更显式的 `domain` 字段(2026-07-26 讨论),且 `area` 现有取值(如 `brain`)本就不精确对应四个功能域,靠映射表猜会比显式字段更脆 |

**五桶(`category`)为什么是这五个英文 key**:`machine`(能调动的机器/计算节点)· `hardware`(物理设备)·
`agent`("手"——CC/Codex 这类执行 engine,产能存在与角色/经验分开管,后者仍在 `team/core/hands.yaml`,
`declared_in` 联邦指针指回去,不复制)· `mechanism`(脑的机制)· `account`(账号/凭证/额度)。用英文 key
与既有 `layer` 字段(`host/compose/in-container/remote-node/data-store`)风格一致。

**`runtime-substrate` 为什么要新增第五个功能域**:brain 核心运行时(`hermes-agent`/`brain-mcp`/
`brain-mcp-orchestrator`)和宿主容器引擎(`docker-daemon`)不是"调度编排"也不是"知识存储"——它们是
其余机制隐式坐落其上的基底本身。硬塞进现有四域会让分类失真;新增一个域,代价是打破"前期写死一套"的
表面严格性,但换来分类真实(2026-07-26 创始人拍板"按推荐的来")。

**`presence` 为什么是自由文本而非受控枚举**:硬件/账号的存量态(在不在手上/额度够不够)目前只有创始人
本人知道真实情况,自由文本让登记这件事零门槛(不用先定好枚举值),后续如果 cockpit 要做状态图标可以再从
文本收敛成枚举——先自由文本不是偷懒,是"数据先进来,结构后收敛"(2026-07-26 创始人拍板)。

## 后果

- **好**:cockpit 基础设施频道有了直接可读的 `infra_view.py`;拓扑读面(doctor/`gen-system-view.py`)
  零改动、零回归风险(现有 28 条组件只加字段,原有 key 一个没改);五桶实体摸排补全(CC/Codex/机器/硬件/
  账号各类空白格填上,即使部分是占位);双组织维度的原则(ADR 0065)在 infra 内部第一次落地验证。
- **代价 / 边界**:6 条新增条目里 4 条(`beijing-public-host`/`ticnote-recorder`/`lark-credentials`/
  `model-provider-quota`)数据不全,`presence` 写的是 `TODO(创始人确认)` 占位而非真实状态——这些条目的
  `critical`/`recovery.how` 也是保守占位,**不代表真实运维承诺**,创始人补完数据前不能拿它们做恢复演练
  的依据。`domain` 到 `mechanism` 条目的映射(如 `otel-ingest`→`io-access`)有几处是"最像哪个选哪个"的
  判断,不是契约明文点名,后续如果发现分类别扭可以再调(additive,不破坏性)。
- **后续动作**:创始人补全 4 条 TODO 占位条目的真实数据(北京公网机 runbook、TicNote 在手状态、lark 凭证
  有效期、model provider 额度清单);cockpit 侧接 `infra_view.py` 的 dumper 适配器不在本 ADR 范围
  (归 oc-cockpit 线)。改的设计章节:`docs/design/system-topology.md` §6(新增,产能视角段落)。

## Verification

- `python3 infra/ops/doctor.py --selftest` 全绿(拓扑检测逻辑零改动)。
- `python3 infra/ops/gen-system-view.py` 幂等生成,34 组件(28 现有 + 6 新增)全部出现在对应 `layer` 分组,
  无解析异常。
- `python3 infra/ops/infra_view.py` 按 `category`(+`domain`)分组打印全部 34 个能力原子;`--json` 输出
  合法 JSON,`buckets` 覆盖 `machine/hardware/agent/mechanism/account` 五桶。
- `infra/system.yaml` 现有 28 条组件的 `name/layer/area/declared_in/critical/doctor/recovery` 字段
  逐条比对迁移前后一致(仅新增 `category`/`domain` 键)。
