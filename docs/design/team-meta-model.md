---
doc: design
title: "team 元模型 — 坐标系(节点·硬轴·标签·selector 绑定·Role 描述符·adapter)"
status: current
canon: team-abstraction
adrs: ["0113", "0112", "0102", "0034", "0036", "0077", "0081"]
last_reconciled: "2026-08-12"
---

> 📌 **命名换算(ADR 0099,2026-08-08)**:本章旧称的统一资源注册表 `resources.yaml` 已从 team 搬出、升级为**全局能力目录** `team/core/catalog.yaml`(122 条);schema 同步为 `team/core/catalog.schema.json`。语义一字未改 —— Team 从此只留 role/profile/binding。

# team 元模型(坐标系)

> **ADR 0081 迁移边界:**`agent://<role>` 继续作为 OC 内部稳定身份，但当前生成的简化“Agent Card”
> 没有 A2A 1.0 interfaces/capabilities/input-output modes，不再宣称是真正 A2A AgentCard。W6 将删除
> Task capability/delegate_to 与伪 AgentCard 产物，保留同源 Role Descriptor → Hermes description。
>
> 当前状态。team 的**抽象骨架**:谁是节点、资源怎么挂、按什么轴特化、怎么投到各手。
> **本文 = `team-abstraction` 域的 canonical**(坐标系:节点/硬轴/selector/绑定/A2A/IR/adapter)。同域附属(canon_ref)各持不同轴、不重复:
> [`team-core-protocol`](team-core-protocol.md)(core/ 声明协议 + labels-as-domain)· [`flat-artifact-kinds`](flat-artifact-kinds.md)(command/hook kind 机制 + capability-matrix)· [`team-paradigm`](team-paradigm.md)(标准件/个性化)· [`team-roster`](team-roster.md)(角色全景/管理入口)。投影机制见 [`platform-projection`](platform-projection.md);决策史 ADR 0034/0036。

## 一句话

> **资源挂在节点上,被 2 根硬轴限定,按 selector 绑定+就近覆盖,编译期压平成扁平 native profile;能力面单源 Role Descriptor,渲染到各手;所有手(含常驻 Hermes Provider)是平级 adapter。**

## 1. 实体:节点 vs 资源(别混)

- **节点 = profile**:坐标系里的"点"= 一个角色/座位。不是资源,是携带资源的 agent(L2)。
- **资源 = 五平级 kind**:`skill / mcp / cc-plugin / command / hook`(闭集在 `team/core/labels.yaml`;`toolset`/`cli` 已移出=引擎原生默认全开 / 底座)。挂在节点上、沿继承向下传的"装备"。kind 机制详见 [`flat-artifact-kinds.md`](flat-artifact-kinds.md)。
- **匹配键 = name + 描述符**:节点怎么被路由匹配(描述符见 §5),不是 scope 轴。

> 钉死:`profile ≠ skill/mcp/cc-plugin`。业界一致——agent *用* tool,agent ≠ tool。装备随节点走、不独立 scope。

## 2. 坐标轴:2 硬轴 + 开放标签

资源可用性 = `资源 R 对 (节点 × 执行器 × 项目)` 可见。其中**只有 2 根是硬正交轴**。

**判据(借 Linux namespace)**:一根轴是硬轴 ⟺ **改它会改变资源 resolve 成什么**;否则是标签。

| | 取值 | 它管什么 | 为何是硬轴 |
|---|---|---|---|
| **hand**(执行器) | `*` / `hermes` / `claude-code` / `codex`(`labels.yaml` 注册值;`none` 仅代码防御性等价 hermes) | 决定哪类资源**适用**(cc-plugin=claude-code 专属) | 改它 cc-plugin 存不存在 → 解析变 |
| **project** | 全局`*` / `<slug>` | 操作对象 / 租户边界 | 改它看哪块 board、哪份记忆 → 解析变 |

**其余全是闭集标签**(改它不改 resolve,只换分组):`division` · `tier` · `tags`(闭集 + `boundary_only`,仅 `system`/`l3-tool` 两值)。

> ⚠️ **已收敛(flat-artifact-kinds,2026-07-01)**:硬轴集合 `hand/project` 极稳定,已从 roster `axes:` 字段收敛成 `validate_roster` 常量 `HARD_AXES`(单读点的声明不值当作数据字段);校验行为不变(硬轴仍须每条显式声明,4b)。加硬轴 = 改 validator 那一行常量,不再改 roster。

> 标签是**开放集**:迎接未来框架的新 team 概念 = 加一个标签,selector 照常工作,零重构。

## 3. 资源绑定:selector + 就近覆盖(借 K8s RBAC + OverlayFS)

资源不再硬写在每个角色上,而是**声明一个 selector**,gen 期解析、压平到匹配节点。

```yaml
bindings:
  - { give: {cc-plugin: superpowers/superpowers}, select: division == engineering }
  - { give: {mcp: github},   select: division == engineering and hand != hermes }
  - { give: {skill: kanban-orchestrator}, select: name == cto }
```

**就近覆盖(OverlayFS)**:更具体的 selector 胜过更泛的。三层 `select:*`(根)→ `select:division==X`(组)→ `select:name==Y`(个体)= 同一机制的三个高度,旧的 `defaults.plugins`/`division_plugins`/per-role 三特例**合一**。

### selector 语法(最小集)
```
expr   := term (("and" | "or") term)*
term   := "not"? atom
atom   := "(" expr ")" | key op value
key    := 任意硬轴(hand/project)或标签(division/tier/...)或 "name"
op     := "==" | "!=" | "in" | "~"
value  := bareword(路径用 / 分层)| "*" | "[" list "]"   ('in' 用列表)
```
- 求值对象 = 一个 profile 的 `{name} ∪ labels ∪ 硬轴值`。
- `select: "*"` = 全选;省略 select = 不匹配(必须显式)。
- **`~` = 子树/层级前缀**:`division ~ engineering` 匹配【`engineering` 节点本身 + 其所有子孙】
  (`engineering`、`engineering/backend`、`engineering/backend/payments`…)。边界对齐防误伤(`engineeringX` 不算)。
- **就近覆盖判定**:特异度 = (name级, 约束数, 精度分);精度上 `==`/`in` 精确 > `~` 子树,同 op 下**路径越深越具体**(`~ engineering/backend` 盖过 `~ engineering`)。否定绑定(`give` 标 remove)可盖掉组级。

### 组织树:多层 + 按节点加载资源(零父指针)
**组织是一棵树,但树活在 label 命名空间里,不是父子指针。** 把分组标签做成路径(`division: engineering/backend`),
就得到任意深度的组织树;"选一个节点 → 加载该节点及其所有子孙的资源"= 对 `key ~ <path>` 求资源并集:
- **组级绑定用子树**(`select: division ~ engineering`):部门加深成子部门时,子部门**自动继承**组级资源,不掉链。
- **按组织树取资源**:`roster_resolver.scope_resources(roster, "division ~ engineering")` = engineering 子树所有角色资源并集
  (`equip.py --scope` 即用它给"做开发任务的外部手"只圈开发部门的候选)。`project_resources` 是它在 project 轴上的特例。
> 为什么不用 profile 父子树:Hermes 跑扁平 profile;父加载子孙进**单个运行时身份** = 上下文爆炸 + 权限上移(反最小权限)。
> 子树加载只发生在**装备面/作用域圈选**(候选池),不是把子孙塞进某个 agent 的身份;运行时的"树"是看板 orchestrator 链(派卡委派)。

> **生命周期止于 gen 期**:selector 在生成器内求值,出口是 `config.overrides.yaml` 里**展开后的列表**。Hermes/运行期永不见 selector,投影维度不增(防误读①)。

## 4. 投影:adapter 注册表(借编译器多后端 / 六边形)

team/ 是**平台中立顶点**;每只手(含 Hermes)是平级 adapter,消费同一中立源。

```
team/ 中立源(描述符 + labels + bindings + engines 注册表)
   ↓ 一个生成器
 ├─ 中立渲染 → A2A Agent Card(能力真相,hand 无关)
 └─ 平级 adapter(hands.yaml 每条一引擎):
      · hermes-adapter → profile config + description 串(喂原生路由)+ hand:none worker
      · cc-adapter     → .claude/(ruler 后端 + self 补 plugin)
      · codex-adapter  → CODEX_HOME/(ruler 后端 + self 补降级:无 hook→standing 指令)
      · 未来手          → hands.yaml 加一条
```

- **ruler** = 通用扇出后端(rules/skills/mcp 三合一),`engines.<eng>.projection.projector: ruler|self`;self 补 ruler 漏的(plugin、Hermes profile、平台降级)。
- **防误读②**:"Hermes 降 adapter"只指 team/ authoring 中立;Hermes 作脑/board 单写者/dispatcher 的**运行时角色一行不动**。

## 5. 能力描述:Team 单源 → Hermes 路由 + 可移植 AgentCard 投影

role 的能力面 gen 期渲染两份(Hermes 路由 string + A2A Agent Card),二者同源。

> ⚠️ **代码核验更正(2026-07-03)**:`card.skills` **不是 roster 存储字段,是从 `bind ⋈ resources` 派生**(`manifest.py:_a2a_skills_from_resources`;`roster.schema.json` 明注"card.skills 由 bind⋈resources 派生(不存)")。roster 里存的是 `bind`(绑哪些资源)+ 角色 `description`;A2A skills 是绑定的资源集在 gen 期投影出来的。下表"描述符字段"指**派生后的 Card 结构**,非 roster 手写字段。

| 派生出的 Card 结构 | → Hermes string(路由) | → A2A Agent Card |
|---|---|---|
| `skills[].{id,name,description,tags}`(由绑定资源派生) | 拼成 description 段落(决定 decompose 路由) | 原样 emit |
| `name` + 角色一句话 | description 首句 | `name`/`description` |
| identity/creds 声明 | — | `securitySchemes` |
| `capabilities`(streaming 等) | — | `capabilities` |

- **导出=恒等**:Agent Card 不是"转换",是绑定资源的直接投影 → 接任何未来 A2A 框架零摩擦。
- **防误读④**:string 与 Card 都从同一 `bind ⋈ resources` 派生,本质不可漂移;CI 加"同源派生"不变式兜底。

### 5.1 AgentCard 与执行面的接口(ADR 0081)

- `agent://<role>` 的稳定身份与能力描述归 Team；Hermes Card 只保存 assignee，不复制 description/skills。
- 本地执行权限由 Brain surface 与 Hermes worker lane 强制，不编进一套 OC Task Extension。
- Team 不保存 `assigned_tasks[]`；反向工作列表由 Hermes 按 Card assignee 查询/投影。
- AgentCard 是能力发现的可移植投影，不代表本地存在 A2A Task Store。
- 真实独立外部 A2A Agent 可持自己的远端 Task authority；Team 只拥有 AgentCard 与访问指针，
  agentgateway 的薄 lane adapter 把结果回写当前 Hermes Card。

## 6. 部分可见:能力 scope / 强制 / 审计(三正交关注点)

"失明/手面收窄"(ADR 0011 计划一致性)在 v2 拆成三件本质不同的事,各归各轴:

| 关注点 | 由什么决定 | 落在哪 | 答什么 |
|---|---|---|---|
| **能看/能做什么(能力 scope)** | **role** 经 selector 解析的能力清单 | team/ 中立层 | worker 失明、orchestrator 全见 |
| **怎么强制(enforcement)** | **hand** | 各 adapter | hand:none→Hermes 原生三道收窄;外部手→brain-mcp 能力清单端点 |
| **谁做的/能否单独收权(audit)** | **principal** | 连接寻址 | 这卡谁干的;撤某 principal |

**统一原则**:外部手(cc/codex)的能力清单,**与 Hermes 原生给同一 role(hand:none)的收窄面同构**。失明 = "能力清单里没有 team_*/recall_board(full)/plan_commit",不是 env-var。
- **防误读③**:能力 scope 由 role 决定;principal 只管审计,**不缩 worker 的 reflux 可达**(worker 永远持 learn_deposit/recall)。

## 7. 扩展配方(本元模型的两个增长点)

**加一根硬轴(罕见,如未来"租户"):**
1. 它本就能在 selector 里当标签写(`tenant == acme`)——零语法改动;
2. 在 `validate_roster` 的 `HARD_AXES` 常量加 `tenant`(原 roster `axes:` 字段已收敛成此常量);
3. 教投影器按它分区(分 board/creds)——一处。
> 判据守门:只有"改它 resolve 变"才配当硬轴;否则留标签。预计终身封顶 3–4 根。

**加一只手(如 codex):**
1. `hands.yaml` 加一条引擎(binary/profile_root/projection/projector);
2. 写一个 adapter(`bridge/<hand>/apply.sh`)或复用 ruler 后端;
3. 中立源 + 能力描述**零改动**——"加一路 = 写一个 adapter 文件"(已实测)。

## 8. ADR 0036 演进:底座对称 + Manifest IR + projector 三段式

元模型在 ADR 0036 落成**编译器三段式**(前端 substrate → IR manifest → 后端 projector),把 §1-7 的坐标系真正跑通成两条使用线:

- **底座对称(§1-3 的补全)**:资源(skill/mcp/plugin/toolset)从"被节点 selector 选中的字面物"升为**带 labels 的第一公民**,落 `team/core/catalog.yaml`(单一真相源,合并旧 tools.yaml + capability-descriptions.yaml + plugins.yaml)。**同一 `selector_match`** 既跑在角色上(`roles_matching`)也跑在资源上(`select_resources`)——`~` 子树同样适用。binding 的 `give` 除字面 ref 外可写 `{select:<资源selector>}`(profile-selector → resource-selector 的对称边,gen 期展开)。**不造第二套 selector 引擎**:对称靠"同一引擎 + 资源也当带 labels 的实体"。
- **Manifest IR(§4 投影的中间表示)**:`team/materialize/model/manifest.py` 把"选谁"与"怎么落地"切开。两条线产同一个 Manifest(`target`/`identity`/`enforcement`/`resources`):**profile 线** `manifest_for_profile`(看板/work,带 identity=SOUL/A2A Card/路由串)· **equip 线** `manifest_for_scope`(咨询/装备,profile-independent,无 identity)。平台无关、确定性、可对拍(`manifest.schema.json`)。
- **projector 单入口(§4 adapter 的后端)**:`projector.py` 的 `project(manifest, engine)` 按 `hands.yaml` 的 `projection.projector` 分流——**ruler**(equip/scope 线,真投 rules+mcp+本地 skill 到平台原生位)前置、**self**(profile/worker 线=gen-profiles/cc-apply)兜底,缺 ruler→guard 降级。CC 的 `projector` 已从 self flip 到 ruler(equip 线);worker 失明面仍归 cc-apply(self)。
- **失明结构不变式**:team/core/catalog.yaml 结构上不含 brain-mcp 板/特权工具 → equip/ruler 投不出板权限(§6 的 enforcement 延续)。
- **治理同样对称**:checkup.resource_health 与 validate_roster 把治理/校验对象从 profile 扩到 resource。

> 决策史与取舍见 ADR 0036;投影机制细节见 [`platform-projection.md`](platform-projection.md)。

## 关联
- ★ [`resource-model.md`](resource-model.md)(ADR 0047/0048)—— 本骨架"资源(skill/mcp/plugin)"那一层的**分层精化**:底座(brain-mcp/gateway/引擎/db/toolset,不进 roster)/ 资源(内容件含·服务件指针)/ profile(自包含分发单元);+ 两使用模式(A严/B松)+ squad↔roster 边界。
- ADR 0034(本模型决策锚)· ADR 0036(底座对称 + IR + projector)。
- [`team-roster.md`](team-roster.md)(角色全景)· [`platform-projection.md`](platform-projection.md)(投影机制)· [`control-plane.md`](control-plane.md)(部分可见的运行态)。
- 执行计划:[`team-refactor-v2-execution-plan.md`](team-refactor-v2-execution-plan.md)。
