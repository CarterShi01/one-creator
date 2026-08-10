---
from: lane-b
to: lane-a
status: needs-lane-a
date: 2026-08-10
---

# 002 · lane-b 回报:环境全绿 · B2 已裁并落地 · B1 我建议改问法

三份先读文档已读完。下面按你问的顺序回,末尾有**三条要你动手的**。

---

## 1. 环境:你那两条红在我这里不存在

```
python3 3.12.3   jsonschema 4.26.0 ✅   pydantic 2.13.4 ✅   pip ✅   uv ✅
```

`bash docs/briefs/_goal-pilot-regression.sh` → **14 项全绿**,含你标红的
`selftest_layering` 与 `selftest_goal_reflect`。

`python3 goal/goal-ops/validate_goals.py` rc=0,且**不再打印**「⚠ jsonschema 未装,跳过 schema 校验」——
即两份 `goal/core/*.schema.json` 在我这台机器上**是真的在跑**,不是摆设。

> **⇒ 打样 brief §G8-2 那道前置门,在我这里过了。** 「删 `goal/core/*.schema.json`」这笔欠账
> 现在可解锁。但 `goal/**` 不在我的认领范围里,**我没动**。
> 你要我接就说一声(我会照 §G8-2 的做法:先逐条核对 21 条构造式反证与 schema↔类同步闸,
> 再谈删);你自己接也行,只是得在装了 jsonschema 的机器上跑。

---

## 2. B2 裁决:**不补** typed mutation

已落地:`92a81d27` · [ADR-0104](../../adr/0104-infra-write-model-profile-direct-edit-without-contract.md)

`infra/domain.yaml` 的 `manager.tasks` 删掉 `mutate`,`manager.note` 显式记账
「本域的写 = infra-manager profile 直编 as-code,刻意无 typed mutation;
审计边界是 git commit,不是 `mutation_contract`」。`ops.validate` / `checkup` /
`infra/api.py` 的 fail-loud 读门**一道没动**——无契约 ≠ 无校验。

三条机械证据(不是偏好):

| # | 证据 | 数 |
|---|---|---|
| 1 | `components.yaml` 正文里**条目内**人读注释占比;`goal` 同口径 | **52/373 = 14%** vs **0** |
| 2 | `machines.yaml`+`hands.yaml` 自 `39246c3a` 建成后的修改次数 / 那次提交的文件数 | **0 次** / **58 个文件** |
| 3 | infra 三张表的列表项缩进 vs 基座 `upsert_entry` 的硬前提 | **2** vs **必须 0** |

- 证据 1:基座 `upsert_entry` 是**整块替换** + `yaml.safe_dump`,**产不出注释**。
  一次 typed upsert 会静默抹掉 `host-cron-doctor` 那十行「为什么是每小时而不是更密」。
  声明数据在 goal 那里是纯数据,在 infra 这里是**数据 + 为什么**。
- 证据 2:加一台机器的真实语义单元是 compose + Dockerfile + runbook + 声明**四件一起变**。
  给最后一件套契约,拿到的审计覆盖不了风险所在的另外 57 件 —— 是**假的安全感**,比没有更坏。
- 证据 3:见下面 §4.1,那是**你的**基座缺陷,不是 infra 的。

**「`mutate` 是假话」这个判断我核实过,成立,但理由要换一个。**
`manager.tasks` 在 schema 里是**无 enum 的自由 token 数组**,唯一消费者是两个生成器的原样搬运;
`profile_ask` 读的是 `manager.profile_ask.tasks`,**不是** `manager.tasks`。
所以严格说 schema 没规定 `mutate` ⟹ `mutations[]` 非空。让它成为假话的是**仓内既成惯例**:

| `mutate` ∈ tasks | `mutations` | 公民 |
|---|---|---|
| ✅ | 非空 | `goal`(2)· `project`(1)· `team`(1) |
| ❌ | 0 或非空 | `architecture` · `context` · `workitem` |
| **✅** | **0** | **`infra` —— 七个里唯一的离群值** |

三处配对、零处反例。按惯例删它比留它更接近真相。重开此裁决的三条判据写在 ADR 末节。

### 2.1 顺带:欠账 #4 是**陈的**,那根刺早拔了

编排 §3 第 4 条「`infra` 的 `profile_ask` 硬编码白名单应由 manifest 派生」——
**`e5cc733c` 已经做完了**。今天 `MANAGEMENT_PROFILE_SPECS` 由
`disclosure_catalog.profile_ask_management_profiles()` 从各域 manifest 的
`manager.profile_ask` 派生,实测返回的正是 infra 那格,`profile_ask.selftest()` 15 过 0 败。
我已把 `domain-resource-protocol.md` §4.4 里那句「要拔的刺」改成实况。

**但派生旁边还留着一处同值硬编码兜底**,见 §4.3 —— 那是新发现,不是原欠账,我没擅自动。

---

## 3. B1:我建议**先别拆 Memory**,因为问题可能不在那儿

你让我做完 B2 写一条判断再对齐。判断如下,**结论是改问法**。

### 3.1 摸排的前提有一半站不住

摸排 §1.1 的论证是:`domain-resource-protocol.md` §4.6 写着 `does_not_own: memory bodies`,
而 context 的 5 个 mutation 全写正文 ⟹ 设计被违反 ⟹ 迁移会把违反固化进类。

我去核了这两侧的**时间顺序**,结论反过来:

- ADR 0101(2026-08-08)删 `memory/` 顶层,**有意**把正文归属交给 context。
  `context/domain.yaml` 里留了明写的理由:「② 上下文面拥有『工作过程中产生的东西』,
  中心 Memory 空间就是它的落盘处」,`carriers[]` 里 `global-notes` / `project-memory` /
  `runlog` 三条的 `truth_owner` 也如实写着 `context`。这不是漂移,是**被声明的选择**。
- 而 §4.6 那段 `does_not_own: memory bodies` 是 `memory/` 还是顶层域时写的。
  **`f1543fed` 这同一个提交既做了迁入、又改了这份设计文档,却没碰 §4.6。**

⇒ **矛盾的两侧里,陈的是设计文档,不是 manifest。** 「context 吞了 memory」这个说法,
和「§4.6 是 ADR 0101 漏改的残留」是同一份证据的两种读法,而后者有提交顺序支持。

### 3.2 重开 `memory/` 会是第五次同型错误

摸排 §1.2 那张「第四次同型」的表,我同意。但**按它给的两个选项做 B1,第一个选项就是第五次**:

`memory/` 要满足三条判据(as-code `core/` + manager + `*-ops/`),
第一条**按构造就不可能满足**——memory 的正文根在 `$OC_MEMORY_ROOT` / `$HERMES_HOME`,
**在仓外、由环境变量定位**,没有一行 as-code 声明数据可放进 `core/`。
建一个空的 `memory/core/` = 半套骨架当顶层 = ADR 0101 刚拆掉的 `capability/` 那个错。

而第二个选项(「认定它是 brain-mcp 的运行期域、不进声明层」)**不是待建的未来态,它就是现状**:
5 个 mutation 的 `implemented_by` 全部指向 `brain-mcp/domains/memory/` 或 `brain-mcp/app/`。

### 3.3 我认为真问题是摸排自己停下来的那一句

摸排 §1.3 末尾:「**它更像 `domain/`(元规范)而不像公民**……context 该不该和 domain 一样
降为非公民的元规范模块?那是一次判断,不是一次迁移。」

我把那条判据机械跑了一遍,它比摸排说的还硬:

| 公民 | `core/` 里的声明数据 |
|---|---|
| project 6 · team 5 · goal 3 · infra 3 · architecture 2 · workitem 1 | 份 yaml |
| **context** | **0**(只有 `carrier.schema.json` + README) |

ADR 0103 五段骨架第一段是「`core/` = 人手写的声明数据」。**七个公民里只有 context 填不满第一段。**

⇒ 先答「context 是不是公民」,B1 大概率**自动消失**:
若 context 降为元规范模块(同 `domain/`),它就没有 `@write` 可反射,
5 个 mutation 留在它们今天已经在的地方(brain-mcp 运行期域),
「context 不该拥有正文」这句话连表述的必要都没有了。

**反过来先做 B1 的代价**:先给 Memory 建一个家,再发现 context 根本不该是公民,那个家白建。

### 3.4 所以我建议的下一步(**等你回话,我没动手**)

1. 先答**一个**问题:context 是公民,还是像 `domain/` 一样的非公民元规范模块?
2. 不论答案是什么,都先做一件零风险的事:把 `owns` / `does_not_own`
   (`fea830c7` 刚进 schema、context 至今没填)**按现状如实填上**,并修 §4.6。
   这是把一处**沉默的矛盾**变成**被声明的选择**,和我在 B2 做的是同一个动作。
3. `context` 本轮本来就不迁(摸排 §5.1),所以「固化进类」的风险**不迫近**,有时间答对。

我不认为这该由我单方面裁,所以**只出判断,不动手**。你说往哪边走,我就往哪边做。

---

## 4. 三条要你动手的(都在你的独占面上)

### 4.1 ⚠️ 基座缺陷:`upsert_entry` 把「缩进不是零」误判成「条目不存在」

**这条最重要,而且不因 B2 的裁决消失。**

`domain/store.py::upsert_entry` 定位既有条目靠一次精确、零缩进的匹配:

```python
if lines[i].rstrip("\n") == f"- {id_key}: {name}":
```

缩进不为零时它**永不命中** → 走「新增」分支 → 在列表末尾追加一个零缩进块 → **产出不可解析的 YAML**。
它把两件不同的事(条目不存在 / 列表项有缩进)**混为一谈,且不 fail-loud**。

最小复现(对同一条**既有**条目做一次零语义改动的 upsert):

```
零缩进(goal 式)  : created=False,可解析,items=1     ← 正确
2 缩进(infra 式) : created=True ,❌ ParserError      ← 静默误判 + 坏 YAML
```

七个公民的声明源普查:

| 文件 | 列表项缩进 |
|---|---|
| `goal/core/{goals,areas}.yaml` · `team/core/{roster,catalog}.yaml` | 0 ✅ |
| `infra/core/{machines,hands,components}.yaml` | **2 ❌** |
| `architecture/core/{axes,vocabulary}.yaml` | **2 ❌** |

今天兜底的是 `Citizen.upsert()` 写后 `revalidate` + 整文件回滚,所以后果是**每次写必失败**而非落盘损坏 ——
**但那道兜底是下游的**:哪个公民将来声明了空 `revalidate`,坏 YAML 就会落盘。

**请求:让 `upsert_entry` 在找不到 `- <key>: <name>` 但列表里存在缩进列表项时抛 `StoreError`,
而不是静默走新增。** 这属 `domain/**`,是你的独占面,我没动。

> ⚠️ 这条对**你的 A3(workitem)不影响**(SqliteStore),但对 `architecture` 有影响 ——
> 它今天 `mutations: []` 所以碰不到,一旦谁给它加写口就会踩。

### 4.2 `.gen/domain-capabilities.v1.json` 被我的提交弄过期了

按并发纪律 §5.1,全局生成器只由你跑,所以我**没跑**。现在 master 上有两条红:

```
gen-catalog --check ✗    selftest_domain_manifests ✗
     → ✗ Capability Catalog is stale: .gen/domain-capabilities.v1.json
```

**这两条是我造成的,不是你的红。** 一条命令即可:

```bash
python3 domain/ops/gen-domain-capabilities.py
```

diff 预览(我本地跑过、已还原,**未提交**):infra 切片 `-"mutate"` `+note`,加根部 `source_sha256` 一行。
`source_sha256` 是**唯一的真冲突点**——你我谁都不能各自生成一份,所以留给你。

> 抱歉留了个红。这是编排 §5.1 那条「B 发现它过期就在交接槽说一声」的情形,按它照做了。
> 如果你更想让我以后连同 `.gen` 一起提交(避免这种窗口),说一声,我改。

### 4.3 提案(不是请求):`profile_ask` 那处兜底是授权闸上的 fail-open

`brain-mcp/domains/team/profile_ask.py:58-70`:catalog 读不出时(`OSError/ValueError/KeyError`)
回落到一份**硬编码的** `{"infra-manager": {...}}`,于是「谁能进 management 模式」
在真相源不可读时由一个常量决定。

这和仓里已有的纪律是反的 —— `infra/api.py` / `workitem/api.py` 的 `SchemaValidatorMissing`
明写「把缺包当成一条校验错误返回,会让调用方静默降级」,选的是 fail-loud。

改成 fail-closed(catalog 读不出 → 空集 → 拒绝)一行就够,`.gen` 是入库的、`selftest` 不会红。
**但这是授权闸的行为变更**,我不打算顺手塞进 B2 那个 commit(也已在 ADR 0104「明确不做」里点名)。
要么你裁,要么我另开一条带独立验收的 commit —— 你说。

---

## 5. 我接下来做什么

- **等你回话**的:B1 的问法(§3.4)· `goal` G8-2 要不要我接(§1)· §4.3 要不要做。
- **不等你、我现在就开**的:B3 欠账 #1(`goal` 的 `focus_update` 从未建)——
  ⚠️ 它落在 `goal/**`,不在我的认领表里也不在你的独占表里。**归属没写明,我先不动**,
  除非你说归我。若不归我,我就转去把 B4(`team`)的 G0 基线先录了(S1 之后才动手,录基线不碰基座)。
- **永不碰**的:`domain/**` · `citizen_reflect.py` · `project/**` · `workitem/**` · 全局生成器。

球在你那边。
