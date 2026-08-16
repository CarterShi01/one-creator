# notebook 座舱只读页 —— 规格与实施计划

> **状态:** draft-for-review · 权威决策见 [ADR 0090](../adr/0090-notebook-read-only-page-in-cockpit.md)
>
> **目标:** 在 oc-cockpit 加一个 **只读** 的 notebook 页:列索引 → 搜索 → 打开看原文。
>
> **不包含:** 编辑器、markdown 富文本、写冲突策略、挂载改 `rw`、块编辑器、SQLite 索引、
> 搬迁 chat-graph 的 `packages/notebook`。**写继续走既有的 `notebook_capture`。**

---

## 0. 一句话

**后端 100% 就绪,前端写 UI 也已存在,唯一缺的是读界面。本轮只加页面 + 一条按需读正文端点。**

---

## 1. 现状(逐条核实,2026-08-04)

| 件 | 位置 | 状态 |
|---|---|---|
| `list_(limit)` | `brain-mcp/native/notebook/notebook_tools.py:68` | ✅ |
| `read(relpath, limit)` | 同上 `:54` | ✅ |
| `search(query, max_hits)` | 同上 `:31` | ✅ |
| `capture(...)` | 同上 `:108` | ✅ |
| MCP 读面 | `recall_notebook(query\|path)` `recall_api.py:83` | ✅ 在 `COCKPIT_SURFACE` |
| MCP 写面 | `notebook_capture` `notebook_api.py:37` | ✅ 座舱 + Panel Bot |
| 座舱快照索引 | `snapshot.py:183` → `learning.notebook` | ✅ **已在** |
| 前端写 UI | `ActionDomain.tsx:352` `captureNote()` | ✅ **已在** |
| **前端读 UI** | — | ❌ **本轮要做** |

**关键约束:** 座舱 UI 由 **panel 进程**服务,它连的是 `brain-mcp-cockpit-bot :8933`
(`cockpit/docker-compose.yml:105`),即 `PANEL_SURFACE` —— 而 `recall_notebook`
**当前不在该面**。不扩面,页面拿不到正文。

---

## 2. 设计

### 2.1 数据流

```
索引(已在快照)          learning.notebook  ──→  列表渲染,零新请求
                                                  ↓ 点开某一篇
正文(按需,不进快照)   GET /api/notebook/read?path=…
                          → panel: partner 硬拒
                          → callTool("recall_notebook", {path})
                          → brain :8933
```

**快照恒 metadata-only(ADR 0062)一个字不放松** —— 正文永不进快照。

### 2.2 三条硬约束

1. **partner 不可读** —— `principal.kind === "partner"` 直接 403。沿用 `server.ts:740`
   既有的「写全开、读限 scope」不对称,**在服务端拒,不靠 UI 藏**。
2. **路径必须被约束** —— `path` 只接受 notebook 相对路径;`..` / 绝对路径一律拒。
   (`notebook_tools.read()` 侧本就有校验,这里是纵深第二道。)
3. **正文有上限** —— 复用 `read(limit=20000)` 的既有上限,不放大。

### 2.3 页面形态

- **左:索引**(来自快照)—— 按目录分组、可搜索、默认折叠
- **右:正文**(按需)—— `<pre>` 原文渲染,**不做 markdown 富文本**("查看原文"是需求本身)
- 顶部:搜索框 → 走 `recall_notebook(query=)`(可后置,首版用前端过滤索引即可)

---

## 3. 实施计划

### W0 —— 面扩张(brain 侧)

1. `brain-mcp/gate/persona.py`:`recall_notebook` 并入 `PANEL_SURFACE`(43 → 44)。
   新增常量承载或并入既有 notebook 相关常量,**不塞裸串**。
2. 更新 `persona.py:309` 那条注释 —— 它现在写着"读面进 Bot 面是有前置的",
   前置已由 ADR 0090 论证掉(威胁模型不同 + partner 硬拒),**改成指向 0090**,不要只删。
3. 若有 `PANEL_SURFACE` 基数断言,同步更新(**不得只删不补**)。

**验收:** `PANEL_SURFACE` = 44 且含 `recall_notebook`;`HAND`/`COCKPIT` 不变。

### W1 —— 读端点(panel 侧)

`cockpit/panel/src/server.ts` 加 `GET /api/notebook/read`:

- **放在 partner 只读闸之后**(与 capture 相反 —— capture 故意在闸前,read 必须在闸后)
- 或显式 `principal.kind === "partner"` → 403
- `path` 校验:非空、无 `..`、非绝对路径
- `callTool("recall_notebook", { path }, tunnelAs(principal))`
- 错误映射:brain 不可达 → 503;未找到 → 404

**验收:** founder 能读到正文;partner 得 403;`..` 得 400。

### W2 —— 契约与导航

1. `cockpit/contract/surface.ts`:`NAV_KEYS` 加 `"notebook"`,并归入合适的 rail
   (建议第二区"已经在跑的"之后、DOMAINS 之前,或独立一格 —— 实现时按左栏语义择一)。
2. `cockpit/web/src/nav.ts`:加 rail entry(label「笔记」,`BookOpen` 图标已 import)。
3. `cockpit/contract/page-filters.ts`:加 `notebook` 的 filter(建议 `q` 搜索、`dir` 目录)。

**验收:** 左栏出现入口;URL 可直达;`--check` 类生成物同步。

### W3 —— 页面

`cockpit/web/src/components/NotebookDomain.tsx`(参照 `GoalDomain` 430 行 / `CronDomain` 72 行,
预期 200–280 行):

- 读 `snapshot.learning.notebook` 渲染索引
- 点开 → `readNote(path)` → `<pre>` 显示
- `cockpit/web/src/api.ts` 加 `readNote()`,照 `captureNote()` 的形状
- 顶层视图分派里接上(参照 `MapDomain` 的 `kind` 分派)

**验收:** 能列、能点开、能看到原文。

### W4 —— 文档回灌

- `docs/design/action-plane.md §8`:三接点 → **四接点**(读 / 写 / 觉 / **浏览**);
  删「它没有自己的页面」,改为「有一个只读页;编辑仍在 Obsidian」。
- `cockpit/contract/notebook.ts`:那两条 ❌ 改写 —— 保留「不做编辑器」,删「不铺列表页」,
  并指向 ADR 0090。
- `docs/design/2-interfaces/interfaces.md`:`PANEL_SURFACE` 43 → 44。
- `docs/design/3-surfaces/surfaces.md`:新增 notebook 视图。
- ADR 0090 翻 `accepted`。

---

## 4. 验收标准

1. 座舱左栏有笔记入口,能列出 notebook 索引。
2. 点开任一篇能看到 **markdown 原文**。
3. partner 主体访问 `/api/notebook/read` 得 403。
4. 快照里**没有**正文(只有索引)。
5. `HAND_SURFACE` / `COCKPIT_SURFACE` 基数不变;`PANEL_SURFACE` 43 → 44。
6. `/notebook` 挂载仍为 `ro`。
7. 四道 semantic 闸 + `validate-adr` + cockpit 契约 `--check` 全绿。

---

## 5. 从 chat-graph 抄到的(备将来开写时用)

本轮只读,以下两条**不触发**,但记下来免得将来重踩:

- 写盘必须**避开 `.obsidian/`、`.trash/`** 等 Obsidian 系统目录
- 旧笔记缺 `id` frontmatter 时**惰性生成、不写回**(避免一接入就全量改写 vault)
- 文件名 `<title-slug>-<6char-ulid>.md` 可让改标题时引用不断 —— OC 现有笔记是纯名无 id,
  要不要迁移是独立议题,**本轮不做**
