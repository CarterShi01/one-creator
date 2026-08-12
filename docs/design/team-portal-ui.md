---
doc: design
title: "Team 资源管理总门户 UI(从 0 重设计 · resource-centric · webui Team tab)"
status: current
adrs: ["0034", "0036", "0037"]
last_reconciled: "2026-08-08"
---

> 📌 **命名换算(ADR 0099,2026-08-08)**:本章旧称的统一资源注册表 `resources.yaml` 已从 team 搬出、升级为**全局能力目录** `team/core/catalog.yaml`(122 条);schema 同步为 `team/core/catalog.schema.json`。语义一字未改 —— Team 从此只留 role/profile/binding。

# Team 资源管理总门户 UI

> **取代** ~~docs/team-panel-design.md~~(旧设计,已随 ADR 0057 P3.2 出清)(role-centric org-chart 旧设计,v2 元模型前);旧 4 视图(Graph/Roster/Reuse/Calibrate)作为镜头之一并入本设计。
> 状态:**已实现并部署(创始人 2026-07-04 确认):数据层(`gen-portal-view.py`→`team/.gen/portal.json`)+ webui 前端 8 镜头均已就绪可看**;本章保留设计论证与信息架构作现状真相。 缘起:v2 元模型(ADR 0034/0036/0037)后 team 的中心从"角色"变成"资源",且 team = 我所有 agent 工具的**资源管理器**(治理资源 + 分发到下游手)。webui 的 Team tab 要重做成一个**独立的资源管理总门户**,从不同视角看同一真相源。
> 调研:现有 UI(原 team-panel-design,已退役删除 + `gen-roster-view.py`)+ 业界资源门户范式(Backstage/Port/DataHub/AWS Resource Explorer/npm·crates + 矩阵/血缘可视化论文,2026-06 subagent 实证)。

## 1. 心智转向:role-centric → resource-centric(为什么从 0)

旧设计(team-panel-design.md)的中心是**角色组织树**(L0–L6 org chart,点角色看它的能力)。v2 后这个中心错位了:

| | 旧(role-centric) | 新(resource-centric) |
|---|---|---|
| 中心对象 | role(组织树节点) | **resource**(skill/mcp/cli/plugin/toolset,68 个) |
| 真相源 | roster.yaml + plugins.yaml + hands.yaml(三表) | **team/core/catalog.yaml**(统一注册表)+ roster bindings/selector |
| 角色的地位 | 主角 | **资源的一个消费者 + 一个镜头** |
| 缺的主线 | —— | **分发管线**(真相源→selector→manifest→projector→手) |

**门户的心智(钉死)**:team = 资源管理器。资源是一等公民;角色是消费者;手是分发目标;**"声明→编译→分发"是贯穿主线**。门户回答三个问题 + 一个操作层:

1. **库存(Inventory)**:我有哪些资源/角色/面?(浏览/搜索/分面)
2. **关系(Relationships)**:谁用什么、复用密度、缺口/孤儿?(矩阵 + 反向依赖)
3. **管线(Pipeline/Dispatch)**:一个资源怎么从真相源流到某只手?改它冲击谁?(血缘 DAG + 影响分析)
4. **操作(Operate)**:治理/分发/质量(面 & 生命周期 / 体检 / 校准)

## 2. 数据模型:门户只读这一个派生产物

真相源不在 webui(铁律)。前端**永不在 JS 复刻 v2 binding/selector 逻辑**(避免声明↔现实漂移,延续 `gen-roster-view` 原则)。新增一个 gen 步把全部视图所需数据一次性派生:

```
roster.yaml + team/core/catalog.yaml ──(gen 期跑 Python,持 selector 引擎)──▶ team/.gen/portal.json
                                  team/materialize/compile/views/gen-portal-view.py
                                  复用 roster_resolver.* + manifest.* + checkup.*
team_routes.py  GET /api/team/portal  ──▶ portal.json(整包)
                GET /api/kanban/board ──▶ 实时态(已有)
前端 team.js 只渲染,不算绑定。
```

`portal.json` schema(全部已有查询函数可产):

| 段 | 内容 | 来源函数 |
|---|---|---|
| `resources[]` | 每资源:name·kind·labels·does·marketplace·**consumers[](反向依赖=哪些角色 resolve 到它)**·health(orphan/new/thin) | `load_resources` + 反查 `resolve_resources` |
| `roles[]` | 每角色:role_view(division/tier/autonomy/hand/is_orchestrator)+ resolved resources | `role_view` + `resolve_resources` |
| `matrix` | 资源×角色 三态(direct / inherited-via-selector / none) | `resolve_resources` + bindings 来源标注 |
| `pipeline` | 边:resource/role → selector(binding)→ manifest → projector → hand | `manifest_for_profile` + `engine_for_hand` |
| `marketplaces` | 9 源 + 每资源 provenance | `plugin_marketplaces` |
| `health` | 孤儿/薄描述/稳定混淆/0 派工 | `checkup.{resource_health, audit, usage}` |
| `planes` | 面↔profile↔工具(consult/discuss/equip/orchestrate/team-ops) | roster + ecosystem-glue-plan |

> 三态单元格 = 把 selector 继承语义画进 UI(direct=role.bind / inherited=组级 binding 就近覆盖 / none)。这是 v2 独有、旧 UI 没有的信号。

## 3. 信息架构(门户骨架,借 Backstage + Port/AWS Views)

像一个独立系统,不是一个图表:

```
┌ 左 rail(与 Chat/Kanban 平级):[Team★] ────────────────────────────┐
│ ┌ 门户左栏 ─────────┐  ┌ 主区(镜头切换)──────────────────────┐ │
│ │ 🔍 全局搜索(search-first)                                      │ │
│ │ ── 镜头(lens)──   │  │  [目录] [矩阵] [管线] [组织] [面&生命周期] │ │
│ │ • Home(概览)     │  │  [体检] [来源] [校准]                      │ │
│ │ • 我的已存视图★    │  │                                          │ │
│ │   - 孤儿资源       │  │      ← 当前镜头的主视图渲染在这里 →        │ │
│ │   - 按 hand 分组   │  │                                          │ │
│ │   - 新增/弃用      │  │                                          │ │
│ │ ── 分面 facet ──   │  │                                          │ │
│ │ kind / hand /      │  │                                          │ │
│ │ project / division │  │                                          │ │
│ │ / marketplace      │  └──────────────────────────────────────┘ │
│ └────────────────────┘  (点任意资源/角色 → 右侧详情抽屉)            │
└──────────────────────────────────────────────────────────────────┘
```

三个一等公民(门户的灵魂,旧设计没有):
- **Search-first**(DataHub):自由词 + 结构化(`kind:cli hand:hermes label:none`),`label:none` = 孤儿。
- **已存视图(Saved Views,Port + AWS Resource Explorer Views)**:把"分面+排序+分组"存成左栏命名镜头 —— **同一真相源切多镜头,门户最高杠杆**。内置几个动态视图(label 谓词,AWS Resource Groups 式):孤儿资源 / 按 hand / 新增·弃用 / 按 marketplace。
- **资源详情抽屉**(见 §5):任何视图点节点都弹同一份详情。

## 4. 八个镜头(同一 portal.json,不同视角)

### L1 · 目录(Catalog,默认)— Backstage Software Catalog 范式
主表。顶部 **Kind 切换**(skill/plugin/cli/toolset/mcp + role + plane);列随 kind 变(资源:name/kind/marketplace/consumers 数/health;角色:name/division/hand/tier/orchestrator)。左栏 facet(hand/project/division/marketplace)。**label 变可排序列**(AWS Tag Editor)。**行内联 health 徽章**(孤儿 0 消费者 / 新增 / 薄描述 / Tier)——管理者从列表层即可分诊(DataHub)。`Owned/All/Starred` 切换(唯一贴"管理者"心智的轴)。
→ 这是"我有哪些资源"的事实标准浏览面;取代旧 Roster 表(角色只是 kind=role 的一档)。

### L2 · 复用矩阵(Reuse Matrix)— seriated heatmap,资源×角色
**行=资源(按复用数降序/聚类)· 列=角色(按 division 分组)**;单元格三态色:**直接持有 / 就近继承得到 / 无**。**seriation 排序**(biclustering/spectral)逼出对角块 = "资源簇↔角色簇"。hover 行/列高亮,点单元格→看这条 binding 从哪来。
→ 依据:>20 节点稠密二部关系,矩阵在共邻/组任务上稳赢 node-link 与 bipartite(Ghoniem/Okoe/Abdelaal);不排序=噪声(Behrisch)。取代旧"同心圆 bipartite 毛球"。可加 **资源×手** 矩阵(投影面)。

### L3 · 管线 / 血缘(Pipeline / Lineage)— dagre 分层 DAG ★新主视图
分层:**真相源(roster+resources)→ selector/binding(解析+继承)→ manifest(IR)→ projector(ruler/self)→ 手(cc/codex/hermes)**。点任一资源 → **高亮整条上下游血缘链**(dbt `selectNode` 式)+ 右侧 panel 列直接上下游。**影响分析**(杀手交互):"改这条 resource / roster 这一行 → 冲到这几只手 / 这几个角色"。**Inframap 式默认聚合**(只显四阶段主干)+ 懒展开某资源的解析细节;manifest→多手的稠密扇出用 **NodeTrix 内嵌小矩阵** 防毛球。
→ 这是"team 分发到下游工具"的可视化,旧设计完全没有,是 resource-manager 心智的核心。技术契合:dbt docs 本身就是 cytoscape.js 渲染血缘,OC 已有 cytoscape+dagre。

### L4 · 组织(Org / Roster)— 角色组织树 + 实时态(旧 V1+V3 并入)
保留旧 org tree(division→role,autonomy 着色,◇ 脑侧,tier 排)+ kanban 实时 ring(running 琥珀脉冲/blocked 红/ready 蓝,读 `/api/kanban/board`)。**但它现在是镜头之一,不是门户主轴**——回答"谁是谁、谁在干",不回答"有什么资源"。

### L5 · 面 & 生命周期(Planes & Lifecycle)★新 — 操作面
两块:① **功能面图**:consult(team-consult)/ discuss(team-discuss)/ equip / orchestrate(cto)/ team-ops(team-builder)各一条线 + 对齐的 profile + `/team` 入口。② **team-builder 9 站生命周期**:澄清→搜内部→搜外部→评估→写取→vet→装部署→验证→维护,每站标出接的 glue 工具(oc-discover/oss-health/vet/checkup…)+ 该工具是否 live(deploy 装没装)。
→ 把"team 作为资源管理器的操作流程"可视化;点某站 → 看它的工具 + 文档(team-ops-lifecycle)。

### L6 · 体检 / 治理(Stewardship / Health)★新 — 管理者 dashboard
读 `checkup` 信号:**孤儿资源**(0 消费者)· **薄描述执行角色** · **稳定混淆对 + 磁铁角色** · **0 派工角色**(--usage 动态下线候选)· 资源健康(重复/膨胀)。每条带 STEWARDSHIP 动作指针(合并/sharpen/下线=disable或删)。
→ 旧设计没有治理视图;这是"管理资源"的核心操作台。

### L7 · 来源 / 供应链(Sources / Marketplaces)★新 — 信任脊
9 个 marketplace + 每资源 provenance:**来源声明 + verified/unverified 切分(PyPI 式)+ 被 N 角色依赖(crates Dependents 式)**。一眼分清:抄的现成 / 自建 / 跨角色复用。
→ 资源来自生态,"谁背书、来源在哪"必须可见(供应链安全心智,接 vet 节点)。

### L8 · 校准(Calibrate)— promptfoo 路由 eval(旧 V5 保留)
golden set task→role → 混淆矩阵 + per-role precision/recall。off-diagonal = 该收紧的边界。读 `/api/team/eval`。

## 5. 资源详情抽屉(收敛标签集,任何镜头点节点都弹它)

借数据目录共识 + npm/crates 侧栏:
- **Overview**:does 描述 · labels · kind · **规范 Identifier**(= 投影/分发引用名)
- **Provenance**:marketplace 来源 + url + license + verified/unverified
- **Dependents(反向依赖)**:被哪些角色/手引用(crates "Dependents" 式;= 复用计数)
- **Provisioning**:投影到哪些手 + **一行分发/安装命令**(VS Code Identifier 式;CTA 置顶)
- **Lineage mini**:这条资源的真相源→手缩略血缘(点开进 L3)
- **Health**:孤儿/薄/弃用状态 + STEWARDSHIP 动作

角色详情抽屉同构:identity(SOUL does)· hand · resolved 资源(标 direct/inherited)· bindings · A2A Agent Card(`.gen/agent-cards/<role>.json`)· 路由面。

## 6. 可视化选型(带实证依据,别用错范式)

| 视图 | 范式 | 依据 |
|---|---|---|
| 资源↔角色关系 | **seriated heatmap 矩阵**(非 bipartite/node-link) | 矩阵在 >20 节点稠密图的共邻/组任务稳赢(Ghoniem/Fekete 2004 · Okoe TVCG 2018 · Abdelaal 2022);排序是命门(Behrisch CGF 2016) |
| 真相源→手管线 | **dagre 分层 DAG + 点选高亮血缘 + 影响分析** | 追路径是 node-link 唯一不可替代强项;dbt/DataHub lineage 事实标准,dbt 本就 cytoscape.js |
| 大规模可读 | **排序 + 聚类 + 筛选 + 懒展开**(非把节点缩小) | Behrisch seriation · Inframap 聚合 · NodeTrix 局部内嵌矩阵 |
| 组织树 | cytoscape+dagre(复用 kanban-graph) | 已有 |

**一句话**:关系用排序矩阵、管线用分层 DAG,两者各在实证甜区,**别再用一张 bipartite 同时干两件事(毛球根因)**。

## 7. 实现路径(glue-only,建在现有 webui fork)

- **底座不变**:vendor/hermes-webui fork(无构建 vanilla JS + cytoscape+dagre + js-yaml 已 vendored)。Team tab 的 rail/panel/切换 plumbing **已存在**(team-panel-design.md §6),本设计是**数据模型 + 视图的演进**,非新框架。
- **数据 plumbing(关键改动)**:新增 `team/materialize/compile/views/gen-portal-view.py`(复用 roster_resolver/manifest/checkup 产 `portal.json`)+ team_routes 加 `GET /api/team/portal`。**前端零绑定逻辑**。CI 加 portal.json 重生成校验(同 roster.v1.json)。
- **真相源单向**:门户只读;改 team 仍改 repo 的 roster/resources(bindings)。
- **代码 + commit 全英文**(社区可回流,同 kanban-graph)。

### 分期(P1-P4 全部代码完成,待 deploy 视觉验证)
> 进度(2026-06-21):**P1 ✅ P2 ✅ P3 ✅ P4 ✅ 代码完成**(one-creator `work/team-portal-ui` 数据层 + fork `oc-deploy` 前端;全程 node 逻辑实测 + 语法验证;视觉验证需 deploy)。8 镜头:Catalog/Reuse/Pipeline/Planes/Health/Sources(新)+ Graph/Roster/Calibrate(旧并入)。唯一运行时依赖:动态用量(L6 0派工)需 live board 的 checkup --usage。
| 期 | 交付 | 价值 |
|---|---|---|
| **P1 资源库存** | gen-portal-view + /api/team/portal + **L1 目录**(kind 切换/facet/health 徽章/label 列)+ 资源详情抽屉 + search-first | 立刻"看到我所有资源",中心转向资源 |
| **P2 关系 + 已存视图** | **L2 复用矩阵**(seriated 三态)+ 已存视图(孤儿/按 hand…)+ Dependents | 看复用密度 + 多镜头 |
| **P3 管线** | **L3 血缘 DAG**(真相源→手 + 点选高亮 + 影响分析)+ L7 来源/信任脊 | "分发到下游"可视化(resource-manager 核心) |
| **P4 操作面** | **L5 面&生命周期** + **L6 体检治理 dashboard** + L4 组织实时态并入 + L8 校准保留 | 完整操作台 |

> L4(组织)/L8(校准)是旧实现并入,P1 起即可显示(降级为镜头);新主轴 L1/L2/L3 优先。

## 8. 关联 / 取代
- **取代** ~~docs/team-panel-design.md~~(旧设计,已随 ADR 0057 P3.2 出清)(role-centric 旧设计;其 4 视图作镜头并入)。
- 元模型 ADR 0034(资源/selector)· 0036(team/core/catalog.yaml/manifest/projector)· 0037(面↔profile)· `team-meta-model.md` · 工具选型裁决见 [`team-roster.md`](team-roster.md) §team-ops 现状(原 glue-plan 已退役)。
- 数据派生延续 `gen-roster-view.py` 原则(JS 不复刻绑定)。
- 业界范式源:Backstage Catalog/CatalogGraph · Port/AWS Resource Explorer Views · DataHub/OpenMetadata lineage · npm/PyPI/crates 信任脊 · 矩阵(Ghoniem/Okoe/Abdelaal/Behrisch)· lineage(dbt/DataHub)· Terraform/Inframap/NodeTrix。
