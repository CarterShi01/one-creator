---
doc: plan
title: "Cockpit Project 工作台与 Central Desk：规格与实施计划"
status: done
owner: architect
summary: "把 Project 详情页从单页 ObjectSection 堆叠改成四标签工作台（概览/意图/记忆/工作项），接通此前物理不可见的 Project Intent（页面查询索引、正文按需，并补上其从未存在的持久化），修好记忆只有链接没有正文与工作项断链两处缺口，并把 Central Desk 独立成中心存储面板。竣工修订见正文首节：计划里的项目「文件」标签是错的——Desk 是 principal 级、放不属于项目的散件，属于项目的是记忆。"
design_refs: ["project-intent", "per-project-home", "cockpit-layout", "platform-projection"]
last_reconciled: "2026-08-17"
---

# Cockpit Project 工作台与 Central Desk

> **已实施(2026-08-17)。** 本节是**竣工修订**,记录计划与落地的差异;下文原文保留,
> 因为差异本身比一份被改得看不出走过弯路的计划更有价值。
>
> **① 项目工作台是四标签,不是五标签 —— 计划里的「文件」页是错的。**
> 计划让它挂 `DeskBrowser rootPath="projects/<slug>"`。这在模型层就不成立:
> `desk.files` 的 scope 是 **principal**(`durable/desks/{principal}`,`arbitrary-files`),
> 存的是**未整理的**与 **common** 文件,即**不属于任何项目**的东西 —— 那正是它的定位。
> 那个标签因此凭空发明了一条 project↔Desk 绑定,并指向一个**没有任何代码强制**的目录约定。
> 属于项目的是**记忆**(`project.memory`)与 **Work Unit**(`work.unit`),都归 Memory authority、
> 按项目寻址。故终态:概览 / 意图 / 记忆 / 工作项,Desk 只作为独立中心存储面存在。
>
> **② `DeskBrowser` 没有 `rootPath`,Desk 面板没有分区导航。**
> 前者存在的唯一理由是给项目页重锚,随 ① 一并删除;后者(全部/项目/收件)的两个前缀都是
> 臆造 —— Desk Authority 不强制任何目录约定,凭空造分区就是断言一个不存在的结构。
>
> **③ 计划 §3.3 的 ref 正则是错的。** 节点 id 的权威形态是 `[ICADE]-[A-F0-9]{12}`
> (`project-intent/model.py:33`),不是计划里猜的那个。已按权威模式实现。
>
> **④ 计划 §4 阶段 A 的两个前提是错的**,已在 A0/A4 就地更正并保留论证:
> `_repo.project_intent_api()` 不存在(改用既有 `brain-mcp/app/project_intent_api.py`);
> `_scope_to_principal` **不能**加过滤(违反它自己的「声明期不分区」规则)。
>
> **⑤ 回收站按诚实降级实现。** `storage/desk.py` 确认**没有枚举 trash 的能力**
> (刻意排除在目录投影外),故只列本次会话中亲手回收的条目,不伪造一个可浏览的回收站。
>
> **⑥ 记忆页是单文档形态,不是清单。** Memory Authority 的公开 ref 是
> `memory://project/<slug>` —— **整个项目一个**;给一份文档配选择器是在暗示不存在的选择。
>
> **⑦ 额外完成(超出本计划范围):Project Intent 持久化接线。**
> 计划假设"绑端口是配置活" —— 错的。`project-intent/` 根本没有存储实现。已新增
> `brain-mcp/kernel/project_intent_rows.py`(接中心 Object DB 既有的 `project_intent_node` 表),
> 补两个派生分配器,并从 `storage/core/layout.yaml` 删掉已成谎言的 `project.intent` 条目。
>
> **未做:** `e2e/visual.spec.ts` 像素快照回归(项目页 DOM 大改必然全红,需人工逐张过目后
> `--update-snapshots`);`/api/resource/read`(项目资料仍是死链,见收尾报告)。


> **以下为实施前原文,保留不改。** 三个决策点已由创始人裁定：
> ① Project Intent 走「索引进快照 + 正文按需」；② Project 详情页做成标签页工作台；
> ③ Desk 双向都做（独立中心面板 + 项目页内嵌子树）—— **③ 的后半在实施中被推翻,见上方竣工修订 ①**。

## 1. 目标与验收

**目标**：在一个 Project 里能看到它的记忆、它的意图、它的工作项、它的文件；Desk 成为真正的中心存储面板。

**验收（可验证）**：
1. 打开任一 project 详情页，存在五个标签：概览 / 意图 / 记忆 / 工作项 / 文件。
2. 「意图」标签渲染该 project 的 Project Intent 节点树（kind/state/title + typed links），点开单节点能读到 `body` 正文。
3. 「记忆」标签点开任一条能读到正文（复用 `/api/memory/read`），不再只是一串死链接。
4. 「工作项」标签每行可点击，跳到 `WorkItemDetail`（`v=workitem&workitem=<id>`）。
5. 「文件」标签展示该 project 的 desk 子树（`projects/<slug>/`），与独立 Desk 面板共用同一组件。
6. 独立 Desk 面板有面包屑、搜索、排序、可用的回收站（列表选择而非手填 32 位 id），且从 LORE 段独立出来。
7. `cd cockpit/panel && npm run build && node dist/smoke.js` 全绿；`python3 brain-mcp/tests/selftest_persona.py` 与 `selftest_project_intent.py` 全绿；`python3 tools/gen-cockpit-artifacts.py --check` 无漂移。

## 2. 假设与设计选择

**已核实的前提（不要再假设 PANEL_SURFACE 是闸门）**：
- `brain-mcp/kernel/boundary/surface.py:92` 的 `surface_for()` 无条件 `return FULL_SURFACE`，
  而 `FULL_SURFACE = COCKPIT_SURFACE | PANEL_SURFACE`（`persona.py:589`）已含全套 `project_intent_*`。
- `cockpit/panel/src/tunnel.ts:227` 的 `callTool()` 原样透传工具名，panel 侧无 allowlist 校验。
- `contract/brain-surface.gen.ts` 的 `BRAIN_PANEL_SURFACE` 全仓无 import，是纯文档产物。
- 结论：**接 Project Intent 不需要动安全边界、不需要 ADR**（ADR 0091：认证是唯一权限边界，
  隔离在每请求行粒度的数据归属层）。这是契约 + 投影 + UI 三层的活。
- `storage/core/layout.yaml:81-87` 已绑 `project.intent` → `durable/git/projects/{project}/intent`，
  存储侧就绪。未绑定时 manager fail closed，投影侧必须把它渲染成「源不可达」而不是「没有意图」。

**设计选择**：
- **Intent 取数**：索引进快照 + 正文按需。选项曾是「全部按需」与「整图进快照」。选前者因为
  快照有 metadata-only 纪律（ADR 0062），整图带 `body` 会让每次刷快照广播全部节点正文；
  而全部按需又做不出项目卡上「3 条未裁决假设」这类徽标。**与 notebook 完全同构**
  （索引进快照、正文走 `/api/notebook/read`），不发明第二套做法。
- **命名撞车必须修**：`CockpitSnapshot.intents`（`IntentStatus`）是**公网写提案队列**，
  与 Project Intent 同名不同物。新字段一律用 `project_intent` 前缀，且在契约注释里点明区别。
- **Desk 组件复用**：项目页「文件」标签与独立 Desk 面板共用一个 `DeskBrowser` 组件，
  靠 `rootPath` prop 区分。绝不写两份文件浏览器。

## 3. 契约先行

### 3.1 `cockpit/contract/snapshot.ts` — 新增 intent 索引

```ts
/** 一个 Project Intent 节点的**索引行**。正文(`body`)恒不在此 —— 走按需端点。 */
export interface ProjectIntentNode {
  ref: string;                    // project-intent://<project>/<node-id>
  kind: "intent" | "constraint" | "assumption" | "decision" | "evidence";
  state: "proposed" | "accepted" | "rejected" | "superseded" | "archived";
  title: string;
  /** 只属于 assumption。 */
  truth?: "unknown" | "supported" | "refuted";
  /** 只属于 intent。 */
  refinement_mode?: "all" | "any";
  ordinal?: number;
  revision?: number;
}

export interface ProjectIntentEdge {
  source: string;
  relation: "refined_by" | "constrained_by" | "supported_by" | "conflicts_with" | "supersedes";
  target: string;
}

/**
 * 一个 Project 的意图图索引。
 *
 * ⚠️ 与 `CockpitSnapshot.intents`(`IntentStatus`)**同名不同物**：那个是公网侧写提案队列，
 * 这个是 Project 内部的规范图(ADR 0109)。永不合并。
 *
 * `null` = 源不可达(未绑 $OC_PROJECT_INTENT_STORE 或 manager 抛错)，
 * `{nodes: [], ...}` = 权威确认这个项目一条意图都没有。两者渲染必须不同。
 */
export interface ProjectIntentGraph {
  project_ref: string;
  fingerprint: string;
  nodes: ProjectIntentNode[];
  edges: ProjectIntentEdge[];
  root_intents: string[];
  /** 图自检错误(环、跨 project 边、目标 kind 不合法)。 */
  errors: string[];
}
```

`BrainSnapshot` 增一个可选键：

```ts
  /** 逐 project 的意图图索引，键是 project slug。缺省 = 源不可达；{} = 确认没有。 */
  project_intents?: Record<string, ProjectIntentGraph> | null;
```

### 3.2 `cockpit/contract/cockpit.ts` — `ProjectCard` 增字段

```ts
  /**
   * 该项目的意图图索引(ADR 0109)。metadata-only，不含节点正文。
   * `null` = 源不可达；`{nodes: []}` = 确认没有意图。
   * ⚠️ 与 `CockpitSnapshot.intents` 无关，见 `ProjectIntentGraph` 注释。
   */
  project_intent?: ProjectIntentGraph | null;
```

### 3.3 新端点 `GET /api/project-intent/read`

```
GET /api/project-intent/read?ref=project-intent://<project>/<node-id>&byte_budget=65536
→ 200 { ref, content, truncated }
→ 400 { error: "bad_ref" } | 404 { error: "not_found" } | 503 { error: "brain_unreachable" }
```

与 `/api/memory/read` 逐字同构（同样的 `boundedText` 预算裁剪、同样的 `tunnelAs(principal)`）。
底层调 `project_intent_get`。

## 4. 实施步骤

每步 2–5 分钟，独立可验。

### 阶段 A：Brain 侧出 intent 索引

**A0**（核实后新增）— 两个前提已核对，与初稿不同，按此为准：

1. **不存在 `_repo.project_intent_api()`**。`brain-mcp/_repo.py` 只有
   `project_api / goal_api / memory_api / desk_api / …`，没有 project-intent 的。
   但**已经有** `brain-mcp/app/project_intent_api.py`，它在第 21-22 行用
   `importlib.import_module("project-intent.manager")` 载入了 `ProjectIntentManager`
   （目录名带连字符，不能直接 import，这是它存在的原因）。**复用它，不要往 `_repo.py` 加函数。**
2. **`ProjectIntentManager().invoke()` 不能裸调**。`project_intent_api.py:52-60` 的 `_guard`
   会按 project 的 board 做 `SCOPE.check_sync(board, name)`，越权时抛 `ProjectIntentScopeDenied`。
   MCP 工具路径经 `reflect.register_tools(..., guard=_guard)` 挂上了它；
   **适配器绕过 manager 直调就等于绕过这道 scope 闸**。适配器必须自己先过 `_guard`。

**A1** — 新建 `brain-mcp/app/adapters/project_intent.py`：

```python
"""Metadata-only projection over the Project Intent graph (ADR 0109).

⚠️ 经 `project_intent_api._guard` 逐项目过闸后才查图。裸调
`ProjectIntentManager().invoke()` 会绕过 `SCOPE.check_sync` —— 那道闸是
多用户下「这个 principal 能不能看见这个项目」的唯一强制点。
"""

import _repo
import egress as W


def index(principal=None):
    """Per-project intent graph index. Node bodies never enter this projection."""
    _repo.ensure_brain_mcp()
    import projects_registry as projects
    import surface as SURFACE
    import project_intent_api as API

    owner = str(principal or "founder").strip().lower()
    declarations = projects.declarations()
    founder = owner in SURFACE.cockpit_principals()
    slugs = tuple(sorted(declarations)) if founder else tuple(projects.projects_for_member(owner))

    out = {}
    for slug in slugs:
        try:
            API._guard("project_intent_query", {"project": slug})
            graph = API.ProjectIntentManager().invoke(
                "project_intent_query", project=slug, depth=8)
        except API.ProjectIntentScopeDenied:
            # 越权:这个项目对该 principal 根本不该存在。跳过 = 键缺失,
            # 与"源不可达"同形 —— 这是刻意的,不给探测者留下可区分的信号
            continue
        except Exception:
            # 单个项目读失败不拖垮整份快照;缺键 = 那个项目源不可达
            continue
        out[slug] = W.project_intent_snapshot(graph)
    return out
```

*验证*：
```
cd brain-mcp && python3 -c "import _paths; from adapters import project_intent; print(project_intent.index())"
```
未绑 `$OC_PROJECT_INTENT_STORE` 时预期返回 `{}`（每个项目都被 `StoreError` 跳过），
**这时投影层必须渲染成「源不可达」而不是「没有意图」** —— 见 §6 风险表第一行。

**A2** — `brain-mcp/kernel/boundary/egress.py` 增 `project_intent_snapshot(raw)`，紧跟 `desk_snapshot` 之后。
**关键：显式剔除 `body`**，只放行索引字段：

```python
def project_intent_snapshot(raw):
    """Project Intent graph index. Node bodies have no output slot (ADR 0062)."""
    source = raw or {}
    nodes = []
    for item in (source.get("nodes") or [])[:500]:
        item = item or {}
        nodes.append({key: item.get(key) for key in
                      ("ref", "kind", "state", "title", "truth",
                       "refinement_mode", "ordinal", "revision")
                      if item.get(key) is not None})
    edges = [{key: edge.get(key) for key in ("source", "relation", "target")}
             for edge in (source.get("edges") or [])[:2000] if edge]
    return {"project_ref": str(source.get("project_ref") or "")[:2048],
            "fingerprint": str(source.get("fingerprint") or "")[:128],
            "nodes": nodes, "edges": edges,
            "root_intents": [str(r)[:2048] for r in (source.get("root_intents") or [])[:200]],
            "errors": [str(e)[:512] for e in (source.get("errors") or [])[:50]]}
```

*验证*：在 `brain-mcp/tests/` 加一条断言 `"body" not in` 任一输出节点；跑该 selftest。

**A3** — `brain-mcp/app/snapshot.py`：
- 第 32 行附近加 `from adapters import project_intent as A_project_intent`
- `_build` 里 `desk` 那行之后加 `pintents, sources["project_intents"] = probe(A_project_intent.index, principal=principal)`
- snap dict 里 `"desk": desk,` 之后加 `"project_intents": pintents,`
- `selftest()` 第 397 行的源集合里加 `"project_intents"`

*验证*：`python3 brain-mcp/app/snapshot.py --selftest`

**A4** — **不要**往 `_scope_to_principal`（snapshot.py:187）里加 `project_intents` 过滤。

初稿曾要求加，核对后判定为错：该函数的 docstring 明确分区规则是
「声明期的不分区（projects / areas / goals / team / infra / health / notebook），
运行期的归人（WorkItem / Card / Run / 待人项 / cron）」。
Project Intent 是**声明期**对象（`storage/core/layout.yaml:81-87`：durable git、
`authority: project-intent`），按这条规则不进运行期裁剪。

它的隔离已经在 A1 的适配器里完成了——`projects_for_member(owner)` 圈定 slug 集
＋ 逐项目过 `_guard`。这与 `adapters/memory.py` 用 `allowed_projects=allowed` 的做法同构。
在两个地方各写一份判据，正是 `_scope_to_principal` docstring 警告的
「手领得到但座舱看不见」那类最难查的不一致。

*验证*：`brain-mcp/tests/` 加一条：以非成员 principal 调 `adapters.project_intent.index()`，
断言返回的字典里没有该 principal 无权的 slug 键。

### 阶段 B：Panel 投影与端点

**B1** — 契约落地：把 §3.1 写进 `cockpit/contract/snapshot.ts`，§3.2 写进 `cockpit/contract/cockpit.ts`。

*验证*：`cd cockpit/panel && npx tsc --noEmit`

**B2** — `cockpit/panel/src/project.ts`：`toProjectCard()` 结尾（`goals: rec.goals,` 那行旁）加：

```ts
    // 意图图索引。snap.project_intents 整体缺失 = 源不可达(null)；
    // 有字典但没这个 slug 的键 = 那个项目单独读失败，同样是 null，不是"没有意图"。
    project_intent: snap.project_intents == null
      ? null
      : snap.project_intents[rec.slug] ?? null,
```

*验证*：`cd cockpit/panel && npm run build && node dist/smoke.js`

**B3** — `cockpit/panel/src/authority.ts` 加 `projectIntentReadRequest(url)`，仿 `memoryReadRequest`：
校验 `ref` 匹配 `/^project-intent:\/\/[a-z0-9][a-z0-9._-]{0,62}\/[A-Z]-[0-9a-z-]{1,64}$/`，
不匹配返回 `{error:"bad_ref"}`。**路径穿越必须在这里挡住**，理由同 `deskPath`。

*验证*：`panel/src/smoke.ts` 加断言：`["../x","project-intent://a/../b","x"].every(v => "error" in projectIntentReadRequest(...))`

**B4** — `cockpit/panel/src/server.ts` 在 `/api/memory/read`（第 980 行）那块之后加同构路由：

```ts
  if (path === "/api/project-intent/read") {
    if (req.method !== "GET") return send(res, 405, { error: "method_not_allowed" });
    const checked = projectIntentReadRequest(url);
    if ("error" in checked) return send(res, 400, { error: checked.error });
    try {
      const node = await callTool("project_intent_get", { node_ref: checked.ref }, tunnelAs(principal)) as
        { body?: string };
      return send(res, 200, { ref: checked.ref, ...boundedText(String(node?.body ?? ""), checked.byteBudget) });
    } catch (error) {
      if (error instanceof TunnelUnreachable) {
        return send(res, 503, { error: "brain_unreachable", detail: error.detail });
      }
      return send(res, 404, { error: "not_found" });
    }
  }
```

*验证*：`node dist/smoke.js`；手工 `curl 'localhost:<port>/api/project-intent/read?ref=project-intent://one-creator/I-001'`

**B5** — `cockpit/web/src/api.ts` 加客户端，紧邻 `readMemory`（第 373 行）：

```ts
export function readProjectIntentNode(ref: string, byteBudget = 64 * 1024): Promise<MemoryBody> {
  return call(`/api/project-intent/read?ref=${encodeURIComponent(ref)}&byte_budget=${byteBudget}`);
}
```

### 阶段 C：Project 工作台

**C1** — 新建 `cockpit/web/src/components/project/ProjectWorkspace.tsx`。
把 `ResourceObjectPage.tsx:170-248` 的 `ProjectObject` 拆成外壳 + 五个标签体。
标签状态进 URL（`useParam("ptab", { defaultValue: "overview" })`），理由与 `ProjectDomain` 的 `dim` 一致：
「某个项目的意图页」要能被收藏和分享。

标签闭集：`overview | intent | memory | workitem | file`。

**C2** — `components/project/IntentTab.tsx`：按 `root_intents` 起根，沿 `refined_by` 递归渲染树；
`constrained_by` / `supported_by` / `conflicts_with` 作为节点下的行内 chip。
- `project_intent === null` → 「Project Intent 源不可达，不等于这个项目没有意图。」
- `nodes.length === 0` → 「Authority 已确认这个项目还没有意图节点。」
- `errors.length > 0` → 顶部红条列出（环 / 跨 project 边 / 目标 kind 非法）
- 点节点 → `readProjectIntentNode(ref)` 拉正文，右栏 `<pre className="oc-notebook-text">` 渲染。
  复用 `MemoryDomain` 的 `oc-notebook` 三栏骨架，不新造 CSS。
- `assumption` 且 `truth` ∈ `unknown|refuted` → 标 `var(--warn)`；这是「还没裁决的前提」，
  是这一页最该被看见的东西。

**C3** — `components/project/MemoryTab.tsx`：拿 `project.memory_refs`，
点开走 `readMemory(ref)`。**直接复用 `MemoryDomain` 的 open/loading/error 三态逻辑**——
把那段抽成 `useResourceBody(reader)` hook 放 `web/src/useResourceBody.ts`，两处共用，不复制。

**C4** — `components/project/WorkItemTab.tsx`：修断链。
现有 `RelatedActivity`（`ResourceObjectPage.tsx:560-587`）的过滤逻辑照搬，
但每行改成 `<button>`，`onClick` 走新加的 `onOpenWorkItem(id)` prop。
`Shell.tsx` 已有 `openWorkItemById`（第 306 行在用），把它透传下来即可，不新写跳转。

**C5** — `ResourceObjectPage.tsx` 的 `ProjectObject` 改为直接 `return <ProjectWorkspace … />`，
并把 `onOpenWorkItem` 从 `ResourceObjectPage` 的 props 一路透传（`Shell.tsx` → `MapDomain` → `ResourceObjectPage`）。

*阶段 C 验证*：`cd cockpit/web && npm run build && npx playwright test --config playwright.ui-contract.config.ts ui-contract/breakpoints.spec.ts`
（快照会变，需 `--update-snapshots` 并人工过一眼）

### 阶段 D：Desk 双向

**D1** — 新建 `cockpit/web/src/components/desk/DeskBrowser.tsx`：
从现有 `DeskDomain.tsx` 抽出浏览逻辑，签名：

```ts
export function DeskBrowser({ rootPath, dense, onError }: {
  /** 浏览的根。"" = principal 的 Desk 根；"projects/<slug>" = 项目子树。 */
  rootPath?: string;
  /** 内嵌进项目工作台时用紧凑排布。 */
  dense?: boolean;
  onError?: (message: string) => void;
})
```

一切路径运算相对 `rootPath`，且**向上导航不得越过 `rootPath`**（内嵌时不能爬到别的项目）。

**D2** — `DeskBrowser` 补三件现在缺的：
- **面包屑**：`rootPath` 之后每一段可点，替换掉只有「上一级」的现状
- **搜索 + 排序**：名称过滤 + 按 名称/大小/mtime 排序（`mtime` 快照里已有，现在完全没用上）
- **建目录改内联输入**：干掉 `window.prompt`（`DeskDomain.tsx:71`）

**D3** — 回收站修成可用。现状是手填 32 位 trash id（`DeskDomain.tsx:89`），等于不可用。
改成：调 `desk_list` 列回收区 → 渲染成可选列表 → 选中调 `restoreDesk(id)`。
若 Desk Authority 没有列回收区的能力，**如实降级**：保留输入框但注明「需要 trash id，
由回收操作的返回值给出」，并在 trash 成功后把返回的 id 显示出来可复制——不要假装它好用。

**D4** — `DeskDomain.tsx` 改成薄壳：页头 + `<DeskBrowser />`，
并按 `docs/design/per-project-home.md` §2 的 Catalog 语义分区加顶部导航
（`project.docs` / `project.notes` / `project.resources` / `work.unit`），
让人知道自己在哪一块存储上，而不是面对一棵无名目录树。

**D5** — `nav.ts` 把 `desk` 从 `LORE` 挪出。
`LORE` 的语义是「我已经想明白的东西」（见 `contract/surface.ts` 里 `LoreKey` 的注释），
中心存储不属于那儿。新增：

```ts
/** 中心存储：Storage custody 下的文件面。它既不是"已想明白的东西"(LORE)，
 也不承载异常(故不进 DOMAINS)，自成一段。 */
export const STORE: { key: StoreKey; label: string; Icon: LucideIcon }[] = [
  { key: "desk", label: "存储", Icon: FolderOpen },
];
```

同步改 `contract/surface.ts`：`LoreKey` 去掉 `"desk"`，新增 `export type StoreKey = "desk"`，
`RailKey` 并上 `StoreKey`。`LeftRail.tsx` 在 LORE 段之前渲染 STORE 段。

**D6** — `ProjectWorkspace` 的「文件」标签挂 `<DeskBrowser rootPath={`projects/${slug}`} dense />`。

*阶段 D 验证*：`cd cockpit/web && npm run build`；
手工过一遍：项目页文件标签不能爬出 `projects/<slug>/`；独立面板面包屑/搜索/排序可用。

### 阶段 E：收口

**E1** — `python3 tools/gen-cockpit-artifacts.py --check`。若因 `project_intent_*` 报漂移，
跑不带 `--check` 重生成并提交生成物。

**E2** — 全量：
```
python3 brain-mcp/app/snapshot.py --selftest
python3 brain-mcp/tests/selftest_persona.py
python3 brain-mcp/tests/selftest_project_intent.py
cd cockpit/panel && npm run build && node dist/smoke.js
cd cockpit/web && npm run build
```

**E3** — 更新 `docs/design/cockpit-layout.md`：记录 Project 工作台五标签与 Desk 从 LORE 独立出来
这两处现状变更，接上 provenance。**设计文档是积分（现状），不写进 ADR**——
本轮没有不可逆决策，不开 ADR。

## 5. 不做（YAGNI）

- **不动 `PANEL_SURFACE`**：已核实它不是运行时闸门，动它是纯噪音。
- **不在 cockpit 里做 intent 编辑**：`project_intent_*` 的写面（create/patch/accept/reject）
  这轮不接。先解决「看不见」，写面是另一张卡。
- **不重命名 `CockpitSnapshot.intents`**：撞车用注释点明即可；改字段名要动公网写提案全链路，
  超出本轮范围。
- **不给 Desk 做在线编辑器**：与 notebook 同一条纪律——cockpit 不做编辑器。

## 6. 风险

| 风险 | 缓解 |
|---|---|
| `$OC_PROJECT_INTENT_STORE` 未绑时全域 fail closed，意图页恒空 | A1 里单项目读失败只跳过该 slug；UI 严格区分 `null`（源不可达）与 `[]`（确认没有）。绑定前这一页显示「源不可达」是**正确行为**，不是 bug |
| 逐 project 查图在项目多时拖慢快照 | `query_graph` 是纯内存图运算，无 N+1 IO；若实测慢，退到只查 `root_intents` + 一层，depth 从 8 降到 2 |
| 非 founder 经 `project_intents` 泄漏他人项目标题 | A1 适配器内 `projects_for_member` 圈定 + 逐项目过 `project_intent_api._guard`（与 `adapters/memory.py` 同构）；**不**在 `_scope_to_principal` 再裁一次，理由见 A4 |
| visual 快照大面积失效 | 阶段 C 结束时一次性 `--update-snapshots`，人工过目而非盲目接受 |
