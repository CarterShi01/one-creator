# B5 · 实例归属(看板按项目切 · cost 按项目聚合)—— 详细规格 + 实施计划

> **这份文档给谁**:一个**逐步照做、不做设计判断**的实现者。按 §7 顺序做,
> **只实现本文写死的东西**;遇到本文没规定的设计选择,**停下来回问,不要自己发明**。
>
> **权威源**:[ADR 0065 裁决 A](../adr/0065-cockpit-four-channel-ia-messages-projects-team-infra.md)
> (**实例归项目**)· `oc-cockpit/PLAN.md` §7 未决 5
>
> **实现落点**:`one-creator/dumper/`(主体)+ `oc-cockpit`(投影侧)。
>
> **前置**:**无。零依赖,可最先开工。** 这是既有缺陷修复,不依赖任何新 ADR。
>
> **为什么它排在前面**:B2 的 S3/S4 与 B3 的 D1/D2 全部依赖它。
> 不先修,`project-learner` 拿到的运行态信号全是 0,**会开出错误的方子** ——
> 这比没有 learner 更糟。

---

## 0. 三条不可破的法则

1. **拿不到就是 `null`,不是 `0`。** 这是本 brief 的核心。
   `running: 0` 的意思是"这个项目确实没有在跑的卡";
   `running: null` 的意思是"我不知道"。**把不知道当成 0,是 learner 开错方子的直接原因。**
2. **ADR-0065 裁决 A 不动摇**:实例归项目。cron / 手 / workflow / 卡 都挂在项目下,
   基础设施只回答"我有没有 cron 这项能力"。
3. **不改契约字段名。** `ProjectCard` 的 `running` / `blocked` / `ready` / `instances`
   已在契约里。本 brief 只**填实**它们,不重命名、不新增(唯一例外见 §4.2 的可空化)。

---

## 1. 现状与病根

### 1.1 病灶一:看板是整板快照

[`oc-cockpit/panel/src/project.ts`](../../../oc-cockpit/panel/src/project.ts):

```ts
// 看板目前是整板快照、未按项目切(PLAN §7 未决 5):只有 board 对得上才认这份计数,
// 对不上就是 0 —— 不把别的项目的实例算到这个项目头上。
const mine = pipeline?.board && rec.board === pipeline.board;
// ...
running: mine ? (pipeline.running?.length ?? 0) : 0,
blocked: mine ? (pipeline.blocked?.length ?? 0) : 0,
ready:   mine ? (pipeline.ready?.length ?? 0) : 0,
```

`snapshot.work_pipeline` 是**单个 board 的快照**(`{board, cursor, running, blocked, ready}`),
不是"所有 board 的字典"。于是:

- 只有**恰好等于** `pipeline.board` 的那一个项目拿到真数
- 其余 N−1 个项目**全部是 0**
- 而 0 和"没有卡"**在类型上无法区分**

注释里"对不上就是 0"这个选择在当时是对的(不把别人的卡算到自己头上),
但它把"不知道"编码成了"没有" —— **这正是法则 1 要修的**。

### 1.2 病灶二:`instances` 从来没被填过

```ts
// 裁决 A:实例归项目。dumper 未接就是 undefined —— 空着,不猜、不填假值
instances: rec.instances?.map(...)
```

`ProjectRecord.instances` 在 dumper 侧**没有生产者**。ADR-0065 裁决 A 落了契约,没落数据。

### 1.3 病灶三:cost 没有 per-project 维度

`snapshot.cost` 当前形态是 `{_probes: {...}}` —— 探针级,不是项目级。
S4 的错配度公式要 `token_cost(p)`,**现在拿不到**。

---

### 1.3 ⚠️ 实施期发现:病根比原规格写的更深

> 2026-07-27 实施时核实。这两条改变了 B5 能交什么。

**① 卡上没有时间戳。**
`kanban_tools._brief()` 与 `get()` 都只给 `id/title/assignee/status/priority`。
时间只存在于 `task_events` 表。而 `events_since()` 是 **oldest-first + LIMIT** ——
拿不到“最近一次”(小 limit 只会给你最老的那几条)。
→ 故新增 `kanban_tools.board_activity()`(聚合查询,不拉全表——事件只增,拉全表会随时间线性变慢)。
它住 `brain-mcp/native/kanban/`(OC 自己的 native 适配层,里面本就有裸 SQL 的先例),
**不是**绕过 `hermes_native` 反腐层。

**② 全仓没有 per-project token 成本源 —— 不是“有数据没按项目切”,是根本没有成本数据。**

| 探头 | 实际采的 | 有 project 维度吗 |
|---|---|---|
| `hermes_usage_scrape` | 各 profile 的 **skill 激活计数**(`.usage.json` 的 use/view) | ❌ |
| `gateway_scrape` | 网关 leaf-mcp 的 prometheus 指标 | ❌ |
| `otel_ingest` | 只折叠 **skill 事件**(claude_code.skill_activated) | ❌ |

三者都不是 token。`snapshot.cost` 现在实质上就是探头状态 + skill 计数。

→ **不能造一个 `cost.by_project` 出来充数。** 改成给 S4 两档基准(`basis`):

| basis | 何时 | 含义 |
|---|---|---|
| `cost+cards` | 有 `cost.by_project` 时 | α·成本 + β·卡动(设计的完全体) |
| `cards-only` | 没有但看板可用 | **只按卡动**估算 —— 更粗,但它是真信号 |

`cards-only` 不降级成 unavailable,因为卡动确实反映注意力,比整层黑掉有用;
**但 `basis` 必须带出去并在人读输出里显式标明** —— 否则读的人会把它当成 token 份额,
那就成了**把估算当测量**,比没有更危险。

真正的 token 成本源是一项**独立的新工作**(要一个带 project 属性的用量探头),
不在 B5 范围内 —— 已记进 `docs/TODO.md`。

## 2. 目标形态

```
snapshot.work_pipeline     单 board 快照(保留,兼容现有前端)
snapshot.boards            ★新:{ <board>: {running:[], blocked:[], ready:[], oldest_blocked_at} }
snapshot.projects[].instances  ★填实:[{kind, name, state, detail, last_active_at}]
snapshot.cost.by_project   ★新:{ <slug>: {tokens:int, calls:int, window_days:int} }
```

三处都是**新增键**,不改既有键 —— 老前端不动也不会坏。

---

## 3. 私域 · dumper 改动

### 3.1 `snapshot.boards`(看板按项目切)

**数据源**:`kanban_db` 的 board 维度。当前 `work_pipeline` 已经在读它,
只是**只读了一个 board**。改成遍历所有 known boards。

```python
# dumper/adapters/kanban.py(或既有的 pipeline 适配处)
def boards() -> dict | None:
    """所有 board 的卡状态。board 不可达 → None(★不是 {})。"""
    kb = _kb()                      # 经 hermes_native.kb(),不直 import
    if kb is None:
        return None
    out = {}
    for b in kb.known_boards():
        cards = kb.list_cards(board=b)
        out[b] = {
            "running": [c["id"] for c in cards if c["state"] == "running"],
            "blocked": [c["id"] for c in cards if c["state"] == "blocked"],
            "ready":   [c["id"] for c in cards if c["state"] == "ready"],
            "oldest_blocked_at": _oldest(cards, "blocked"),   # ISO 或 None
            "last_move_at": _latest_move(cards),              # ISO 或 None
        }
    return out
```

> ⚠️ **不要自己写 SQL 查 kanban.db。** 经 `hermes_native.kb()`(ADR 0033 反腐层,
> 全 OC 唯一 import 站点)。若需要的读函数不存在 → **停下来回问**,不要绕过反腐层。

**降级**:`kb()` 抛 `ImportError`(裸 host)→ `boards() -> None`,
`sources.kanban.ok = false` + `error` 记原因。**绝不返回 `{}`** —— 空字典的意思是
"查过了,一个 board 都没有",与"查不了"不同。

### 3.2 `projects[].instances`(实例归项目)

四种 `kind`,来源各不同:

| kind | 来源 | `name` | `state` 判据 |
|---|---|---|---|
| `cron` | `hermes cron list`(经既有封装;无则跳过该 kind) | cron 名 | 上次执行成功=running · 失败=dead · 未到点=ready |
| `workflow` | `workflows/*.yaml` 的 `trigger` + 项目归属 | workflow name | 同上 |
| `hand` | `projects_registry` 的物化落点 + 手在线状态 | hand 名 | 在线=running · 离线=dead |
| `card` | `boards[<project.board>]` 的卡 | 卡标题 | 卡自身状态 |

**归属判据**(按优先级,第一个命中即止):

1. 该实例的配置里显式带 `project: <slug>`
2. 该实例的 board == 某项目的 `board`
3. 该实例的脚本路径落在某项目的 `local_workdir` 下

三条都不命中 → **归到 `null`,不猜**。并在 `sources.projects.error` 里记一条
`"N 个实例无法归属"` —— 这是给创始人的信号,不是静默丢弃。

```python
# 每条 instance
{"kind": "cron", "name": "team-builder-checkup-weekly",
 "state": "ready", "detail": "下次 2026-07-27 09:00",
 "last_active_at": "2026-07-20T09:00:12+08:00"}
```

`last_active_at` 是 B2 的 S3 算 `idle_days` 的输入,**必须给**(拿不到就 `null`)。

### 3.3 `cost.by_project`

**数据源**:既有的 usage 采集(`team/team-ops/usage/` 与 `snapshot.cost._probes`)。

归属判据与 §3.2 同(优先级三条)。

```python
"cost": {
  "_probes": {...},                                   # 既有,不动
  "by_project": {                                     # ★新增
    "one-creator": {"tokens": 1284000, "calls": 312, "window_days": 28},
    "monge-ai":    {"tokens": 0,       "calls": 0,   "window_days": 28}
  },
  "unattributed": {"tokens": 45000, "calls": 12}      # ★归不到项目的那部分,必须显式暴露
}
```

> **`unattributed` 是刻意暴露的。** 如果它占比很大,说明归属规则不够用 ——
> 这个事实必须可见,不能被均摊或忽略掉。

**降级**:usage 源不可用 → `by_project` 整个键**不出现**(不是空对象)。

---

## 4. 公网 · oc-cockpit 投影侧

### 4.1 `contract/snapshot.ts`

```ts
export interface BrainSnapshot {
  // ... 既有
  boards?: Record<string, BoardState> | null;     // null = 看板不可达;缺省 = 私域未升级
  cost?: { _probes?: unknown; by_project?: Record<string, ProjectCost>; unattributed?: ProjectCost };
}

export interface BoardState {
  running: string[]; blocked: string[]; ready: string[];
  oldest_blocked_at?: string | null;
  last_move_at?: string | null;
}

export interface ProjectCost { tokens: number; calls: number; window_days?: number }
```

`ProjectRecord.instances` 已存在,补一个字段:

```ts
instances?: { kind: string; name: string; state: string; detail?: string;
              last_active_at?: string | null }[];
```

### 4.2 `contract/cockpit.ts` —— 计数可空化(★唯一的破坏性改动)

```ts
export interface ProjectCard {
  // ...
  /**
   * 实例数。**null = 不知道**(看板不可达 / 该项目的 board 未在快照里),
   * 0 = 确实没有。二者语义不同,前端必须区分:null 显示 "—",0 显示 "0"。
   * ADR-0065 裁决 A + B5:把"不知道"编码成 0 会让下游(project-learner)开出错误的方子。
   */
  running: number | null;
  blocked: number | null;
  ready: number | null;
}
```

> ⚠️ [`contract/cockpit.ts`](../../../oc-cockpit/contract/cockpit.ts) 头部明写
> "不许在本仓擅改字段 —— 要改先回私域对齐"。**本 brief 就是那个私域对齐**,
> 改动理由记在这里,实现者照做即可。

### 4.3 `panel/src/project.ts::toProjectCard()`

```ts
const bs = snap.boards?.[rec.board ?? rec.slug];      // 按项目自己的 board 取
const known = snap.boards != null && bs !== undefined;

return {
  // ...
  running: known ? bs!.running.length : null,          // ★ null 不是 0
  blocked: known ? bs!.blocked.length : null,
  ready:   known ? bs!.ready.length   : null,
  instances: rec.instances?.map(...),                  // 既有映射保留
};
```

**兼容旧快照**:`snap.boards === undefined`(私域还没升级)→ 回落到既有的 `mine` 逻辑,
但把"对不上"那一支从 `0` 改成 `null`。**这一改本身就修复了病灶一的一半。**

### 4.4 前端显示

`null` → 显示 `—`(em dash),不是 `0`,不是空白。
`0` → 显示 `0`。

**注意力纪律不变**:`running/blocked/ready` 是**库存**,
按 `oc-cockpit` 前端法则 1「绝不铺库存 · 计数只给异常」,它们**只在项目下钻里显示,绝不进导航徽标**。

---

## 5. 影响面清单(改完逐个确认)

| 消费方 | 影响 | 动作 |
|---|---|---|
| `web/src/*` 里所有读 `running/blocked/ready` 的地方 | 类型变 `number \| null` | tsc 会全部报出来,逐个处理 |
| `web/src/fixture.ts` | 需要补 null 的样例 | 加至少一个 `running: null` 的项目卡 |
| `web/src/attention.ts` | **不受影响**(它只看 `attention`,不看计数) | 确认无改动 |
| `panel/src/ask.ts` 的 `contextFor()` | 会把计数喂给 LLM | null 要渲染成"未知"而不是"0" |
| `dumper/whitelist.py` | 新键要过白名单 | 加 `boards` / `cost.by_project` / `instances.last_active_at` |

> ⚠️ **`whitelist.py` 这条最容易漏。** 它是构造式白名单 —— 新键不加进去就**静默消失**,
> 而且消失得很像"私域没生产这个数据",极难排查。

---

## 6. 归属规则不命中时的可见性

三处都要**显式暴露**未归属的量,不许静默:

| 位置 | 字段 |
|---|---|
| `sources.projects.error` | `"3 个实例无法归属到任何项目"` |
| `cost.unattributed` | `{tokens, calls}` |
| checkup(B2)的 S3 | 若未归属占比 > 20% → finding `S3-attribution-poor` |

---

## 7. 实施顺序

| 步 | 做什么 | 仓 | 验收 |
|---|---|---|---|
| 1 | `boards()` 适配器 + 降级 | one-creator | §8 A |
| 2 | `instances` 归属 + `unattributed` 暴露 | one-creator | §8 B |
| 3 | `cost.by_project` | one-creator | §8 C |
| 4 | `whitelist.py` 放行新键 | one-creator | §8 D |
| 5 | 契约可空化 + `toProjectCard` | oc-cockpit | §8 E |
| 6 | 前端 `—` 显示 + fixture | oc-cockpit | §8 F |

---

## 8. 验收

### A · boards

```bash
cd one-creator
python3 -c "
import sys; sys.path.insert(0,'dumper'); import _bootstrap
from snapshot import build
s = build()
b = s.get('boards')
print('type:', type(b).__name__, '| boards:', list(b) if isinstance(b,dict) else b)
assert b is None or isinstance(b, dict)
if b is not None:
    assert b != {} or True   # 空字典合法(确实没有 board),但要能与 None 区分
"
```

**降级反例**(裸 host / 无 vendor):

```bash
OC_HERMES_SRC=/nonexistent python3 -c "...build()..." 
# 期望:boards is None(**不是 {}**),且 sources.kanban.ok == False 并带 error
```

### B · instances

```bash
python3 -c "
import sys; sys.path.insert(0,'dumper'); import _bootstrap
from snapshot import build
s = build()
for p in s['projects']:
    ins = p.get('instances')
    print(p['slug'], '→', None if ins is None else len(ins))
    for i in (ins or []):
        assert set(i) >= {'kind','name','state'}, i
        assert i['kind'] in {'cron','workflow','hand','card'}, i['kind']
        assert 'last_active_at' in i, '缺 last_active_at —— B2 的 idle_days 会算不出来'
"
```

**未归属可见性**:

```bash
python3 -c "
import sys; sys.path.insert(0,'dumper'); import _bootstrap
from snapshot import build
s=build(); e=(s.get('sources',{}).get('projects') or {}).get('error')
print('projects.error =', e)
# 若确实存在未归属实例,这里必须有一句话;不许静默
"
```

### C · cost.by_project

```bash
python3 -c "
import sys; sys.path.insert(0,'dumper'); import _bootstrap
from snapshot import build
c = build().get('cost') or {}
print('by_project keys:', list((c.get('by_project') or {})))
print('unattributed:', c.get('unattributed'))
assert '_probes' in c, '既有键被删了 —— 只许新增不许改'
"
```

### D · whitelist(★ 最容易漏的一条)

```bash
python3 -c "
import sys; sys.path.insert(0,'dumper'); import _bootstrap
from snapshot import build
import whitelist as W
s = build()
out = W.apply(s) if hasattr(W,'apply') else s   # 按实际入口名调整
assert 'boards' in out, 'boards 被白名单吃掉了'
assert 'by_project' in (out.get('cost') or {}), 'cost.by_project 被白名单吃掉了'
i = (out['projects'][0].get('instances') or [{}])[0]
assert 'last_active_at' in i or not i, 'last_active_at 被白名单吃掉了'
print('whitelist OK')
"
```

> 这条**必须单独验**。白名单吃掉新键的表现是"私域看起来没生产这个数据",
> 排查方向会完全跑偏。

### E · 契约与投影

```bash
cd oc-cockpit && npx tsc -b --force --pretty false 2>&1 | head -40
# 期望:0 错。所有读 running/blocked/ready 的地方都已处理 null
```

```bash
node -e "
const {toProjectCard} = require('./dist/panel/src/project.js');   // 按实际导出调整
// ① 有 boards 且命中
// ② 有 boards 但该项目的 board 不在里面 → null
// ③ boards 为 null → null
// ④ boards 缺省(旧快照) → 回落 mine 逻辑,对不上也是 null
"
```

**四种情况的期望**:

| 场景 | `running` |
|---|---|
| `boards[<board>]` 存在且有 2 张 running 卡 | `2` |
| `boards` 存在但该 board 不在里面 | `null` |
| `boards === null`(看板不可达) | `null` |
| `boards === undefined`(旧私域) 且 `mine === false` | `null`(**不是 0**) |
| 该 board 存在且确实 0 张卡 | `0` |

**最后一行是关键**:`0` 与 `null` 必须能区分出来。

### F · 前端

```bash
cd oc-cockpit/web && npx tsc -b --force --pretty false && npx oxlint src
```

浏览器实测:

- 一个 `running: null` 的项目卡 → 显示 `—`
- 一个 `running: 0` 的项目卡 → 显示 `0`
- **导航徽标不受影响**(它只数 `attention`,不数库存)

---

## 9. 明确不做

- ❌ 不改 `work_pipeline` 既有结构(只新增 `boards`)
- ❌ 不自己写 SQL 查 `kanban.db`(必经 `hermes_native.kb()` 反腐层)
- ❌ 不把未归属的成本均摊到各项目
- ❌ 不把 `running/blocked/ready` 放进导航徽标(它们是库存,不是异常)
- ❌ 不在任何地方把"不知道"写成 `0`
- ❌ 不删 `cost._probes`
- ❌ 不做 kanban.db 备份(ADR-0072 §四代价 4 的既有风险,不在本 brief 范围)
