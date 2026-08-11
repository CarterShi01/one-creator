---
doc: design
title: "跨域数据面 — team 产物与项目 memory/squad 的公私双活:exposure 分级 · append-only 回流 · bus 载荷契约 · 手双栈接入"
status: draft
canon: cross-domain-data-plane
adrs: ["0113", "0112", "0075", "0072", "0071", "0066", "0064", "0063", "0062", "0055", "0050", "0039", "0096"]
last_reconciled: "2026-08-12"
---

> 📌 **命名换算(ADR 0099,2026-08-08)**:本章旧称的统一资源注册表 `resources.yaml` 已从 team 搬出、升级为**全局能力目录** `team/core/catalog.yaml`(122 条);schema 同步为 `team/core/catalog.schema.json`。语义一字未改 —— Team 从此只留 role/profile/binding。

# 跨域数据面(公网工作面)

> ⚠️ **主路已被 [ADR-0072](../adr/0072-cross-domain-tunnel-replaces-bus-as-primary-path.md) 取代**(2026-07-26)。
> 跨域主路从「bus 异步邮筒」换成「tailnet 隧道直连 brain-mcp」—— **读写都走隧道**,
> 公网不再持有任何私域数据副本。本文下列内容的当前效力:
>
> | 节 | 状态 |
> |---|---|
> | §2 `exposure` 分级 | ✅ **仍有效** —— 它是数据 scope 的锚点(ADR 0071 §4) |
> | §1 拓扑 · §3 两条管道 · §4 bus 载荷契约 · §8 双栈接入 | 🅿 **退出主路**,保留为离线兜底 |
> | §7 「公网不能改 team/core」 | ❌ **已被 ADR-0071 推翻** —— 公网可直接改 |
> | §9.1 「无任何连回私域的连接」 | ❌ **已被 ADR-0072 破** —— 那是本次唯一的让步 |
> | §9.2 memory 写入门 | ⚠️ `_require_known_slug` 已重新定性为**顺序要求**(0071),非功能限制 |
>
> 修订本文待 0072 落地后统一做;在此之前读本文请先读 0071/0072。
>
> **Storage 再去锚:**下文 `hermes-home/projects/` 图只是 bus 时代的历史落点。
> 当前项目数据经 Storage `project.*` / `work.unit` 寻址,Provider Home 不持项目 truth。

> 本文是 **ADR-0066 的 canonical 落地**:公网与私域**同时**持有 team 产物与项目 memory/squad,
> 而私域始终是唯一收敛点。交接契约见 [`docs/briefs/thread-b-team-memory-public-sync.md`](../briefs/thread-b-team-memory-public-sync.md);
> 权威边界见 ADR-0062(安全内核)/ 0063(bus)/ 0064(team 出境切法)/ 0050(enable 两阶段)。

## 0. 一句话

**公网是工作副本,私域是真相。两边能同时活着,是因为回流方向只允许 append。**

## 1. 拓扑

```text
        私域(唯一真相源)              中立 git bus                北京公网机 (oc-cockpit)
  ┌───────────────────────────┐    (oc-work-bus)      ┌──────────────────────────────┐
  │ team/core/*.yaml   ← 不动 │                          │ ① 面板服务(快照,metadata)   │
  │ team/materialize   ← 不动 │ ──brain 分支───────▶     │ ② team 资源服务              │
  │                           │                          │    bundle + squad_get/set    │
  │ hermes-home/projects/     │ ◀─cockpit 分支──         │ ③ memory server              │
  │   <slug>/ project.yaml    │                          │    learn_deposit 的公网端     │
  │           memory.md       │   两次传输都由私域发起    │ + team 前端(portal 整套)    │
  │           squad.yaml      │   公网零连回私域          │                              │
  │ brain-mcp(私域手仍走它)  │                          │ 应用层准入(key/token)       │
  └───────────────────────────┘                          └──────────────────────────────┘
                                  只有 exposure=public 的项目出境
```

安全内核继承 ADR-0062,**未做任何放松**:私域零入站端口;`push` 与 `pull` **都由私域发起**;
公网不持任何私域凭据、无任何连进私域的连接。

## 2. exposure — 风险分级的唯一锚点

当前 `exposure` 声明落在 `project/core/<slug>.yaml`;Storage `project.registry`、
`project.memory`、`project.squad` 只按该声明执行边界,不复制一份 exposure truth:

```yaml
slug: monge-ai
board: monge-ai
local_workdir: /workspace/monge-ai
substrate: t0
remote: false
exposure: public        # private(缺省) | public
```

- **缺省即 private**。字段缺失 ⇒ 按 private 处理,**无需迁移**存量项目;
  `projects_registry.ensure()` 是"只补缺失键"语义,加默认值不会覆写既有记录。
- 这一个字段同时门控三件事:memory 正文是否同步出境、项目在公网 server 上是否可见、
  公网的手能否对它 deposit / 改 squad。
- 形状同 ADR-0055 的 `.oc/project`——**默认不出去,出去要显式**;漏配的后果是保守,不是泄漏。

> ⚠️ **单向门**:`public → private` 改回来只能停止后续同步,**已出境的内容收不回来**。
> 面板上必须明说,并伴随钥匙轮换。

## 3. 两条管道,别混

| | 快照管道 | 数据管道(本文新增) |
|---|---|---|
| 载体 | `brain/latest.json` | bus 上的逐项目文件 / 条目流 |
| 受众 | 创始人一双眼睛(带宽有界的 tip) | 公网的手 |
| 内容 | **metadata-only,绝不出正文** | memory 正文 + squad 状态 |
| 门控 | 无(全局投影) | **exposure=public 才出** |

ADR-0062 的 metadata-only 是给**快照**这一载体定的规矩,本文**一个字都不放松它**;
正文出境走的是另一条受 exposure 门控的管道。`whitelist.py` 仍是快照的唯一构造器。

## 4. bus 载荷契约

每方向一分支、覆盖式单提交(ADR-0063),历史恒 1 commit、仓库 O(1)。

| 方向 | 路径 | 载什么 | 合并语义 |
|---|---|---|---|
| 私→公 | `brain/latest.json` | 快照 | 覆盖(metadata-only,**不变**) |
| 私→公 | `brain/memory/<slug>.md` | public 项目 memory 正文 | 覆盖(私域合并后的权威版) |
| 私→公 | `brain/squad/<slug>.yaml` | public 项目 squad 状态 | 覆盖(私域回放后的权威版) |
| 私→公 | `brain/bundles/<hand>.tar.gz` + `.manifest.json` | team 物化产物 | **按 version 判变**才推(§6) |
| 公→私 | `cockpit/memory/<slug>.jsonl` | 公网手 deposit 的新条目 | **并集**(按 content hash) |
| 公→私 | `cockpit/squad/<slug>.jsonl` | 公网 enable/disable 操作 | **按 ts 全序回放** |
| 公→私 | `cockpit/pending.json` | 面板意图 / team 建议 | 现有(`intents.py` 校验) |

## 5. 回流:为什么不会打架

### 5.1 memory = 条目并集

`memory_tools.write()` 本来就是 `open(path, "a")` ——**既有写语义就是 append**。
公网条目流每行一条:

```json
{"ts":"2026-07-25T16:08:10+08:00","role":"dev","title":null,"content":"…","hash":"<sha256(content)[:16]>"}
```

私域 `apply` 时对 `projects/<slug>/memory.md` 做**并集追加**(hash 已在则跳过),按 ts 排序。
没有"谁覆盖谁"这回事 ⇒ **没有冲突可打**,收敛是可证性质。

> **不变式**:公网侧对 memory **只能 append,永不 edit / 永不 delete**。
> 改写与删除只在私域做,下一轮 dump 覆盖推回公网。

### 5.2 squad = 操作流全序回放

`squad.yaml` 是**状态集**(不是 append-only),公私双写会真冲突。故公网侧**不传状态,传操作**:

```json
{"ts":"2026-07-25T16:09:02+08:00","kind":"skill","op":"disable","name":"secret-scan"}
```

私域按 ts 全序回放到 `squad_api` 的既有写入路径上,得到权威状态,覆盖推回。
`kind ∈ {profile, skill, mcp, cc-plugin}`(与 `squad_api.KINDS` 一致;`cli`/`toolset` 不是手侧 toggle)。

这样做的好处:**跟 memory 条目流完全同构**,一套合并器两个对象;且**不必给 `squad_api` 加时间戳字段**
—— dumper 的只读纪律不破。

## 6. bundle 上 bus:按 version 判变(实测结论)

bundle 实测 **262 KB / 132 文件**(`cc`),两只手 ~500 KB,覆盖式下仓库恒 O(1),体积不是问题。

**但 tar.gz 不是字节确定的。** 同一内容连造两次:

```text
version = 570f00df9455      ← 内容哈希一致
sha256  = a54d45f8…  /  e8177ffb…    ← 字节不一致
```

若 dumper 按文件字节判变,10 分钟一轮的 cron 会**每轮**重传数百 KB 二进制并在远端堆悬挂对象。

**规则**:dumper 读 `<hand>.manifest.json` 的 `version`,**version 未变则不重写文件、不推**。

```json
{"schema":"oc.bundle/1","hand":"cc","version":"570f00df9455","files":132,"tar":"cc.tar.gz"}
```

修在 dumper 侧而非让 `build_bundle.py` 确定化,是为守住"`team/` 一行不改"。
**同一个 `version` 也是公网侧的缓存失效键**——别用 etag/mtime(它们每轮都变而内容没变),
这解掉交接简报 §8 的那个 open question。

## 7. 为什么"只出产物"就够 —— enable/disable 全程不碰治理

ADR-0050 把 enable 拆成两阶段,而 `/team enable` 早已瘦身成**只写 squad**:

| 阶段 | 干什么 | 谁干 | 在公网怎么满足 |
|---|---|---|---|
| 一·物化/全量 | 按 roster 把资源**全量**铺到手的原生位 | projector / install-team | `oc join/sync` 解 bundle 跑 applier |
| 二·运行期门 | PreToolUse 按本项目 squad **收窄** | `squad_policy.py`(hand-neutral) | 随 bundle 下发,本地执行 |

`squad_set()` 只改 `projects/<slug>/squad.yaml`,**不碰 `team/core/*.yaml`,不调 projector**。
而 `squad_policy.py` 在 `compile/_shared/` 里,`build_bundle.py` 的 `_MZ_INCLUDE` 含 `compile`、
`_MZ_EXCLUDE_DIRS` 只剔 `serve/client/tests/install` ⇒ **门内核随 bundle 一起下发**。

所以公网 team 服务只需三个能力:**bundle 分发 · `squad_get` · `squad_set`**。

> 0064 当初选"**全量 bundle、不切子集**"的红利正好在这里回收:阶段一就是全量铺,
> 切了子集反而让本地 enable 无米可炊。

**公网能干 / 不能干**:

- ✅ 对**已在 bundle 里**的资源做 enable/disable(纯 squad 写 + 本地门)
- ❌ **新增/删除资源本身**(改 `team/core/catalog.yaml` / `roster.yaml`)—— 治理留私域,
  按 ADR-0064 只收推荐进 `.oc-suggestions.json`,创始人裁决
- ❌ 任何改 `team/core/*.yaml` 的通道 —— 公网**根本没有**

## 8. 手的双栈接入

| | 私域的手 | 公网的手 |
|---|---|---|
| 端点 | `brain-mcp`(本机/tailnet) | oc-cockpit 的 memory server + team 服务 |
| 能看到 | **全部**项目 | 仅 `exposure=public` |
| 契约 | `learn_deposit` / `squad_get` / `squad_set` | **同一套,同名同签名** |

**为什么不是全员切公网**:`exposure=private` 的项目在公网上根本不可见,若把手全部改走公网 server,
这些项目就失去任何接入面 —— 分级自我推翻。双栈的代价只是两个面要守同一份契约(须有 CI 守)。

## 9. 安全

继承 ADR-0062 内核 + ADR-0064 应用层准入,本文新增/收紧:

1. **写面扩大了**:从"创始人点面板"变成"任意公网的手 deposit" ⇒ 准入(key/token)承重更大,
   钥匙的发放/轮换/吊销是本线的主要风险。
2. **memory 写入门**(已实现,`dumper/`):
   - `intents.validate()` 硬锁 `scope=project`,公网回流不许写 global memory。
   - `intents.SLUG_RE = ^[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?$` —— 正是
     `brain-mcp/domains/project/project.py::normalize()` 的值域。
   - `apply._require_known_slug()` —— slug 必须已在 `projects_registry.list_all()` 里,
     **公网不许凭空建项目**。

   > 挡的是一条**私域任意路径写**:slug 一路流到 `projects_registry.memory_path()`
   > = `os.path.join(root(), slug) + "/memory.md"`,那里不做任何 sanitize,且
   > `_project_file(create=True)` 会 `os.makedirs`。传 `../../../…` 即可在私域任意可写目录
   > 建 `memory.md` 并追加攻击者可控内容 —— 而那类文件正是要被注入进大脑提示词的东西。
3. **快照仍 metadata-only**:`whitelist.py` 是快照唯一构造器,本文不给它开任何正文口子。
4. **exposure 缺省 private**,且 `public → private` 是单向门(§2)。

## 10. 待定(实现期)

- 准入钥匙形态(单 key / per-hand token / 短期签名 URL)与吊销机制。
- squad 操作流的字段白名单(`intents.py` 要新增 `target: "squad"`)。
- 公网 server 与面板服务的进程/端口划分(同机两 systemd 单元,ADR-0064)。
- team 前端从 `gen-portal-view.py` + webui 迁到 oc-cockpit 的具体拆法。
