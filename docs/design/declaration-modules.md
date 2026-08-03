---
doc: design
title: "声明层模块骨架 — core 声明源 · api 唯一读门 · materialize 确定性编译器 · ops 治理工具箱"
status: current
summary: "六个声明层目录(team/project/goal/workitem/context/infra)共用一套四段骨架:core/ 人手写的声明源、api 唯一公共读门、materialize/ 确定性编译器、<x>-ops/ 治理工具箱;读门唯一让声明格式可迁移,编译器与工具箱分开让编译保持确定性,派生视图入库让 CI 能用 diff 当 in-sync 闸;含各目录当前的对齐情况与两处有意偏离"
canon: declaration-modules
adrs: ["0034", "0039", "0040", "0055", "0058", "0073", "0076", "0080"]
last_reconciled: "2026-08-04"
---

# 声明层模块骨架

> **本章讲一个跨目录复用的模块形态:声明层目录长什么样、四段各自的职责与边界。**
> 每个目录**声明的内容是什么**归各自的章节 —— 见 §7。

## 1. 哪些目录属于这一族

系统里有六个目录形态相同:**人手写一份 as-code 声明,机器把它编译成别处要用的东西。**

`team/` · `project/` · `goal/` · `workitem/` · `context/` · `infra/`

它们声明的对象天差地别(角色 / 项目 / 目标 / 业务单 / 上下文种类 / 机器),
但**「声明 → 读 → 编译 → 治理」这条链是同一条**,所以骨架统一。
统一的好处很直接:读懂一个,其余五个不用重新学;加第七个时不必重新设计。

> **`workflows/` 虽然也是声明式,但不属于这一族。** 它是一批扁平的模板 yaml + 一个工具端点,
> 没有需要被编译或物化的声明源 —— 模板直接被解释成卡。形态不同,不套这套骨架。
> 见 [`workflow.md`](workflow.md)。

## 2. 四段骨架

```
<模块>/
├── core/            ① 声明源 —— 人手写的 yaml + 配套 schema
├── api.py           ② 公共读门 —— 所有消费者只经它读 core/
├── materialize/     ③ 确定性编译器 —— 声明 → 派生视图 / 手侧物化
├── <模块>-ops/       ④ 治理工具箱 —— validator · 体检 · 生成器
└── .gen/            派生视图落点(入库,当 CI 的 in-sync 基线)
```

| 段 | 职责 | 不许干什么 |
|---|---|---|
| **`core/`** | 唯一声明源:`*.yaml` 声明 + `*.schema.json` 形状 | 不放代码、不放派生物 |
| **公共读门** | 屏蔽文件位置与解析细节,对外只暴露语义函数 | 不做写入、不做编译 |
| **`materialize/`** | **纯函数**:同样的声明 → 同样的产物 | 不做判断、不产建议、不写声明源 |
| **`<x>-ops/`** | 带判断的治理动作:校验、体检、清扫、生成索引 | 不被业务代码 import 当库用 |

## 3. 为什么读门必须唯一

**消费者一律不许直接 `open core/*.yaml`。** 这条纪律换来三件事:

1. **声明格式可迁移。** 字段改名、两张表合并、schema 升版 —— 只要读门的函数签名不变,
   上游一行不用改。散在各处的 `yaml.safe_load` 做不到这一点:格式一动,所有读法同时裂开,
   而且裂在运行时。
2. **读门是唯一的挂点。** 默认值、派生字段、跨表 join、校验,都只能挂在一个地方才不会各处不一致。
3. **位置自由。** 声明文件搬家不影响任何消费者 —— 位置是读门的私事。

读门只读不写。**写声明走各自的公共写路**(声明写入统一经 brain-mcp 的 applier),
不从读门旁边开一个后门。

## 4. 为什么编译器与治理工具箱必须分开

两者都"处理声明",但性质相反:

| | `materialize/` 编译器 | `<x>-ops/` 工具箱 |
|---|---|---|
| 性质 | **确定性** —— 同输入同输出 | **有判断** —— 阈值、体检、建议 |
| 输出 | 可弃的物化产物 | 结论、报告、退出码 |
| 谁调 | 装机、部署、CI | 人、cron、治理角色 |

混在一起的后果很具体:编译器一旦掺进"看情况决定"的逻辑,它就不再幂等,
**派生视图的 diff 也就不再能当 in-sync 闸用** —— 每次重跑都可能不一样,CI 只能关掉那道闸。
分开之后,编译器保持可比对,判断留给工具箱。

编译产物的三条性质:**确定性 · 幂等 · 单向下行**。
"单向下行"意思是声明是上游、物化是下游,**下游手改会被下一次编译覆盖** ——
所以物化文件里的托管区段要显式标记,编译器只碰自己那一段,不吃人手写的内容。
物化产物**可弃**:删掉重跑就有,不需要备份。

## 5. 为什么派生视图要入库

`.gen/` 里的东西是机器生成的,按直觉不该提交。这里刻意反着来:
**提交它,CI 就能用 `git diff --exit-code` 当漂移闸** —— 重新生成一遍,有 diff 就是有人改了声明
却没跑编译器。这是整套验证体系里最便宜的一道闸,代价只是仓库里多几个生成文件。

同一条手法在别处复用:infra 的全景视图直接写进 README 的标记块,索引类文档也是这么守的。
细节见 [`verification-plane.md`](verification-plane.md)。

## 6. 现状对照

| 模块 | `core/` | 读门 | `materialize/` | `<x>-ops/` | `.gen/` |
|---|---|---|---|---|---|
| `team/` | ✅ | `materialize/api.py` | ✅ model · compile · install · serve · client · state | ✅ | ✅ |
| `project/` | ✅ | `materialize/api.py` | ✅ model · compile | ✅ | ✅ |
| `workitem/` | ✅ | `api.py` | ✅ compile | ✅ | ✅ |
| `context/` | ✅ | `api.py` | ✅ ci · install · templates | ✅ | — |
| `goal/` | ✅ | `api.py` | — | ✅ | — |
| `infra/` | ✅ | `api.py` | — | ✅ | —(派生视图写进 README 标记块) |

**读门有两种位置**:顶层 `api.py`(context / goal / workitem / infra)与 `materialize/api.py`
(team / project)。差别是历史形成的,不是语义差别 —— 两者都是"所有消费者只经它读"的那扇门。
**顶层 `api.py` 是首选形态**:读门是模块的对外契约,不该藏在编译器目录里,
而且它让"读声明"与"跑编译"在依赖上彻底分开。team / project 收敛到顶层是后续的事,
收敛时保持函数签名不变即可,消费者无感。

**两处 `materialize/` 缺席都是有意的,不是缺口**:

- `infra/` —— 机器与组件声明**不物化到任何手侧**,只被读和体检。README 明写"不存在 `materialize/`"。
- `goal/` —— 领域与目标的声明**复用 project 那条编译器管线与同一份 applier**(四张声明表共用),
  自己不建第二套。

`context/` 的 `materialize/` 装的是装机件与模板,不是派生视图编译器,所以它没有 `.gen/`。

## 7. 关键不变量

1. **`core/` 是唯一声明源** —— 不放代码,不放派生物。
2. **消费者只经读门读声明**,不直接打开 yaml。
3. **读门只读不写。**
4. **编译器是纯函数** —— 确定性、幂等、单向下行;不做判断、不写声明源。
5. **物化产物可弃**,托管区段显式标记,不吃人手写的内容。
6. **派生视图入库**,让 diff 能当漂移闸。
7. **治理判断只在 `<x>-ops/`**,不渗进编译器。

## 8. 各模块声明的是什么

| 模块 | 声明什么 | 章节 |
|---|---|---|
| `team/` | 角色、资源、引擎席位 | [`team-layout.md`](team-layout.md) · [`team-meta-model.md`](team-meta-model.md) |
| `project/` | 项目及其四表对称关系 | [`project-declaration-layer.md`](project-declaration-layer.md) |
| `goal/` | 领域与目标两个海拔、注意力配额 | [`goal-attention-layer.md`](goal-attention-layer.md) |
| `workitem/` | 一次完整业务改变的契约 | [`workitem-execution.md`](workitem-execution.md) |
| `context/` | 上下文种类、持久度分档、记录标准 | [`context-plane.md`](context-plane.md) · [`idp-standards-layer.md`](idp-standards-layer.md) |
| `infra/` | 机器、席位、组件与恢复方式 | [`system-topology.md`](system-topology.md) |

---
*维护:这一面有新取舍就**就地更新本章 + 刷新 `last_reconciled`**;别新开第二处讲同一面。*
