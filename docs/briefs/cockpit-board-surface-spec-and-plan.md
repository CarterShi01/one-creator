# Cockpit 看板面(切能力)规格与实施计划

> **状态:** draft-for-review
>
> **权威决策:** [ADR 0083](../adr/0083-board-capability-projection-into-cockpit.md)(看板切能力)、
> [ADR 0082](../adr/0082-reach-tiering-open-controlled-uncontrolled-surfaces.md)(穿透分级)。
> **现状真相层:** [`docs/design/opc-cockpit.md`](../design/opc-cockpit.md) §4.3、
> [`docs/design/6-infra/infra.md`](../design/system-topology.md) §7。
>
> **本计划包含:** 看板读投影(板/图/卡详情)、四动作写闭集、Brain 侧面门扩展、Cockpit 契约/投影/前端、验收门。
>
> **本计划明确不包含:** chat 面(ADR 0082 私域不可控面)、拖拽改依赖、`kanban_claim`、`kanban_sweep`、
> 解除阻塞/改指派/改优先级(Brain 侧无工具,P3)、反代 Hermes WebUI、引入图库、分页/虚拟滚动。

---

## 0. 一句话

**不搬 UI,搬能力。** 看板 = 一组 read model + 一个四动作写闭集;chat 因不在闭集里而**结构性不可表达**。

---

## 1. 地基盘点(已核实,不是估计)

| 能力 | 位置 | 状态 |
|---|---|---|
| `subgraph(root_id, board, limit)` | `brain-mcp/native/kanban/kanban_tools.py` | ✅ 返回 `{root_id, cards[], links[], truncated}`,cards 带 **depth** |
| `board_digest(board, since_event_id, limit)` | 同上 | ✅ 已在快照 `kanban` 源 |
| `active_runs(board, limit)` | 同上 | ✅ 已在快照 `runs` 源,带 `dependencies` |
| `get(task_id, board)` | 同上 | ✅ 含 `body`/`comments`/`attachments`/`context` = **正文** |
| `complete/block/claim/cancel/comment` | 同上 + `intent/cockpit/cockpit_api.py` | ✅ 已注册 COCKPIT_SURFACE,带 run-id 守卫 |
| 唯一写路径 | `brain-mcp/native/hermes_native.py` | ✅ 全仓唯一 `hermes_cli` import,不裸操作 sqlite |
| 快照多源容错 | `brain-mcp/projection/snapshot.py` | ✅ 每源独立 `probe()`,失败 `ok:false` 不抛 |
| Bot 工具三段(Registry/Manifest/Router) | `oc-cockpit/panel/src/bot/` | ✅ 9 工具已跑通 |
| 准入 / ACL / 审计 | `oc-cockpit/shared/admission.ts` + tailscale sidecar | ✅ 已部署 |

**结论:最贵的部分已经建完。本轮是把有限的命令闭集接上去。**

---

## 2. 硬约束(违反即回退,不是建议)

| # | 约束 | 为什么 |
|---|---|---|
| **C1** | **卡详情绝不进快照** | `get()` 含 `body`/`comments` = 正文;快照恒 metadata-only(ADR 0062)。走按需端点 |
| **C2** | **run-id 守卫穿透到 UI** | `complete/block` 原样回传 `expected_run_id`;`stale:true` **禁止自动重试**,只能刷新 + 告知人 |
| **C3** | **`truncated` 必须显式呈现** | 图被截断时装作完整 = 让人照着不完整的图做决定 |
| **C4** | **`root_card_ref` 为 null 要 fail-soft** | binding saga 尚未落地,迁移期必然出现 null;不得报错/空白页 |
| **C5** | **DAG 不上卷到 WorkItem 层** | 看板是 Card 层的东西,合并会污染两边读模型 |
| **C6** | **Partner fail-closed** | `board.*` 全部 `audiences:[founder]`;读也按 `projectRef ∩ public` 裁 |
| **C7** | **不引图库** | `subgraph` 自带 depth + 边是单类型 parent→child,图接近树 |

---

## 3. 读模型契约

### 3.1 `BoardProjection`(板,进快照)

```ts
interface BoardProjection {
  board: string;                    // board slug
  cursor: number;                   // 事件游标
  columns: {
    running: BoardCardBrief[];
    ready:   BoardCardBrief[];
    blocked: BoardCardBrief[];
  };
  recent_events: BoardEvent[] | null;
}

interface BoardCardBrief {
  id: string;
  title: string;
  assignee: string | null;
  status: BoardCardStatus;          // 见 §3.3 状态闭集
  priority: string | null;
  run_id: string | null;            // = current_run_id,写动作要原样回传(C2)
}
```

### 3.2 `CardGraph`(图,进快照,按 root 出)

```ts
interface CardGraph {
  root_id: string;
  cards: Array<{ id: string; title: string; assignee: string | null;
                 status: BoardCardStatus; depth: number }>;
  links: Array<{ parent: string; child: string }>;
  truncated: boolean;               // true 时前端必须显式呈现(C3)
}
```

### 3.3 状态闭集与 legacy 映射

Hermes 生产态 `ready / running / blocked / done / archived`,另有 legacy `triage / todo / scheduled / review`。

**契约只暴露 5 个生产态**,legacy 在 Brain 投影侧归并:

| Hermes 原值 | 契约值 |
|---|---|
| `ready` / `todo` / `scheduled` / `triage` | `ready` |
| `running` | `running` |
| `blocked` / `review` | `blocked` |
| `done` | `done` |
| `archived` | `archived` |

> ⚠️ 归并发生在 **Brain 投影侧**,不在前端 —— 否则每个消费者都要自带一份映射表。

### 3.4 `BoardCardDetail`(卡详情,**按需,不进快照**)

```ts
interface BoardCardDetail {
  id: string; title: string; status: BoardCardStatus;
  assignee: string | null; priority: string | null;
  run_id: string | null;
  body: string | null;                                   // 正文
  result: string | null;
  parents: Array<{ id: string; result: string | null }>;
  comments: Array<{ author: string; body: string }>;     // 正文
  attachments: Array<{ filename: string; content_type: string; size: number }>;
}
```

---

## 4. 写动作闭集

| 工具 id | 复用 Brain 工具 | 入参 | effect / authorization | audiences |
|---|---|---|---|---|
| `board.comment` | `kanban_comment` | `task_id, body` | write / preview | founder |
| `board.complete` | `kanban_complete` | `task_id, result, expected_run_id` | write / preview | founder |
| `board.block` | `kanban_block` | `task_id, reason, expected_run_id` | write / preview | founder |
| `board.cancel` | `kanban_cancel` | `task_id` | write / preview | founder |

**不放行**(逐条理由见 ADR 0083 §3):`kanban_claim`(与 dispatcher 抢 run)· `kanban_sweep`(家务)·
改依赖边(改执行计划)· 解除阻塞/改指派/改优先级(Brain 无工具)。

### 4.1 stale 处理契约

```text
调用 board.complete / board.block
  └─ 返回 { ok: false, stale: true }
       ├─ ❌ 禁止:自动重试、静默吞掉、以 ok 呈现
       └─ ✅ 必须:刷新该卡 → 呈现「这张卡已被推进(run 已变)」→ 由人重新决定
```

---

## 5. 实施分期

### P0 — 读:板 + 图

**Brain(one-creator)**

1. `brain-mcp/projection/adapters/kanban.py`
   - 加 `graph(root_id, limit)` 薄封装 → `kanban_tools.subgraph()`
   - 加 `_normalize_status()` 做 §3.3 legacy 归并,`digest` / `runs` / `graph` 共用
2. `brain-mcp/projection/snapshot.py`
   - 新增 `board_graphs` 源:对每个有 `root_card_ref` 的 active WorkItem 出一张图
   - 走既有 `probe()` 容错;取不到就省略键,**不出空对象**
3. `brain-mcp/projection/egress.py` — 白名单加图字段(id/title/assignee/status/depth/links/truncated)
4. 自测:`brain-mcp/tests/selftest_projection_board.py`
   - 正例:图带 depth、links 完整
   - **负例**:legacy 状态被归并、`truncated` 透传、无 root 时省略键而非 `{}`

**Cockpit(oc-cockpit)**

5. `contract/board.ts` — §3 全部类型 + `BOARD_CARD_STATUS` 闭集
6. `contract/cockpit.ts` — `CockpitSnapshot` 加 `board: BoardProjection[] | null`、`board_graphs: CardGraph[] | null`
   (`null` = 源不可达,`[]` = 权威确认无 —— 沿用既有约定)
7. `panel/src/board.ts` — 投影 + Partner 按 `projectRef ∩ public` 裁
8. `web/src/components/BoardView.tsx` — 三列看板(CSS grid)
9. `web/src/components/CardGraphView.tsx` — 按 `depth` 分列 + SVG 连边,`truncated` 横幅
10. `web/src/components/TasksDomain.tsx` — 列表 ↔ 看板 切换(URL 参数 `bv=board|list`,进 `ui.apply-filter` 闭集)
11. `web/src/components/TaskDetail.tsx` — 嵌入子图(C4 fail-soft)

### P1 — 卡详情按需端点

12. ✅ Brain:`kanban_card(task_id, board)` 薄读工具(返回 §3.4)—— 已在 `intent/cockpit/cockpit_api.py`。
    同步加了 `kanban_subgraph`(读图),使 BOARD 闭集与 ADR 0083 §7 一致。
    ★ `kanban_card` 是**正文的唯一出口**:构造式白名单,`context`(worker 上下文,是给手的)、
    `created_by`(saga marker)、`skills`(内部路由)一律不出。
13. ✅ Panel:`GET /api/board/card/:id` → 经准入 + scoped graph 可见性校验后委派 Brain,
    **正文瞬时不落盘**;不可见/不存在统一 404,不形成 existence oracle
14. ✅ Web:Run/WorkItem 子图共用 Card 详情抽屉;点节点后才按需读正文,关闭即从页面卸载

### P2 — 四动作写闭集

15. ✅ **`brain-mcp/gate/persona.py`** —— 新增 `BOARD_INTENTS`,并入 `BOT_PRIMITIVES` 与 `DEMOTED`
16. ✅ **`brain-mcp/gate/surface.py`** —— ★ **ADR 0083 §7 漏写的第二道门**。
    面的边界不只在 `persona.py`:`surface.py::selftest()` 里还有一个机检的 `forbidden_bot`
    集合,原本把 `kanban_complete` 列为 Bot 禁项。改动两件:
    · 移出 `kanban_complete`(已逐条过判放行);
    · **显式加入 `kanban_claim`** —— 它原本靠“没被加进去”隐式挡着;看板面已经开了一道口,
      靠遗忘来守边界不行了。
17. ✅ `brain-mcp/tests/selftest_layering.py` —— 4 条新断言(差集而非包含:多一个少一个都红)
18. ✅ `oc-cockpit/contract/bot-tool.ts` / `contract/board.ts` —— 四动作 typed contract
19. ✅ `oc-cockpit/panel/src/bot/tools/registry.ts` —— 四条 founder-only descriptor;
  complete/block 的 `expected_run_id` 必填
20. ✅ `oc-cockpit/panel/src/bot/router.ts` + direct `/api/board/action` —— 四动作映射既有
  `kanban_*`;**stale 直通且单次调用,不自动重试**;Partner 在 target lookup 前 403
21. ✅ Web:Card 抽屉四动作均先 preview 再确认;stale 警色提示并刷新只读详情

### P3 — 本轮不做

解除阻塞(`blocked→ready` + `recompute_ready`)· 改指派 · 改优先级 —— Brain 侧需新工具。

---

## 6. 验收门

| 门 | 命令 | 通过标准 |
|---|---|---|
| Brain 自测 | `python brain-mcp/tests/selftest_projection_board.py` | 正例 + **3 条负例**全过 |
| 分层断言 | `python brain-mcp/tests/selftest_layering.py` | P2 后 `BOT_SURFACE` 差集恰为 `BOARD_INTENTS` |
| ADR 校验 | `python docs/adr/scripts/validate-adr.py docs/adr` | 0 error |
| Panel smoke | `npm run smoke -- ..\..\one-creator\brain-mcp\projection\fixtures\populated.json` | 工具闭集无重复;board 投影字段齐 |
| Web 类型/lint/build | `npx tsc -b --force` · `npx oxlint src` · `npm run build` | 全绿 |
| Web e2e | `npx playwright test --workers=2` | 含新增 `board.spec.ts`;视觉基线重生成并入 git |
| Partner UI contract | `OC_UI_CONTRACT_LOGIN_MODE=partner npx playwright test --config playwright.ui-contract.config.ts ui-contract/partner-account-journey.spec.ts` | `board.*` 一律 403；board 读只见 public 项目 |

**必须有的负例**(只跑正路的验收什么都证明不了):
1. legacy 状态(`todo`/`review`)进来 → 契约值被归并,不泄漏原值
2. `truncated: true` → 前端确实渲染截断横幅
3. `root_card_ref = null` → 详情页正常渲染(fail-soft),不报错
4. `stale: true` → **不重试**,呈现刷新提示
5. Partner 调 `board.complete` → 403,且不泄漏卡是否存在

---

## 7. 风险与已知边界

| 风险 | 处置 |
|---|---|
| **修订了 ADR 0079 的明文边界** | 已立 ADR 0083 显式记录;`selftest_layering` 守住差集,防止顺手再加 |
| **面的边界有两道门,不只一道** | `persona.py` 定闭集 + `surface.py::selftest()` 的 `forbidden_bot` 机检。ADR 0083 §7 只写了前者 —— 改面时**两处必须同改**,否则要么白改、要么 CI 红 |
| **快照体积** | `board_digest` 本就有 `limit`;图**按 root 出**不出全板图;真的涨了再谈分页 |
| **Cockpit 与 dispatcher 并发** | 唯一保护是 run-id 守卫 → C2 写进契约与测试,不留"实现者自觉" |
| **迁移期 `root_card_ref` 恒 null** | C4 fail-soft;图入口在没有 root 时不渲染而非报错 |
| **legacy 状态值** | §3.3 在 Brain 侧归并,消费者只见 5 个生产态 |
| **部署顺序** | 恒为 **core 先、oc-cockpit 后**(严格消费契约会拒旧快照) |

---

## 8. 下一位 agent 的第一步

跑 `python brain-mcp/tests/selftest_projection_board.py --selftest`(P0 步骤 4 建好后),
再按 §5 P0 的 1→11 顺序推进。**先 Brain 后 Cockpit**,与部署顺序一致。
