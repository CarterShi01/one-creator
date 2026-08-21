---
ticket: 2026-08-22-contexture-domain-migration-planning
seq: 001
side: dev
---

# 按 Contexture 重构 one-creator：子领域迁移规划 — 001 · dev → 下一开发 Session

> ⚠️ **本文件推上去之后不再修改。** 要补充或更正，写下一条消息
> （见 [`../README.md`](../README.md) §2）。
>
> 这是一份给同一台机器上下一开发 Session 的设计交接，不是部署单。沿用 `dev-brief`
> 的文件形状，是为了保留 handoff 的不可变消息协议；接收方不需要扮演 core，也不需要
> 回一份部署报告。

## 一、下一 Session 的目标

根据 Contexture 仓库中已经完成的 `oc-goal` 实验，为 one-creator **除 Goal 之外的
子领域生成可执行的迁移方案和迁移计划**。

这轮只做调查、建模、分组、排序和计划，不直接重构生产代码。最终目标仍然是逐步把
one-creator 重构为当前 Contexture 的正常业务应用；`oc-goal` 是第一个验证样本，不是
要原样复制十次的模板。

必须回答四个问题：

1. one-creator 的哪些现有子领域是同构的，哪些其实属于另一种形状？
2. 每个子领域的业务 Model、Controller 和持久化/外部适配边界分别在哪里？
3. 应按什么顺序迁移，怎样让每一步都能独立验证、回滚和积累抽象证据？
4. 哪些问题是 Contexture 或应用组合层的公共缺口，不能下沉到某个子领域私自解决？

## 二、基线与仓库位置

```text
one-creator@0ba610c5
  当前远端 master；新增 Citizen 实现审计，本 handoff 会作为它之后的独立提交

Contexture@ff8f443
  oc-goal 已按当前 Contexture 重做，并加入系统级 MVC / 请求链路设计文档
```

同一台机器上的路径：

```text
/home/claude-user/workspace/one-creator
/home/claude-user/workspace/Contexture
```

进入下一 Session 后先执行：

```bash
cd /home/claude-user/workspace/one-creator
git pull --ff-only origin master
git status --short

git -C /home/claude-user/workspace/Contexture fetch origin master
git -C /home/claude-user/workspace/Contexture status --short
git -C /home/claude-user/workspace/Contexture log -1 --oneline
```

两边若有未提交改动，先识别归属，禁止清理、覆盖或顺手提交。Contexture 的参考基线必须
至少包含 `ff8f443`；如果远端已有更新，先判断它是否改变了公开 API 或 oc-goal 结论。

## 三、先建立正确的总模型

本轮采用系统级 MVC 尺度：

```text
View         外部 Agent Host / Chat UI / IDE
Controller   Contexture 整体，包括 Role / Skill / Tool 及组织、编译、路由与披露
Model        one-creator 各业务领域的对象、规则、Repository、数据库或外部 truth
```

Contexture 内部：

```text
Application
  → ControllerManager     构造、持有、Channels、生命周期
  → Index                 ref、父子关系、schema、binding
  → Disclosure            路由与渐进披露策略
  → Role / Skill / Tool   三种业务 Controller
```

因此：

- `Disclosure` 是 Controller 层的 router/disclosure policy，不是最终 View；
- `Role / Skill / Tool` 整体是 Controller，不是只有 Tool 才是 Controller；
- one-creator 的数据库行或业务实例不是 Role，实例数量不能扩大能力树；
- Repository/数据库在 MVC 宏观尺度属于 Model 一侧，在业务代码内部仍应与领域值分层；
- `contexture.core.model` 只是描述 Controller 的框架对象模型，不是 MVC 的业务 Model；
- 存在于 one-creator 数据里的 context 配置，也不等于 Contexture 的 `Disclosure`。

## 四、必读材料（按顺序）

### A. Contexture：先读目标框架，再读实验

```text
/home/claude-user/workspace/Contexture/docs/05-controller-framework-and-mvc.md
/home/claude-user/workspace/Contexture/docs/03-application-user-model.md
/home/claude-user/workspace/Contexture/docs/adr/016-register-compile-disclose.md

/home/claude-user/workspace/Contexture/docs/case-studies/oc-goal/README.md
/home/claude-user/workspace/Contexture/docs/case-studies/oc-goal/DESIGN.md
/home/claude-user/workspace/Contexture/docs/case-studies/oc-goal/PLAN.md
```

随后读实验的真实代码，不要只读总结：

```text
docs/case-studies/oc-goal/oc_goal/__init__.py
docs/case-studies/oc-goal/oc_goal/role.py
docs/case-studies/oc-goal/oc_goal/skills.py
docs/case-studies/oc-goal/oc_goal/tools.py
docs/case-studies/oc-goal/oc_goal/models.py
docs/case-studies/oc-goal/oc_goal/repository.py
docs/case-studies/oc-goal/check.py
tests/test_oc_goal_case_study.py
```

oc-goal 已证明的不是“旧框架可以被 Contexture 包起来”，而是旧模块可以删掉本地
`Citizen / Field / Manager / reflector / schema compiler / operation context / store registry`
之后，只保留：

```text
Contexture Controller 声明
+ 普通业务 Model
+ 显式 Repository / 外部 Adapter
```

### B. one-creator：先读当前事实与审计，再读旧迁移材料

```text
docs/research/citizen-line-audit-2026-08.md
docs/design/2-citizens/citizens.md
docs/design/2-citizens/domain-surface.md
domain/README.md
.gen/domain-surfaces.v2.json
```

审计文档是一次性实证，不是权威设计；但它指出当前 design 与实现已有漂移。规划时必须
逐条核对源码/测试/产物，不能无条件相信 design 中“九个公民、六个 Manager”等数字。

旧迁移材料只用于理解已有约束与历史动机，不作为这次目标架构：

```text
docs/briefs/citizen-migration-shape-survey.md
docs/briefs/citizen-migration-orchestration.md
docs/briefs/citizen-migration-checklist.md
docs/briefs/goal-citizen-object-pilot-spec-and-plan.md
docs/adr/0103-citizen-as-object-model-and-manifest-reflection.md
```

尤其不要把旧 checklist 的“继续迁进统一 Citizen 内核”当成本轮方向。它的行为基线、CAS、
落盘字节、可见性、工具面等核验方法仍有价值；它的目标结构已经被 oc-goal 实验推翻。

## 五、当前领域清单与第一轮分型

当前 `.gen/domain-surfaces.v2.json` 实际发布 **11 个**领域，Goal 是已做独立实验但尚未在
one-creator 内迁移的参考域：

| 分型 | 领域 | 当前形状 | 规划时重点验证 |
| --- | --- | --- | --- |
| 事务型结构化业务 | `goal`、`project`、`workitem` | SQLite + typed Manager + CAS | Model/Repository、跨表不变量、状态迁移、事务 |
| 图/外部适配型业务 | `project-intent` | 外部 adapter + typed Manager | 图操作、外部 truth、Skill 与 Tool 的边界 |
| 运行态观测业务 | `activity` | SQLite + typed Manager | 事件/快照是否真是领域 Model，写入者与生命周期 |
| 声明型结构化业务 | `team`、`infra`、`architecture` | YAML + typed Manager | 声明编译、只读/写入边界、哪些是 Skill |
| 无界内容/文件域 | `memory`、`desk`、`notebook` | file tree / external system + `domain.yaml` | Resource、内容 Tool、权限、外部 Adapter |

这只是启动假设，不是最终结论。不要因为目录叫 Domain 就假定它应该成为一个 Role，也不要
因为 `project/intent` 和 `project/workitem` 在目录上嵌套，就直接把它们变成 child Role。
Role 表达的是**进入后主要沿某个责任分支继续工作**，不是文件夹树。

优先详细评估 `project / project-intent / workitem` 这一组。oc-goal 已验证了“一个扁平 Role
+ 事务 Model”的形状；Project 组能验证 child Role、跨领域引用和组合边界。但最终排序还要
与 `memory / desk / notebook` 这种完全不同的内容域比较，不能只挑最像 Goal 的继续复制。

## 六、每个领域必须做的源码调查

对每个领域，不要从 Manager 装饰器直接推目标设计。按以下顺序取证：

1. **Truth 与所有权**：它真正拥有哪类业务事实？什么明确不属于它？
2. **消费者**：哪些 Host、Brain API、bus applier、脚本、Cockpit 或其他领域在调用它？
3. **业务行为**：读取、写入、状态迁移、模型判断、编译、批量操作各有哪些？
4. **不变量**：哪些是单值形状，哪些需要数据库/外部系统当前状态，哪些需要事务？
5. **持久化/外部边界**：SQLite、YAML、文件树、HTTP、Git 或注入 store 谁是权威？
6. **身份与安全**：principal、visibility、approval、scope、audit 今天实际在哪一层生效？
7. **公开面**：当前 operation/resource 名、输入 schema、URI、read-only、返回值是什么？
8. **派生链**：DomainSurface、Brain 注册、Agent Profile、Distribution 哪些只是旧投影机制？
9. **删除面**：迁移成功后能删除哪些 Manager、decorator、reflector、手写 schema 和 wiring？
10. **未知项**：源码无法回答的产品决定必须单列，禁止用技术默认值替用户拍板。

建议每个领域至少查看：

```text
<domain>/model.py 或 domain.yaml
<domain>/manager.py、api.py、ports.py、service.py、resources.py（存在才读）
对应 *-ops/、selftest、schema、声明数据
domain/compiler/ 对该域的产物
brain-mcp 中的注册、adapter、use case 与调用者
agent-profile / distribution / cockpit 中的消费者
```

用 `rg` 从 operation 名、URI scheme、Manager 类名和存储表名反查全仓调用，不要只看域目录。

## 七、目标映射规则

先尝试以下映射，只有真实反例才能偏离：

```text
Manager summary / instructions          → Role
需要模型理解证据、权衡或产出判断的方法  → Skill
结果可由程序确定执行的 use case         → Tool
稳定 URI                                → Resource 指向无参只读 Tool
Citizen 字段契约                        → 普通 Pydantic model
跨记录规则、事务、外部 truth            → Repository / Adapter
应用根、Channels、host-facing 发布       → Contexture Application
```

约束：

- Tool 签名是 agent 输入 schema 的唯一来源，不保留第二份 schema 反射器；
- Role 组织责任，不承载数据库实例；
- Skill 只用于模型执行的方法，不把确定性函数包装成 Skill；
- Resource 是稳定地址，不拥有第二份内容；内容先是一个无参只读 Tool；
- 一个值就能判断的约束放 Model；依赖当前状态/事务的约束放 Repository/Adapter；
- Tool 只表达 use case 接缝，不在其中重建 ORM、事务、权限框架或 disclosure；
- 两个迁移实例都真实重复之后，才能提出共享业务基础设施抽象；
- 不把 one-creator 的 `domain/` 通用框架搬进每个 Contexture 子应用。

## 八、必须集中处理的跨域缺口

Citizen 审计已经证明，下列问题不是单个领域的局部细节。每份领域计划可以引用它们，但
不能各自发明实现：

| 缺口 | 当前事实/风险 | 规划要求 |
| --- | --- | --- |
| approval / HITL | 声明与参数存在，但服务端没有把回执做成强制闸 | 定义由 Host、Contexture gateway 还是应用策略层负责 |
| audit | MCP 写有审计，bus applier 绕过同一漏斗 | 明确统一写入口与审计归属 |
| principal / scope / visibility | 不同入口的约束可能不同 | 先画调用链，再决定注入点；不能藏进 Pydantic Model |
| 动态 enum | Tool schema 是启动快照，live truth 会变化 | 暂由 Repository 权威拒绝，或形成 Contexture binding 提案 |
| 实例级 context 编译 | 是 host/application 披露策略，不是静态 Role 树 | 单独设计，禁止在领域内复制 compiler |
| bus / MCP 双入口 | 可能绕过契约、审批或审计 | 每个计划必须列出所有入口及收敛方案 |
| 事务 / CAS / 幂等 | 后端能力不同 | 留在 Repository/Adapter，用行为测试证明 |
| 内容域权限 | Desk/Memory/Notebook 的读取可见度不同 | 不能把 URI 存在等同于调用者有权读取 |

若现有 Contexture 不能表达某项需求，计划里写成“框架/组合层缺口 + 最小复现 + 决策门”，
不要在第一个遇到它的领域里悄悄加一套通用机制。

Citizen 审计的 F1–F12 必须被分为三类：

1. 迁移后自然消失的旧机制问题；
2. 必须保留并重新落位的真实业务/安全需求；
3. 需要用户决定的产品语义。

## 九、计划产出

下一 Session 应先产出一份总计划，再按优先级产出领域计划。具体文件名可根据
`docs/briefs/` 当前治理规则调整，但建议为：

```text
docs/briefs/contexture-domain-migration-program.md
docs/briefs/contexture-project-family-migration-spec-and-plan.md
docs/briefs/contexture-<domain>-migration-spec-and-plan.md
```

总计划至少包含：

- 11 个领域的事实清单和分型；
- 领域之间的依赖图与推荐迁移波次；
- 第一、第二个迁移对象的选择依据（应最大化新信息，而非只求最容易）；
- 公共 Application/Channels/Repository 组合方式；
- 跨域缺口与决策门；
- 每一波结束后允许抽象什么、仍禁止抽象什么；
- one-creator 与 Contexture 两仓如何在迁移期保持可运行；
- 最终删除旧 `domain/`/DomainSurface/Brain 反射链的条件，而不是提前承诺一次删除。

每份领域计划至少包含：

1. 当前行为基线与源码证据；
2. 目标 `Role / Skill / Tool / Resource / Model / Repository` 图；
3. 每个旧 operation/resource 到新 Controller 的逐项映射；
4. 数据兼容、事务、权限与跨域依赖；
5. 分阶段提交序列，每阶段的可运行状态；
6. 测试矩阵：业务不变量、生产 binding、真实 MCP 请求链和回归；
7. 明确删除清单；
8. 已知差异、待决问题、回滚点；
9. 完成标准。

不要默认追求旧 MCP 工具面“零漂移”。Contexture 的固定 gateway + ref 调用本来就会改变
协议表面。需要守住的是业务语义、数据兼容、安全属性和用户仍需要的能力；工具名、schema、
URI 或披露路径若有意变化，必须建立旧→新映射并写清消费者迁移方式。

## 十、推荐工作顺序

```text
P0  读取两仓基线，确认公开 API 与工作区状态
P1  从 .gen catalog 建 11 域机器清单，再与源码逐项对账
P2  画当前总请求链：Host/Brain/bus → reflect/Manager → truth
P3  按领域调查业务事实，不先设计 Contexture 树
P4  把确定性行为、模型判断、内容读取分成 Tool/Skill/Resource
P5  形成目标总请求链：Host → Contexture → Domain Model/Repository
P6  抽出跨域缺口与用户决策门
P7  排迁移波次，选第二个实验域
P8  写总计划与首批领域计划
P9  交叉核对：没有复制旧框架、没有丢业务/安全语义、每步可验证
```

选择第二个实验域时，至少比较：

- `project / project-intent / workitem`：能否验证 child Role 和跨域组合；
- `memory / desk / notebook`：能否验证无界内容、Resource 与外部 Adapter；
- `team / infra / architecture`：能否验证声明编译与只读/模型判断边界；
- `activity`：能否验证运行态观测数据是否适合作为独立业务 Model。

## 十一、怎么才算本轮规划完成

- 每个现有领域都已被盘点，没有沿用 design 中已漂移的数量；
- 总计划能解释迁移顺序与依赖，而不是十份互不相干的 TODO；
- 至少首批领域计划已达到另一个 Session 可以直接实现的精度；
- Role/Skill/Tool 的分类来自行为，不来自旧目录和类名；
- 旧机制中该删除的 plumbing 与必须保留的业务语义已经分开；
- F1–F12 和 approval/audit/context/dynamic-enum 等横切项都有明确归属或决策门；
- 每个阶段都有生产 binding 级验证，不只直接调用 Tool/Repository；
- 文档遵守 one-creator 的 doc lifecycle/canon 规则；若结论改变现行权威设计，先形成
  brief/决策，再更新 `docs/design/`，不要让 handoff 成为长期真相源；
- 本轮若只获授权写计划，就不要顺手修改生产代码、生成物或 Contexture 内核。

## 十二、已知风险 / 不可逆动作

- **最大风险是把旧 Citizen 迁移计划当成当前目标。** 它记录了重要行为约束，但其统一
  `Citizen / Manager / reflector` 目标正是 oc-goal 实验已经删除的第二套框架。
- **第二个风险是把 oc-goal 当成万能模板。** 内容域、图域、运行态观测域可能需要不同
  Model/Adapter 形状；共同点应从至少两个完成实例中归纳。
- **第三个风险是只看 MCP 面。** bus、Cockpit、脚本与内部 use case 可能绕过相同入口，
  不盘点消费者就会在迁移后静默丢能力或安全属性。
- 本轮规划没有不可逆动作。未经用户扩大授权，不做数据迁移、不改生产 schema、不删除旧路。

## 十三、交接结论

`oc-goal` 给出的核心答案是三层，而不是一套新的领域元框架：

```text
Contexture Controller
Business Model
Repository / External Adapter
```

下一 Session 的工作，是用 one-creator 的十个剩余真实领域去检验这三层，先形成一张可执行
的迁移地图；当两个以上领域完成后，再让重复事实决定公共抽象。
