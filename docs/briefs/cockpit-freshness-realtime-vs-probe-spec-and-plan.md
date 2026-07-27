# 座舱数据新鲜度重构 —— 「原地读实时 / 探测类落盘」详细规格 + 实施计划

> **这份文档给谁**:一个**逐步照做、不做设计判断**的实现者。按 §8 的顺序做,
> **只实现本文写死的东西**;遇到本文没规定的设计选择,**停下来回问,不要自己发明**。
>
> **来源**:2026-07-27 创始人与 dev 的架构复盘(fork bomb 事故收尾之后的追问)。
> 创始人提出的分类框架 —— **"数据是原地更新的,还是要探测才知道的"** —— 取代了
> dev 最初按"变化快慢"的分类。本文以创始人的框架为准。
>
> **前置**:`docs/handoff/2026-07-27-cockpit-tunnel-outage/003-dev-brief.md`(health 落盘 +
> 再入保险,commit `4ae43e0`)**必须已在核心机落地并重启**。本 brief 是它的**继续**,
> 不是替代 —— 003 只搬了 health 一个源,本文搬完剩下的。
>
> **实现落点**:`one-creator` repo(dumper / infra / brain-mcp)。**不碰 `oc-cockpit`**
> (前端轮询周期维持 120s 不变,见 §7)。

---

## 0. 三条不可破的法则

1. **缓存只允许用来省"探测",绝不允许用来省"读文件"。**
   一个源如果读的是本地文件/sqlite,它**不许有时间维度的缓存**。给它加缓存,
   换不来性能(本来就是毫秒级),只换来一个一致性窗口 ——
   "你刚 block 了一张卡,面板还显示 ready"就是这么来的。

2. **请求路径上不许有副作用。** 快照构建是**读**操作。任何会写状态、推进游标、
   消费增量的东西,一律移出请求路径(§4.3 的 usage 就是踩了这条)。

3. **拿不到就说拿不到,不许拿旧的冒充现状,也不许拿空值冒充健康。**
   落盘的 B 类源,新鲜度必须随数据一起呈现(`checked_at` / 过期标注);
   落盘缺失时**抛**,由 `probe()` 变成 `sources.<name>.ok=false`,
   **不是**返回空列表让面板显示"一切正常"。

---

## 1. 本次讨论的四项决策(全部已由创始人拍板)

| # | 议题 | 决策 | 是否要改代码 |
|---|---|---|---|
| D1 | 公网 `mcp.` 网关钉死连 `:8932`(座舱面全权) | **维持现状,符合预期** | 否,§9 只记录 |
| D2 | doctor 体检频率 | **降到每小时**(原 `*/15`) | 是,§5 |
| D3 | dumper 13 个源的读取策略 | **原地读的全部实时、零缓存;要探测的落盘** | 是,§4 |
| D4 | 前端轮询周期 | **维持 120s** | 否,§7 只记录 |

---

## 2. 核心框架:分类判据是「原地 vs 探测」,不是「快 vs 慢」

**判据(唯一)**:这个数据的真相,是不是已经**原地**存在某个文件/db 里?

- **A 类 · 原地更新**:状态就存在文件或 sqlite 里,改它 = 原地改它。读它 = 打开读。
  → **读的成本是毫秒级** → 缓存换不来任何性能,只制造陈旧 → **实时读,零缓存**。
- **B 类 · 要探测**:状态不在任何文件里,不主动去探就不知道(容器在不在、
  crontab 有没有那行、备份多久前、远端计数器现在多少)。
  → **读的成本是 subprocess / 网络往返** → **必须落盘,由低频 cron 刷,请求侧只读盘**。

> **为什么这个框架比"变化快慢"对**:快慢是表象。声明层 yaml 变化很慢,
> 但它读起来也极便宜 —— 给它加缓存是**纯亏**(没省下任何成本,却引入了陈旧窗口)。
> 真正该缓存的判据从来不是"变得慢",而是"**读得贵**"。而读得贵的根因只有一个:要探测。

### 13 个源的最终归类

| 类 | 源 | 真相源 | 读的动作 |
|---|---|---|---|
| **A**(9) | `kanban` `boards` | `kanban.db` | sqlite 查询 |
| | `projects` `areas` `goals` | 声明层 yaml + `.gen` | 读文件 |
| | `team` | team 声明 | 读文件 |
| | `focus` | `dumper/focus.yaml` | 读文件 |
| | `memory` `notebook` | 记忆/笔记本文件 | 扫目录 + 读文件 |
| **B**(3) | `health` | `docker ps` × N、`crontab`、`git log` | ✅ 已落盘(003) |
| | `infra` | **同上,同一批 check** | ❌ **仍在实时跑**(§4.2) |
| | `usage` | prometheus 抓取 + 计数器增量 | ❌ **仍在实时跑,且有副作用**(§4.3) |

> `project_attention` 由 `projects` 派生,不单独计源。

---

## 3. 现状的四个问题(全部已核实到具体行)

### P1 · 20 秒 TTL 对 A 类是纯负债

[`cockpit_routes.py`](../../brain-mcp/serve/cockpit_routes.py) 第 32–34 行:

```python
_CACHE = {"at": 0.0, "key": None, "doc": None}
_BUILD_LOCK = asyncio.Lock()
_TTL = float(os.environ.get("OC_COCKPIT_SNAPSHOT_TTL", "20"))   # 秒;0=不缓存
```

- 面板轮询 120s、TTL 20s → **缓存实际上一次都命中不了**(除非手动连点刷新)。
  也就是说这个缓存**当前没有提供任何性能收益**。
- 但它提供了**实实在在的负债**:任何在 20s 窗口内的写入(手 complete 了一张卡、
  创始人改了 focus.yaml),面板都可能读到旧值。**零收益,纯风险。**

### P2 · infra 源仍在每请求实时跑全量体检(003 的遗漏)

[`infra_view.py`](../../infra/ops/infra_view.py) 的 `_atom()`:

```python
def _atom(c):
    check = (c.get("doctor") or {}).get("check")
    health, detail = doctor.run_check(check)      # ← 每个组件都实时探测
    ...
        "freshness_hours": _freshness_hours(check),   # ← backup-age 还要跑 git log
```

而 [`adapters/infra.py`](../../dumper/adapters/infra.py) 的 `buckets()` 直接 `import infra_view` 调 `build()`。

→ 003 只把 `adapters/health.py` 改成读盘,**`adapters/infra.py` 这条 doctor 热路径没搬**。
现在每次快照仍然会把 `system.yaml` 里声明的全部组件跑一遍 check
(含多次 `docker ps` 与一次 `docker exec` 钻进别的容器)。

> ⚠️ **澄清,免得误判风险等级**:这条**不会再引发 fork bomb** —— 003 的
> doctor 自指拒绝 + 跨进程再入保险(`OC_SNAPSHOT_BUILD_PID`)是**路径无关**的,
> 已经从两个方向兜住了。P2 是**性能负担与新鲜度语义**问题,不是安全事故。
> 但它是那次事故的**同源问题**:探测成本压在页面请求路径上。

### P3 · usage 源在请求路径上**写状态**(本次新发现,优先级最高)

[`adapters/usage.py`](../../dumper/adapters/usage.py) 自称"成本/用量**只读**适配器",
但它调的 [`sweep.py`](../../team/team-ops/usage/sweep.py) docstring 写着:

> 幂等:每个 pull-adapter 靠 side-state 记 last-seen,**连跑两次第二次 delta 空**。

核实到写盘位置:`gateway_scrape.py:90` 与 `hermes_usage_scrape.py:91`,
均为 `json.dump(cur, open(sp, "w", ...))` —— **确实在写 side-state**。

后果有三层,一层比一层严重:

1. **声明↔现实漂移**:一个自称"只读"的适配器在写盘。
2. **展示的数字没有意义**:面板拿到的是"**自上一次快照构建以来**的增量" ——
   随轮询周期漂移的一个数,不是任何人想看的口径。
3. **和记账 cron 抢增量**:谁先跑谁消费掉 delta,另一方看到空。
   **用量账本可能因为有人打开了面板而少记。** 这是数据正确性问题。

→ 违反法则 2。usage 必须移出请求路径,**这条独立于本次重构也应该修**。

### P4 · doctor 频率与新鲜度阈值需要跟着 D2 走

现状(`infra/system.yaml` 的 `host-cron-doctor` + `infra/README.md`):
`*/15 --no-alert`(刷新)+ `0 10`(每日告警)。
`adapters/health.py` 的 `STALE_S` 默认 1800(= 15min × 2)。

D2 定为每小时后,两处都要跟着改,**否则 STALE 阈值(30min)短于 cron 间隔(60min)
→ 面板会永远显示"过期",跟没有这个标注一样没用**。

---

## 4. 目标架构

```mermaid
flowchart TB
  subgraph REQ["请求路径(必须便宜、只读、无副作用)"]
    direction TB
    R["GET /cockpit/snapshot"] --> B["snapshot.build()"]
    B --> A["A 类 9 源<br/>实时读文件/sqlite"]
    B --> RD["B 类 3 源<br/>只读 .state/*.json"]
    B --> W["whitelist 裁剪<br/>(私域→公网唯一减法闸门)"]
  end
  subgraph CRON["cron(慢、贵、可以有副作用)"]
    direction TB
    D["doctor.py --no-alert<br/>每小时"] --> DS[("infra/.state/health.json")]
    U["usage sweep<br/>按既有 cron"] --> US[("infra/.state/usage.json")]
  end
  DS -.读.-> RD
  US -.读.-> RD
```

**一句话**:请求路径退化为「**实时聚合 + 读盘 + 白名单**」,不再持有时间维度缓存;
所有探测搬到 cron,经 `.state/*.json` 交接。

### 4.1 A 类:去掉 TTL

**改** [`cockpit_routes.py`](../../brain-mcp/serve/cockpit_routes.py):

- `_TTL` 默认值 `"20"` → **`"0"`**(0 = 不缓存,现有代码已支持这个语义)。
- **保留** `OC_COCKPIT_SNAPSHOT_TTL` 环境变量本身 —— 作为**逃生阀**:
  万一日后出现读放大,运维可以不改代码临时开缓存。默认关。
- **保留** `_BUILD_LOCK`:它防的是**并发重建打爆**(N 个并发请求 → N 次全量构建),
  与 TTL 是两回事,不能一起删。
- `X-OC-Cache` 响应头保留;TTL=0 时恒为 `miss`,这本身就是可观测证据。

**不做**(避免过度工程):不引入 in-flight 请求合并(coalescing)。
当前受众是单个创始人、120s 一次轮询,`_BUILD_LOCK` 串行足够。
**触发条件**:若 §8.5 实测单次 build > 1s,或日后出现多客户端高频拉取,再议。

### 4.2 B 类:infra 改读 doctor 落的盘

**改动**:

1. `infra/ops/infra_view.py::build()` 增加参数 `live: bool = True`。
   - `live=True`(CLI 默认,`python3 infra/ops/infra_view.py` 人在终端手动看)
     → 保持实时 `doctor.run_check`。**终端场景实时是对的,不要改掉。**
   - `live=False` → `_atom()` **不调 doctor**,改从 `.state/health.json` 取
     `state` / `detail` / `freshness_hours`。
2. `dumper/adapters/infra.py::buckets()` 调用改为 `V.build(live=False)`。
3. 顺手修掉一处重复探测:`freshness_hours` 原本要额外跑一次 `check_backup_age`
   (每个 backup-age 组件白多一次 subprocess)。实际上 `detail` 里已经带着算好的
   "`12.3h 前`",直接取即可。`doctor.freshness_hours(check, detail)` 转为公开 API 供复用。

> **实测确认了 P2 的量级**:把 `live=False` 改回 `live=True` 后,自检报
> **"构建快照不跑 doctor 探测(实际 38 次)"** —— 即每个快照请求 38 次探测,
> 与 `system.yaml` 声明的组件数一致。

#### ⚠ 实施中修正:没落盘时**抛**,不是"清单照常出 + unknown"

本文初稿设计的是「infra 拆两半:清单实时读 yaml,健康列缺盘时标 `unknown`」。
**实施时发现这条走不通,已改为与 `health` 完全一致(抛)。**

原因:`health` 这个字段的值域被**两处**钉死在 `ok|red|skip` ——
`dumper/whitelist.py::infra_capability()` 与公网侧 `contract/snapshot.ts`
(以及 `panel/src/smoke.ts` 的 `["ok","red","skip"].includes(...)` 断言)。于是只有两条路:

- **新增 `unknown` 值** → 打破快照契约,且必须改 `oc-cockpit`(违反 §6.1 的边界);
- **压成 `skip`** → 而 `skip` 在本系统里的含义是「**有意**不检」。那就变成:
  体检压根没跑过 → 面板显示「38 个组件全部无需检查」,一片风平浪静。
  **会撒谎的判据比没有判据更危险。**

两条都不能接受,故取第三条:`_landed_results()` 在**文件不存在**时抛,
由 `probe()` 变成 `sources.infra.ok=false`,面板如实说"拿不到" —— 与 `health` 同一个口径。

> 这**不违反**「可用性不做乘法」:那条说的是"一个源挂掉不影响其余源",
> 而这是 infra 源自己的依赖缺失导致它自己失败,其余 11 个源照常产出。
>
> 代价:体检没跑过时基建 tab 空白。可接受 —— 那是个短暂状态,
> 且 `sources.health.ok=false` 会同时喊出同一件事。

**保留的不对称**:文件**存在**但某组件不在结果里 → 该组件仍是 `skip`,
这时 `skip` 是诚实的("本次体检没覆盖到它")。抛只发生在"压根没落过盘"。

### 4.3 B 类:usage 改为 cron 落盘 + 请求侧只读

1. **落盘方**:`team/team-ops/usage/sweep.py` 增加 `write_state()` —— 跑完把结果写盘,
   格式与 health 对齐:`{"at": <epoch>, "results": {...}}`,
   **用 `tmp + os.replace` 原子替换**(照抄 `doctor.py::_write_state`,读侧永远看不到写一半的 JSON)。
2. **读盘方**:`dumper/adapters/usage.py` 的 `sweep()` **改名为 `read()`**
   (名字必须诚实:它现在是读,不是 sweep),内部只读落盘;
   文件不存在则**抛**(→ `sources.usage.ok=false`)。`dumper/snapshot.py` 的调用点同步改。
3. **新鲜度**:`read()` 一并返回 `at` / `stale`,由 `snapshot` 写进
   `cost._collected_at` / `cost._stale`(与已有的 `cost._probes` 同法,在白名单**之后**加;
   都是数值/布尔,不带任何字符串出境)。
   `OC_USAGE_STALE_S` 默认 172800(2 天)= usage cron(每日 09:45)的两倍。
4. **禁止**:`dumper/` 下任何模块不得再调 `sweep.sweep()`。§8.3 加行为断言盯死。

#### ⚠ 实施中修正:落点不是 `infra/.state/usage.json`,而是 hermes-home 台账目录

本文初稿写的是落在 `infra/.state/usage.json`。**容器挂载不允许**:

- 本脚本由 cron 经 `docker exec oc-hermes-agent` 在**容器内**跑,
  而 `oc-hermes-agent` **没有挂 `infra/`**(查 `docker-compose.yml` 的 volumes 可确认);
- 而 `brain-mcp` / `orchestrator` 挂的是 `./infra:...:ro` —— **只读**,也写不进去。

两侧都挂着的公共落点只有 `hermes-home`。故落在
`$HERMES_HOME/projects/one-creator/usage-sweep-state.json`,
走已有的 `oc_paths.oc_ledger()` 公共门(ADR 0055),与各探头自己的 side-state 同目录。
**不改任何 compose 挂载。**

> 顺带确认:health 那份落在 `infra/.state/` 是成立的 —— doctor 跑在**宿主**
> (host-cron),写宿主文件系统;大脑容器经 `:ro` 挂载读得到。写方在宿主、读方在容器,成立。

> **副作用问题就此消失**:游标只被 cron 推进一次,记账不再被面板"偷走"增量,
> 面板显示的口径也从"自上次构建以来"变成"上一次采集周期",这才是能看的数。

### 4.4 doctor 落盘结构扩展

`.state/health.json` 目前每个组件存 `{state, detail}`。§4.2 需要 `freshness_hours`,
故 `doctor.py::_write_state` 写入的每条结果**增加一个可选键**:

```
{"state": "ok|red|skip", "detail": "...", "freshness_hours": 12.3 | null}
```

`freshness_hours` 仅 `backup-age:` 类 check 有值,其余为 `null`。
**读侧必须容忍这个键缺失**(老的 state 文件没有它)→ 缺失时按 `None` 处理。

---

## 5. doctor 频率下调(D2)

| 位置 | 现状 | 改为 |
|---|---|---|
| `infra/system.yaml` → `host-cron-doctor` 的 `recovery.how` 与上方注释 | `*/15 * * * *` | `0 * * * *` |
| `infra/README.md` 同一行 | `*/15 * * * *` | `0 * * * *` |
| `dumper/adapters/health.py::STALE_S` 默认 | `1800` | **`7200`** |
| 每日告警行 `0 10 * * *` | — | **不变** |

**为什么 STALE 是 7200 而不是 3600**:阈值必须**大于** cron 间隔,否则漏跑一拍就报陈。
沿用 003 已确立的"两倍间隔"惯例。`health.py` 里那段解释注释要同步更新数字,
**注释里的 `*/15` 不改掉就是新的声明↔现实漂移**。

> 告警行保持每日一次不变:体检**刷新**频率和**告警**频率是两件事 ——
> 前者服务于座舱展示,后者服务于打扰创始人。合并会导致每小时一次 lark 轰炸。

---

## 6. 明确不做什么(边界)

1. **不动 `oc-cockpit`**:轮询周期、前端代码、panel、gateway 一律不碰。
2. **不删 dumper**:聚合层保留。理由见 §7.2。
3. **不改 `whitelist.py` 的裁剪范围**:本次是**读取策略**重构,不是字段重构。
4. **不引入 SSE/WebSocket 推送**:见 §7.1。
5. **不合并 health 与 infra 两个读面**:它们是同一份 `system.yaml` 的两个组织维度
   (拓扑视角 vs 产能视角,ADR 0068 §6),刻意不合并。本次只改**数据来源**,不改结构。
6. **不改网关 persona 路由**:D1 维持现状,见 §9。

---

## 7. 两条被追问过的设计,在此定案存档

### 7.1 为什么是轮询,不是"实时接口直接读"

**先拆一个概念混淆:轮询 ≠ 数据不实时。**
服务端无法主动调用浏览器,所以前端拿数据物理上只有两条路:
**pull(轮询)** 或 **push(长连接推送)**。没有第三种。

- **数据新不新** ← 由"读的那一刻有没有缓存"决定 → §4.1 去掉 TTL 后,**每次轮询拉到的就是实时数据**。
- **多久发现变化** ← 由轮询周期决定 → 120s。

轮询 120s **不代表**数据是 120s 前的陈货,而是"最多晚 120s **发现**变化"。

**为什么当前选 pull 不选 push**:
1. **穿隧道友好**:轮询是无状态 GET,`nginx→panel→隧道→brain` 任一跳抖动,下次轮询自然重试;
   push 要求每一跳都支持长连接 + 断线重连。
2. **快照是聚合投影,不是单一事件流**:要 push,得让 13 个源**各自**都能发出变更通知 ——
   而它们现在**没有**统一的变更通知机制,埋 hook 的成本远超收益。
3. **决策面对延迟不敏感**:面板是给人看的(CLAUDE.md:人带宽固定,要"少"),不需要秒级。
4. **成本可预测**:pull 是固定频率的可控负载;push 在变更风暴时会触发重聚合风暴。

**结论**:维持 120s。若日后嫌钝,**最便宜的手段是调短周期**(改一个常数),
而不是上 push。push 只有在"变更必须秒级到面板"成为硬需求时才重新评估。

### 7.2 为什么 dumper 不能砍掉,改成前端直连实时接口

创始人问过"既然都实时了,dumper 还有必要吗"。四条理由,**第 3 条是安全刚需**:

1. **一次往返聚合**:一屏 13 类数据,穿隧道**一次**拿全。前端直连 = 13 次跨隧道往返。
2. **容错隔离**:`probe()` 永不抛,一个源挂其余照出。前端直连做不到优雅降级,一个 hang 整屏 hang。
3. **⭐ 白名单减法闸门**:dumper 只吐 `whitelist` 里的字段,是「私域 → 公网」**唯一的减法关卡**。
   **前端直连实时接口 = 这道减法消失,私域全量字段直接上公网。**
4. **格式适配**:sqlite 行 / yaml → 面板 contract。

另外 `recall_*` 那批实时接口是**给手(agent)设计**的:persona-aware、失明、一次一类、
吐私域全量。它和 dumper 不是重复,是 CLAUDE.md 说的**两种分辨率** ——
dumper 是"给人看"的那一台编译器(全景、裁剪、聚合)。

**本次重构后 dumper 的定位**:从「**20 秒快照缓存**」退化为「**实时聚合 + 白名单闸门**」。
它不再是一个"缓存层",而是一个"投影层"。

---

## 8. 实施顺序(按此顺序做,每步独立可验)

> **前置检查**:开工前确认核心机已落地 `4ae43e0` 且 orchestrator 已重启
> (`docs/handoff/2026-07-27-cockpit-tunnel-outage/003-dev-brief.md` 的验收项)。
> **003 没落地就做本文 = 在一个还在跑递归的系统上叠改动。**

### 8.1 第一步:usage 移出请求路径(P3,优先级最高)

独立于其余改动,**先做先合** —— 它修的是数据正确性(记账丢增量),不是性能。

1. `sweep.py` 加落盘(hermes-home 的 OC 台账目录,原子替换)。
2. `dumper/adapters/usage.py`:`sweep()` → `read()`,只读盘,缺失则抛。
3. `dumper/snapshot.py` 调用点同步。
4. `infra/system.yaml` 的 `usage-sweep` 组件 cron 已存在(`45 9 * * *`,每日),
   命令不变(还是跑 `sweep.py`,它现在自己会落盘),只更新注释与 `data:` 说明。
   **首次部署要手动跑一次**,否则 `sources.usage` 会一直红到次日 09:45。

### 8.2 第二步:doctor 落盘结构扩展 + 频率下调(§4.4 + §5)

1. `doctor.py::_write_state` 每条结果增加 `freshness_hours`。
2. `system.yaml` / `README.md` / `health.py` 三处频率与注释同步改。
3. 在宿主手动跑一次 `python3 infra/ops/doctor.py --no-alert` 重新生成 state。

### 8.3 第三步:infra 改读盘(§4.2)

1. `infra_view.py::build(live=True)` 参数化。
2. `adapters/infra.py` 调 `build(live=False)`。
3. **行为断言**(加进 `dumper/snapshot.py::selftest()`,与 003 的自指禁令同款思路)。
   **改为打桩验行为,而非扫代码文本** —— 文本扫描绕得过(间接调用),打桩绕不过,
   而这两条恰恰都是经好几层间接才踩到的(`snapshot → infra → infra_view → doctor`):
   - 打桩 `doctor.run_check`,跑一次 `build()`,断言**一次都没被调**;
   - 打桩 `sweep.sweep`,跑一次 `build()`,断言**一次都没被调**;
   - `adapters/infra.selftest()` 里断言 `infra_view.build` 仍接受 `live` 参数
     (没有它就等于又回到每请求全量探测),并用临时 state 文件覆盖"有落盘/没落盘"两个分支。

4. **顺修一个真空**:`adapters/health.selftest()` 此前调用的是 003 里**已被删掉**的
   `_doctor()`,即它一直是坏的 —— 而它**从来没有被任何入口调用过**,所以没人发现。
   本次把 health / infra / usage 三个适配器的契约测试接进 `snapshot.selftest()`。
   > **不会跑的契约测试比没有更差:它给的是假信心。**

5. **钉住一处路径漂移**:`adapters/health` 自己拼 `.state/health.json` 路径,
   而 `infra_view` 用 `doctor.STATE_PATH` —— 同一个文件两处定义,上游一搬家,
   health 侧会静默读不到(表现为"体检从未跑过",极难查)。
   在 `health.selftest()` 里断言两者相等。

> **为什么要静态断言而不是"注意别写"**:003 的教训 ——
> 当时 `system.yaml` 的**注释已经写对了**,人还是照错的写。**判据要能自动执行,否则等于没有。**

### 8.4 第四步:去掉 TTL(§4.1)

`_TTL` 默认值 `"20"` → `"0"`。**放在最后**:前三步把构建成本降下来之后再去缓存,
否则等于在"每请求跑全量体检"的状态下取消缓存 —— 那会放大 P2。

### 8.5 第五步:测量与记录

在核心机上测**单次 build 耗时**(建议:连打 5 次 `?refresh=1` 取中位数),记录进 handoff 报告。

- **基线目标**:< 1s。
- **若超标**:逐源打点定位。首要嫌疑是 `memory` / `notebook`(扫目录,成本随文件数增长)。
  **不要**用"加回缓存"来掩盖 —— 那会把 §0 法则 1 又推翻一次;
  该做的是让那个源本身变便宜(例如建索引)。

---

## 9. D1 存档:公网网关的 persona 取舍(本次不改,但必须写下来)

**现状**(已核实):`oc-cockpit/gateway/src/config.ts` 的 `brainUrl` 默认 `:8932`,
runbook 亦明确写死 —— 公网 `mcp.enjoyapier.cloud` 进来的**所有**手,
只要 token 有效,拿到的都是**座舱面全权**(`team_commit`、写声明层、整板视野)。

**这是有意的**,创始人已确认「符合预期,就连权限最大的,当前就可以」。

**但必须记下这个张力,免得日后当成 bug 重新发现一遍**:

- persona 隔离在本系统里是靠**端口**做的(`:8930` 打工面失明 / `:8932` 座舱面全权);
- 而公网只开了 `:8932` 一个口 → **穿公网进来的手拿不到"打工面失明"那层保护**;
- 当前唯一的门是 **token**,不是 persona。

**触发重新评估的条件**(满足任一即应重开此议题):
1. 出现**不是创始人本人**的手需要从公网接入(例如远程 codex 执行手来接单卡);
2. token 需要按用途分级(只读 token / 执行 token)。

**届时的两个候选方案**(不在本次范围):
(a) 再开一个公网入口指向 `:8930`;(b) 网关按 token → persona 路由到不同上游端口。

**另:`:8930` 为什么"没人连"** —— 不是它坏了,是当前公网流量全导向 `:8932`。
`:8930` 只服务 **tailnet 内直连**的打工手(如 Windows codex)。

---

## 10. 验收清单

**本机(Windows 开发机)—— 已全部跑过,结果记录在此**:

- [x] `python dumper/dump.py --selftest` rc=0(19 过 · 0 败)
- [x] `python infra/ops/doctor.py --selftest` rc=0
- [x] `python team/team-ops/usage/sweep.py --selftest` rc=0(含落盘往返 5 条新断言)
- [x] `python dumper/apply.py --selftest` rc=0
- [x] `python brain-mcp/serve/cockpit_routes.py` rc=0(7 过 · 0 败)
- [x] `python brain-mcp/serve/cockpit_routes.py --health-selftest` → `ok`
- [x] `python infra/ops/infra_view.py --json` rc=0(CLI live 模式没被破坏)
- [x] `python infra/ops/infra_view.py --landed` 无落盘时给人话而不是甩栈
- [x] `python docs/adr/scripts/validate-adr.py` rc=0(75 份 ADR 通过)
- [x] **负向验证 —— 三条不变式故意破坏后都确实变红**(不能只看它绿):
  - 把 `buckets()` 改回 `live=True` → ✗ 构建快照不跑 doctor 探测(**实际 38 次**)
  - 把 usage 改回 `S.sweep()` → ✗ 构建快照不推进 usage 游标(实际 1 次)
  - 拿掉 `infra_view.build` 的 `live` 参数 → ✗ adapters/infra 契约测试
  - 三次破坏均 rc=1;还原后 rc=0、工作区无残留
- [x] 三态 · usage:无 state → `sources.usage.ok=false` 且错误串是人话
- [x] 三态 · infra:无 state → `sources.infra.ok=false`(与 health 同口径);
      有 state → 38 条清单、值域 `{ok,red,skip}`、`freshness_hours` 正确透传(实测 12.5)

**核心机(经 handoff)待验**:

- [ ] `.state/health.json` 每条结果含 `freshness_hours` 键
- [ ] usage 落盘已生成:`$HERMES_HOME/projects/one-creator/usage-sweep-state.json`
      (首次需**手动跑一次** `docker exec oc-hermes-agent python3 <repo>/team/team-ops/usage/sweep.py`,
      否则要等到次日 09:45 那班 cron)
- [ ] crontab 两行:`0 * * * * ... --no-alert` 与 `0 10 * * * ...`
      (**把原来的 `*/15` 那行换掉,不是新增**)
- [ ] `curl -s -D- .../cockpit/snapshot` 的 `X-OC-Cache` 恒为 `miss`
- [ ] 单次 build 耗时中位数 < 1s(§8.5)
- [ ] **一致性验证(本次重构的真正目的)**:改一次 `focus.yaml` 或 complete 一张卡 →
      **下一次轮询(≤120s)必须看到新值**,不存在"20 秒内还是旧的"这个窗口
- [ ] 观察一个 usage cron 周期,确认记账数字不再因打开面板而丢增量

> ⚠ **一条既存的坑,核心机上要注意**:`sweep.py --selftest` 会调用真的 `sweep()`,
> 而那**会推进真实游标**(消费掉一次增量)。这是本次之前就存在的行为,没在本次动它。
> **核心机上不要为了"验证一下"去跑 `sweep.py --selftest`** —— 落盘往返那几条断言
> 已经用临时目录验过了,不需要在生产上重跑。

---

## 11. 风险与回滚

| 风险 | 触发表现 | 回滚 / 缓解 |
|---|---|---|
| 去掉 TTL 后构建变慢、面板卡 | 快照响应 > 2s | **不改代码**:临时设 `OC_COCKPIT_SNAPSHOT_TTL=20` 恢复旧行为(逃生阀),再定位慢源 |
| usage cron 没配好 | `sources.usage.ok=false` 持续 | cron 本就存在(每日 09:45);首次需手动跑一次。**面板显示"拿不到"是正确行为**,不是回滚理由 |
| 体检没落盘 | `sources.infra.ok=false` + `sources.health.ok=false` | 宿主跑一次 doctor;此为**设计内的降级**,不是故障 |
| doctor 降到 1h 后,故障发现变慢 | 组件挂了最多 1h 后才在面板变红 | 已接受(D2)。**容器级故障本应由 restart policy + 独立告警兜底**,doctor 是低频体检不是监控 |
| 新机器首次没有落盘(`.state/` 在 `.gitignore` 里) | 首次部署后 health/infra/usage 均 `ok=false` | 部署 runbook 增加一步:首次手动跑一次 doctor + 一次 usage sweep |

---

## 12. 一句话总纲

> **原地的实时读、零缓存;要探测的落盘、cron 刷。**
> **缓存只用来省探测,绝不用来省读文件。**
> dumper 从"20 秒快照缓存"退化为"实时聚合 + 白名单闸门" —— 它是投影层,不是缓存层。
