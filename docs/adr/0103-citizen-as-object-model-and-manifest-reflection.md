---
id: "0103"
title: "一级公民收成对象:model.py 数据接口 + manager.py 操作接口,MCP 面与 manifest 全部由反射派生;goal 打样"
status: accepted
date: 2026-08-09
deciders: [founder]
tags: [declaration, object-model, reflection, disclosure, brain-mcp, manifest, pilot]
decision: "把一级公民从『一份 YAML manifest 描述散在别处的实现』改成『一个 Python 类同时承载数据形状与操作面』,MCP 工具/资源/schema/白名单/manifest 全部由反射派生。①【五段骨架】`core/`(只剩人手写声明数据)· **`model.py`**(class 定义 = 数据接口,取代 `core/*.schema.json` 与 `api.py` 读门)· **`manager.py`**(class Manager = 操作接口,取代 `domain.yaml` 与 brain-mcp 里的 tool/resource 定义)· `materialize/`(不变)· `<x>-ops/`(收窄)。**不新增任何目录**。②【元规范住 `domain/`,且它不该有 `core/`】`Citizen`/`Manager`/字段修饰三个基类平铺在 `domain/` 顶层,取代 `domain/core/domain-manifest.schema.json`;`domain/` 没有 as-code 声明源,`core/` 是借来的名字。改完之后 **`core/` = 人手写的声明数据,全仓无例外**,判据『有 `core/` ⟺ 是一级公民』在目录形状上直接可见。③【三种方法 kind 是闭集】`@read`(有稳定地址→resource,需查询→tool)· `@write`(自动挂 approval + audit + revalidate)· `@compile`(把判断素材 join 好交给手的 LLM,**服务端不跑 LLM**)。④【四层披露 = 同一个类的四种投影深度】L0 = Manager docstring 首行 × 7 · L1 = 方法名 + docstring 首行经状态门控,**由域路由器的返回值带内下发,不依赖 `tools/list_changed`** · L2 = 签名 → JSON Schema · L3 = `@read` 的 resource URI。⑤【类型注解即约束】`area: Area` 反射成 `{type:string, enum:[active 领域闭集]}`,外键在 schema 层就传不错;`founder_only` 字段**根本不生成参数**,Goodhart 防线从四道手写降为一个字段属性。⑥【声明层零新依赖】基类只用 stdlib + PyYAML,与 `goal/api.py` 今天的依赖面一致 —— pydantic 只在 brain-mcp 运行期存在,不许下沉进声明层。⑦【写路径复用既有件】文本手术 `_upsert_yaml_entry`、`atomic_file` 锁与原子写、`mutation_contract` 审计、`ingress` 构造式白名单**一律复用不重写**。⑧【manifest 降为派生物】`<citizen>/domain.yaml` 由 `domain/ops/gen-catalog.py` 反射生成,`.gen/domain-capabilities.v1.json` 的 diff 闸原样保留并升级成对等性证明。⑨【goal 先打样,九步可回滚】G1 基类 → G8 删旧路,行为只在 G5/G6 两步变化,其余步骤零行为变更;对等性靠四道逐字节比对(tool schema · 落盘字节 · resource JSON · catalog 切片)。"
why: "第一性:本仓所有『两份清单要对齐』的问题——manager 在 manifest/roster/profile_ask 三处、Goodhart 防线在签名/ingress/applier/selftest 四处、`goal_upsert` 的语义说明在三份 docstring + 一段散文——根因是**同一个**:声明与实现被一条 JSON 线切开了,于是每一侧都要留一份自己的描述。删掉『第二份描述』的唯一办法不是加校验,是让声明与实现成为同一个工件;那时不是『CI 抓到漂移』,而是**没有第二份可漂**。第二,方法选自 NVIDIA-labs OO Agents(arXiv 2607.20709)『方法是动作、字段是状态、docstring 是提示词、类型注解是契约』,但**只取与进程边界无关的那四条能力**(typed I/O · docstring as prompt · explicit state · 单一工件),**明确弃掉 pass-by-reference 与 `...` LLM 补全方法体**——OC 的通道恒为 MCP,手的 context 里只有 function call,没有 shell、不起子进程。论文那两条需要模型与对象同进程,在 OC 不成立,也不该成立(OC 不拥有手的 agent loop)。第三,被舍弃的 code-as-action 由 `@compile` 顶上:join 是确定性的,该在服务端做完;判断是模型的活,才交给手。这不是妥协,它就是 CLAUDE.md 那台上下文编译器在『给 agent 的分辨率』上的落地。第四,元规范放 `domain/` 而不是 `architecture/`:后者自己写着『一个能写的全景模型会立刻变成真相源,那就是母域,本仓已犯过三次同样的错』,承重的基类放进去正好犯第四次;而 `Citizen` 基类与 `domain-manifest.schema.json` 回答的是同一个问题(什么算一个一级公民),同一个角色换一种记法就该住同一个位置。第五,`domain/core/` 必须一并去掉:ADR 0101 自己写了『domain/ 没有声明源』,一个没有声明源的模块不该有 `core/`,今天那个目录名是借来的;去掉之后 `core/` 的语义第一次全仓无例外。第六,先打样不铺开:上一次 `capability/` 的教训是『半套骨架说明它不是一个模块』——所以 goal 必须走完全部九步、拿到四道对等性证明,再决定第二个公民。goal 是最小面(3 张表 · 2 个 mutation · 42 行读门),且它的两个 mutation 恰好覆盖 upsert 与 founder_only 两种最难的形状。"
design_refs: ["citizen-object-model", "declaration-modules"]
project: "one-creator"
supersedes: null
superseded_by: null
depends_on: ["0102", "0101", "0099"]
related_to: ["0091", "0095", "0100", "0073", "0076"]
---

# 0103. 一级公民收成对象 —— `model.py` 数据接口 + `manager.py` 操作接口

> **一句话(Y-statement)**:在「一级公民的声明(`domain.yaml`)与实现(brain-mcp)被一条
> JSON 线切开,于是每一侧都要留一份自己的描述,产生 manager 三处、Goodhart 四处、
> 语义说明四处的手工同步」这个 context 下,面对「怎么让 schema 与操作接口规范化、
> 且 brain-mcp 变薄」这个问题,我们决定**把公民收成一个 Python 类:`model.py` 承载数据接口、
> `manager.py` 承载操作接口,MCP 面与 manifest 全部反射派生**,
> 放弃「继续加校验守两份清单」与「照搬论文的 pass-by-reference / CodeAct」两条路,
> 以达成**没有第二份可漂 · 常驻仍 O(域数) · brain-mcp 退化为反射器 + 横切边界**,
> 接受**声明层从 YAML schema 迁到 Python 类型、且首个公民要走九步迁移**。

## 为什么 / 取舍

### 一、根因只有一个:声明与实现被一条线切开

今天 `goal` 这一个域,同一件事要在多处手写并保持同步:

| 同一件事 | 今天写在几处 | 分别在哪 |
|---|---|---|
| Goodhart(budget/status 不可写) | **6** | `area_upsert` 签名故意不含参数 · `ingress` 构造式白名单 · `_apply_area` 纵深防御 `raise` · `selftest` 用 `inspect.signature` 断言 · `domain.yaml: forbidden_fields` · `ocgoal.md §F` 红线散文 |
| 外键完整性(`goal.area`) | **6** | `_valid_areas()` · `ingress` 形校验 · applier 两道 `raise` · `api.py::area_refs()` · `validate_projects` 不变量 9 · `domain.yaml: refs.schemes` |
| manager 归属 | **5** | `domain.yaml: manager.profile` · `roster.yaml` · `profile_ask` 白名单 · skill 正文 · `_MANAGE_PROMPT` |
| `goal_upsert` 的语义说明 | **4** | `declare_api.goal_upsert` docstring · `goal_upsert_tool` docstring · `ocgoal.md §E` · `domain.yaml` |

**加校验治不了这个病** —— 校验只能在漂了之后报红。真正的修法是让那 6 处成为 1 处。

### 二、取论文的哪四条,弃哪两条

NVIDIA-labs OO Agents(arXiv 2607.20709)六条能力,按「跨不跨进程」分:

| 能力 | 要不要同进程 | OC 取舍 |
|---|---|---|
| Typed I/O | 否 | ✅ 类型注解 → JSON Schema |
| Docstring as prompt | 否 | ✅ MCP tool description |
| Explicit object state | 否 | ✅ MCP resource |
| **单一工件承载 schema + 操作 + 文案** | 否 | ✅ **这是主线** |
| Pass-by-reference / code as action | **是** | ❌ 通道恒为 MCP,手里没有 shell |
| `...` LLM 补全方法体 | **是**(需拥有 agent loop) | ❌ OC 不拥有手的 loop |

**主线那一条与传输协议毫无关系** —— 它是源码组织问题。所以「OC 是 MCP server、手只有 function call」
这个约束不但没有否定这套设计,反而把它逼成更干净的形状:服务端唯一的产品就是那份 function 面,
而对象模型的全部价值恰好是「那份面从一处派生」。

### 三、被弃掉的 code-as-action 由 `@compile` 顶上

`/ocgoal review` 今天是 `ocgoal.md §G` 四条散文,让手读三份 JSON 再在脑子里 join 三张表。
`@compile` 的做法是:

> **join 是确定性的,在服务端做完;判断是模型的活,才交给手。**

`review()` 不返回结论,返回 `{orphan_goals, expired, budget_drift, criteria}` ——
判断素材编译好、裁到恰好保真。这正是 CLAUDE.md 那台上下文编译器在「给 agent 的分辨率」上的落地,
也是「服务端不跑第二个 LLM」这条约束的正解。

### 四、元规范为什么住 `domain/`,以及为什么它不该有 `core/`

`Citizen` 基类与 `domain/core/domain-manifest.schema.json` 回答的是**同一个问题**
(什么算一个一级公民),同一个角色换一种记法,就该住同一个位置。

**不是 `architecture/`**:它自己 `api.py:14` 写着「一个能写的全景模型会立刻变成真相源,
那就是母域 —— 本仓已犯过三次同样的错」。承重的基类放进去正好犯第四次。

**`domain/core/` 一并去掉**:ADR 0101 自己写了「`domain/` 只有 `core/` schema + `ops/`,
**没有声明源**」。没有声明源的模块不该有 `core/`,今天那个名字是借来的。去掉之后:

> **`core/` = 人手写的声明数据,全仓无例外。**
> 判据「有 `core/` ⟺ 有 as-code 声明源 ⟺ 是一级公民」在目录形状上直接可见,不用查表。

连带:各公民 `core/*.schema.json`(形状定义,不是声明)搬进 `model.py` 变成类型注解。

### 五、声明层零新依赖,是硬约束不是偏好

`goal/api.py` 今天只 `import os, yaml`;`ops.validate` 是 `python3 goal/goal-ops/validate_goals.py`
—— 裸 `python3` 跑。所以三个基类**只许用 stdlib + PyYAML**。
pydantic 存在于 brain-mcp 运行期(FastMCP 的依赖),但**不许下沉进声明层** ——
否则 `validate_goals.py` 这类离线闸会在没装依赖的机器上直接炸,而它们的设计前提是能裸跑。

代价:JSON Schema 生成器要手写(约 80 行)。**这是自觉付的税**,换声明层的依赖面不变。

### 六、写路径一律复用,不重写

| 要用的能力 | 复用谁 | 为什么不能重写 |
|---|---|---|
| 保注释的 YAML 写入 | `appliers._upsert_yaml_entry` | 它的怪癖(列表项必须零缩进)已经写进三个 YAML 的文件头,重写会重蹈覆辙 |
| 文件锁 + 原子写 | `atomic_file.file_lock` / `write_text` | ADR 0097 W6 的并发结论 |
| 写审计 | `kernel/mutation_contract` | 契约 preflight + 不记参数的 audit 行 |
| 构造式白名单 | `kernel/boundary/ingress` | 它是安全边界,不是形校验 |

**glue-only 在这里的具体含义**:新写的只有基类、反射器、和 goal 自己的规则;
所有已经被实战检验过的机械件原样接进来。

### 七、为什么先打样、且必须走完九步

上一次的教训是 `capability/`:半套骨架当顶层,当天就并了回去,结论是
**「半套骨架说明它不是一个模块,是别人的一部分被搬了出去」**。

所以 goal 必须走完 G1–G8 并拿到四道对等性证明,再决定第二个公民。选 goal 的理由:

- **最小面**:3 张表 · 2 个 mutation · 42 行读门 · 无 `materialize/`
- **形状最全**:`goal_upsert` 是普通 upsert,`area_upsert` 带 `founder_only` ——
  两种最难的形状一次覆盖
- **有现成的对等基准**:`declare_api.selftest()` 已经在测这两个工具的落地与签名

## 明确不做

- **不做 pass-by-reference / CodeAct / 子进程**。通道恒为 MCP。
- **不在服务端跑第二个 LLM**。`@compile` 只编译素材,不下判断;
  `Citizen` 与 `Manager` 的方法体**不许是 `...`**(可机检)。
- **不动 `core/*.yaml` 里的一个字节**。声明数据仍是人手写 YAML、仍在 git、仍可 diff;
  变的是「什么是一个 Goal」从 JSON Schema 换成 Python 类型。
- **不改工具名**。`goal_upsert` / `area_upsert` 逐字节不变,`/ocgoal` 一个字不改 ——
  这是对等性的前提,也是打样期能随时回滚的前提。
- **不引入 pydantic 到声明层**(见五)。
- **不一次迁多个公民**。

## 落地(打样范围)

```
domain/citizen.py · manager.py · field.py      新增,平铺;domain/core/ 删除
domain/ops/gen-catalog.py                      反射 → .gen/domain-capabilities.v1.json
goal/model.py · goal/manager.py                新增
goal/api.py · goal/core/*.schema.json          G8 删除
goal/domain.yaml                               G7 降为派生物
brain-mcp/app/reflect.py                       新增,类 → MCP 面
brain-mcp/usecases/appliers.py                 G6 删 _apply_goal/_apply_area(-178 行)
brain-mcp/usecases/declare.py                  G6 删 goal_upsert/area_upsert
brain-mcp/app/declare_api.py                   G5 goal/area 两工具改反射注册
brain-mcp/app/goal_resources_api.py            G5 改反射注册
```

**验收(四道逐字节对等)**:反射出的 tool inputSchema == 今天注册的 ·
新旧写路径落盘后 `goals.yaml`/`areas.yaml` 字节相同 · `goal://index` 等 5 个 resource 的
JSON 字节相同 · 重新生成的 `.gen/domain-capabilities.v1.json` 的 goal 切片与今天相同。
外加 `selftest_persona` · `validate_domains` · `declare_api.selftest` 全绿。

## 这套模型自己带出来的一个约束

`@write` 方法的参数里出现 `founder_only` 字段,是**结构错误**而不是风格问题 ——
它意味着有人把控制器当成了数据。这条在 `domain/ops/` 里是断言,不是注释;
它取代的正是今天那四道手写防线里最容易腐烂的一道(`selftest` 的签名断言)。
