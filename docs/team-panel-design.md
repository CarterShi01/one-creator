# Team 管理面板设计 — 在 WebUI 看到并管理我的 team

> ⚠️ **已被取代(2026-06-21)→ [`design/team-portal-ui.md`](design/team-portal-ui.md)**(resource-centric 资源管理总门户,v2 元模型后从 0 重设计)。本文是 **role-centric org-chart 旧设计**(v2 前),其 4 个已实现视图(Graph/Roster/Reuse/Calibrate)在新设计里降级为镜头之一并入。保留作决策史 + webui fork plumbing 实现参考。

> 目标:在 webui 里**看到全局 + 钻取每层/每角色/每工具的能力(skill+tool+来源)+ 体现复用层级 + 每个 skill/tool 详情 + (未来)LLM 命中率校准节点定位**。
> 经 3 路 OSS 调研(2026-06)。数据真相源已就位:`team/core/roster.yaml`(角色元数据单一源)· `team/plugins.yaml`(CC 插件+共享层)· `team/engines.yaml`(引擎)· `team/routing.md`(任务→角色+交接)· `docs/super-team-map.md`(L0–L6)· `team/HANDS.md`(L4a/L4b)。

## 0. 调研定论(先定方向,别造错轮子)
- **没有现成的"agent team 能力浏览器"** 能一站满足这 5 点。业界 OSS 要么是 flow/graph 编排器(Langflow/Flowise/Dify),要么是观测/回放(AgentOps/Phoenix)——都不解决"org 能力目录 + 来源 + 复用层级"。→ **自建面板,借模式**(glue-only)。
- **建在 WebUI fork 上(决定性)**:`vendor/hermes-webui` 是**无构建** vanilla JS(`static/*.js` + Python `server.py` 静态/`/api`),已自带 `static/kanban-graph.js`(cytoscape+dagre 的**角色+实时状态 DAG**:状态着色、`@assignee`、running 脉冲、跨角色 handoff 蚂蚁线)+ **js-yaml 已 vendored**。→ 加个 "Team" tab = 1 个 nav 按钮 + 1 个 panel div + 1 个 `team.js`,**roster 几乎免费渲染**;图库/YAML 解析/动画都现成。
- **Hermes Studio 弃用**:重 React/Vite 构建 + 数据模型是活 API(非 repo YAML)+ 这套双 server(gateway:8642 / dashboard:9119)下它的 skills/memory/config 面板是黑的(见记忆 `hermes-agent-pin-upgrade-decoupled-from-studio`)。借灵感不建在它上。
- **评测(未来 #5)= promptfoo**(MIT、本地、最简):golden set `task→expected-role` → 把 cto 路由包成 custom provider → `equals` 断言 → per-role 命中率;~20 行 sklearn 出混淆矩阵 + precision/recall。线上漂移以后再加 Langfuse。

## 1. 借哪些模式(自建,但不从零想)
| 来源 | 借什么 | license |
|---|---|---|
| **Paperclip** | org 图脊:角色 + 层级 + 目标级联(贴你 L0–L6) | MIT |
| **AutoGen Studio "Gallery"** | 共享组件库被多 team 引用 = 你的**复用层**心智 | MIT(维护放缓,只借模式) |
| **Langflow / React-Flow**(你已用 cytoscape) | 画布 + 节点 inspector 面板 | OSS |
| **AgentOps / promptfoo** | #5 评测/命中率(直接接,不自造) | MIT |
| **net-new(业界没有)** | **能力来源徽章 + 复用二部图** | 你的差异化 |

## 2. 数据来源(全部已是单一真相源,面板只读不改)
| 面板要什么 | 读哪 |
|---|---|
| 角色元数据(role/tier/division/autonomy/hand/toolsets/skills/mcp/does) | `roster.yaml` |
| 每角色 CC 插件 + 共享层(shared / shared_engineering / per-role) | `plugins.yaml` |
| 引擎(CC/Codex…)+ descriptor | `engines.yaml` |
| 任务→角色路由 + 交接链 + 护栏 | `routing.md` |
| 层级模型(L0–L6 / L4a-L4b)| `super-team-map.md` / `HANDS.md` |
> 最便宜实现:`server.py` 静态服 `team/*.yaml`,前端 **js-yaml 客户端解析**(零后端改动);或加只读 `GET /api/team`。先走静态+客户端解析。

## 3. 信息架构(5 个视图)
### V1 · 全局视图(L0–L6 org 图)
cytoscape+dagre(复用 kanban-graph)。节点按**层**分组:L0 创始人 → L1 Hermes → L2 cto+Kanban → L3 角色(按 division 11 组)→ L4a Agent hand(每角色的引擎)/ L4b Tool hand(MCP/CLI)→ L5 workspace。角色按 division/autonomy 着色,按 tier 排。**一眼看清整支团队**。

### V2 · 角色钻取(点角色 → 侧栏)
identity(SOUL `does`)· autonomy 类 · **手**(引擎,来自 engines.yaml)· toolsets · **skills(带来源徽章)** · **CC 插件**(plugins.yaml)· MCP 工具 · **路由**(routing.md:什么任务进它 + 上下游交接链)。

### V3 · 能力详情(点 skill / tool / 插件)
是什么 · **来源徽章**(见 §4)· **被哪些角色用(复用计数)** · 指向出处(repo/marketplace/自建文件)· 是 base 层还是角色专属。

### V4 · 复用视图(差异化核心)
**二部图**:共享能力(`document-skills`=全员 / `superpowers`=工程 / `marketingskills`=gtm / `deep-research`=共享)作 hub 节点,边扇出到所有引用它的角色,标 **"被 N 个角色复用"**。直接把 plugins.yaml 的 `shared / shared_engineering / roles` 结构画成"复用层级"。

### V5 · 命中率校准(未来,promptfoo)
golden set `task→expected-role` → 跑 cto 路由 → **混淆矩阵(expected×actual)+ per-role precision/recall**。off-diagonal = 该收紧的 routing.md 边界。面板里一个"校准" 子 tab 渲染 promptfoo 导出的结果。

## 4. 能力来源徽章(net-new;每个 skill/tool 都打标)
`Hermes 自带`(bundled skill / toolset)· `OSS 插件`(superpowers/wshobson/knowledge-work/marketingskills/seo-geo/official/semgrep + marketplace)· `MCP 手`(playwright/lark/n8n…)· `自建`(encoding-review/social-media-cn…)· `共享层`(shared / shared_engineering / shared-gtm → 复用徽章)。
→ 让你一眼分清:**哪些是抄的现成、哪些是自建、哪些是跨角色复用**——正好回答你"体现复用层级 + 来源"。

## 5. 分期落地(建在 WebUI fork;全英文 commit,社区可回流)
- **P1 看到 + 钻取**:Team tab + roster 表(按 division 分组)+ V1 全局图(CTO→division→role,autonomy 着色)+ V2 角色侧栏(能力 + 来源徽章)。纯前端读 YAML,最便宜。
  → ✅ **已实现**(webui fork `oc-deploy` commit `e641a79d`):`static/team.js` + Team rail tab + 只读 `/api/team`(api/routes.py 读 team/*.yaml 原文,前端 js-yaml 解析)。**要看到:重建 webui 容器**(`docker compose up -d --build hermes-webui` 或 up.sh,= L6 改栈,你执行)。
- **P2 复用 + 详情**:V4 复用二部图("被 N 角色用")+ V3 skill/tool 详情(来源+复用+出处链)。
  → ✅ **已实现**(fork `3ab34383`):Reuse 视图 = **能力 × 角色矩阵(业界 skills-matrix 范式)**——初版用同心圆 bipartite,~65 节点毛球化;按对比研究([visvar abdelaal2022](https://visvar.github.io/assets/pdf/abdelaal2022comparative.pdf))矩阵更适合"看复用密度",且本就是 skills-matrix 标准范式。行=能力(按复用数降序,最共享在顶=复用层级)、列=角色(按 division 分组+列头着色)、单元格按来源着色;hover 行/列→高亮、点击→能力/角色详情。能力详情抽屉(来源/被 N 角色用/出处链)保留。org Graph 也加了 hover 邻居高亮(closedNeighborhood)。同 P1 重建生效。
- **P3 活地图**:把 V1 与 kanban-graph 的 `@assignee`/running 实时叠加融合 → org 图实时点亮"谁在干"。
  → ✅ **已实现**(fork `oc-deploy` `4a2df73e`):Graph 视图角色 ring 按当前 Kanban 任务状态点亮(running=琥珀+脉冲 / blocked=红 / ready=蓝)+ ●N 活跃任务数;读 `/api/kanban/board`(只读),活跃时每 9s 自轮询,离开 Team 面板/切 Roster·Reuse 即停。同 P1/P2 一起重建 webui 生效。
- **P4 校准**:promptfoo golden set + 路由 provider + 混淆矩阵/命中率 子 tab → 校准 routing.md。
  → ✅ **已实现**(fork `oc-deploy` `95f6dba0` + repo `team/eval/`):**引擎=开源 promptfoo**(不自造);`team/eval/`(promptfooconfig + golden.csv + router_provider 基线 + summarize 适配 + sample)产出扁平 `eval-summary.json`,webui **Team→Calibrate** 视图读 `/api/team/eval` 渲染总命中率 + per-role precision/recall/F1 + 混淆矩阵(off-diagonal=该收紧的 routing.md 边界)。混淆矩阵=前端计数,无 sklearn。基线 sample 实测 81%(4 处误路)。

## 6. 实现要点(WebUI fork)
- **最终架构(2026-06,fork `a2797660`)= 真正的 tab,完全照搬 kanban**(放弃了中间的"浮层"hack——它是覆盖在别的 tab 上,不是干净切换)。机制与 chat→kanban 一模一样:
  - rail Team 按钮 `switchPanel('team')` → 显侧栏 **`#panelTeam`(左信息:stats/图例/钻取详情)** + main 区 **`#mainTeam`(中间大树:org tree/roster/reuse/calibrate)**,靠 `main.showing-team` 切换、chat 被换走(非覆盖)→ 调 `loadTeamPanel()`(仿 `loadKanban`)。
  - 视图切换(Graph/Roster/Reuse/Calibrate)在 `#mainTeam` 头部(仿 kanban 的 board/graph 切换);点节点 → 左侧 `#teamDetail` 显示来源徽章详情。
  - **入侵足迹(原有文件,排除新增 team.js/team_routes.py)≈44 行**:index.html(`#panelTeam`+`#mainTeam`+按钮)· panels.js(`showing-*` 列表加 `'team'` ×3 + `loadTeamPanel` 钩子 + 离开停 live)· style.css(`#mainTeam` 显隐规则 + chat `:not(.showing-team)`)· routes.py(4 行分派)。**与 kanban 同类接法 → 风格一致,冲突点都是"往数组加 'team'"级、秒级 resolve。**
  - 逻辑全在 `static/team.js` + `api/team_routes.py` 两个新文件。**重建用 `scripts/up.sh`**(static 烤进 `:base`)+ 硬刷新。
  - ⚠️ 踩坑史:① 初版塞进 300px 侧栏(中间 chat 没切走);② 二版做成全屏浮层(覆盖在别 tab 上,不干净)。最终照 kanban 做成真 tab。
- **入口层级**:左 rail **与 Chat/Kanban 平级**的一个新按钮,点进去 = 独立 Team 面板(不是嵌在别的面板里)。§3 的 4 个视图放在 **Team 面板左信息列的 view 切换器**。
  ```
  左 rail(平级):[Chat] [Kanban] [Team★] [Memory] …
        Team 面板内部切换:全局L0–L6图 | 角色钻取 | 复用图 | 能力详情 | 命中率校准
  ```
- nav:`index.html` 加一个 `data-panel="team"` 按钮(rail + 移动 sidebar 各一,仿 kanban);panel = 一个 DOM div;refresh 钩子仿 `kanbanGraphOnData()`。
- 数据:静态服 `team/*.yaml` + 前端 js-yaml 解析(已 vendored);或只读 `/api/team`。
- 渲染:新 `static/team.js`,复用 `kanban-graph.js` 的 cytoscape+dagre + legend/tooltip。
- 纪律:社区可回流 → **代码与 commit 全英文**(同 kanban-graph)。
- 真相源不在 webui:面板只读 `team/*.yaml`;改 team 仍改 repo 的 roster/plugins(单向)。

## 源
[Paperclip](https://paperclip.ing/) · [AutoGen Studio](https://github.com/microsoft/autogen) · [Langflow](https://github.com/langflow-ai/langflow) · [Dify](https://github.com/langgenius/dify) · [AgentOps](https://github.com/AgentOps-AI/agentops) · [promptfoo](https://github.com/promptfoo/promptfoo) · [DeepEval ToolCorrectness](https://deepeval.com/docs/metrics-tool-correctness) · [Langfuse](https://github.com/langfuse/langfuse) · 本地:`vendor/hermes-webui/static/kanban-graph.js`(复用基座)· Hermes Studio `github.com/JPeetz/hermes-studio`(弃用,借灵感)。
