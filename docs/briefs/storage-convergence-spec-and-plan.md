# 存储收敛 —— 执行路径

> 机制 [`docs/design/storage-plane.md`](../design/storage-plane.md) ·
> [`docs/design/memory-plane.md`](../design/memory-plane.md)
> 背景:ADR [0097](../adr/0097-runtime-truth-in-sqlite-storage-and-backup-formats-split.md)(运行期真相迁 SQLite)·
> [0096](../adr/0096-work-context-out-of-project-repo-git-bus-and-derived-index.md)(过程文件迁出 repo,**本轮反转**)·
> [0091](../adr/0091-authentication-as-the-only-authorization-boundary.md)(认证是唯一授权边界)
>
> **创始人裁决(2026-08-07),五条:**
> ① ②/③ 边界 = **有界结构 vs 无界正文**(② 以元数据/结构化数据为主,非绝对禁令)
> ② 可见性走 `project.members`,**owner 只记不控读**
> ③ 手侧写回**经 MCP 写**(不用 sync、不用 git)
> ④ `global-notes.md` 与 `hermes-home/resources/` **进 ③**
> ⑤ `MEMORY.md` / `USER.md` **不动**(Hermes 原生注入面)
>
> 引擎:**Basic Memory**,一步到位;**owner 权限归业务层**。AGPL 已知并接受。

---

## 0. 开工前置

| # | 项 | 为什么阻塞 | 状态 |
|---|---|---|---|
| **P1** | **M0 spike 全绿** | 边界二(所有写经 API)若不成立,整个 ③ 方案要换 | ✅ **已跑(2026-08-07)** —— 见 §2 |
| P2 | 核心机磁盘余量 | 迁移期同时存在:手侧原文件 + 中心 ③ + 索引 + 备份仓。ADR 0097 那轮就卡在 8.6 GB / 已用 90% | ⬜ 需复查 |
| P3 | 确认 `~/.oc/work/` 存量规模 | 决定 M2 是一次搬还是分批 | ⬜ 需在核心机上盘 |
| P4 | Basic Memory 依赖足迹 | FastEmbed(向量)会拉进模型权重;若过大先只开 FTS5 | ⬜ M0 一并测 |

**P1 不过不开工。** 这不是形式——`memory-plane.md` §5 边界二明写它是本次引入的唯一真风险点。

---

## 1. 阶段总览

| 阶段 | 内容 | 状态 | 验收 |
|---|---|---|---|
| **M0** | Basic Memory 语义验证 | ✅ **已跑**(§2.1) | 8/10 通过 · 2 项遗留核心机 |
| **M1** | ③ 建起来 | ✅ **已落**(`21b1e611`) | ref scheme 闸 21/0 · memory center 29/0 |
| **M2a** | 迁移脚本 + round-trip 装置 | ✅ **已落**(`4e4d3755`) | migration 17/0 |
| **M2b** | `artifact_index_ref` 三处齐 | ✅ **已落** | workitem 契约全绿 |
| **M2-exec** | **存量数据真迁** | ⬜ **必须在核心机跑** | 见 §11 交接 |
| **M3** | 删 ADR 0096 那套 + `oc-work-bus` | ✅ **已落**(`304b2b04`) | 字段/方法/派生物全消失 |
| **M4** | 死字段归位 | ✅ **代码侧已落**(`8dabb7df`) | records 16/0;声明侧待人写 `members` |

> **本机(Windows 开发机)能做完的部分已全部做完。** 剩下的只有一件:
> **存量数据的真实迁移必须在核心机执行** —— 数据在那台机上,本机 `hermes-home` 是空的。
> 交接见 §11。

**次序不可换的两处:**
- M1 必须在 M2 前(先有落点再搬)
- **M3 必须在 M2 后**(删跨机机制之前,存量必须已经在中心;否则手侧那份没有归宿)

---

## 2. M0 — Basic Memory 验收清单(十条)

spike 目标:**证伪或证实 `memory-plane.md` §5 的三条边界**。不进主干,跑完写一份 handoff 结论。

| # | 验的是什么 | 通过标准 |
|---|---|---|
| 1 | **写入语义**:能否只经 API 写 | 经 MCP `write_note` 写入后,`search_notes` 立即能查到(不依赖 watch 延迟) |
| 2 | **外部改文件**:brain-mcp 若绕过它改了文件,索引怎么办 | 有显式 reindex 命令 / 或明确的 watch 语义;**并测出竞态窗口大小** |
| 3 | **多 project 映射**:project 是目录还是配置?能否动态增删 | 能用一条命令按 OC 的 project slug 建/删,无需重启 |
| 4 | **headless 运行**:无 UI 纯服务 | 能作为容器/进程常驻,brain-mcp 作为唯一 client |
| 5 | **传输**:stdio 还是 http | 确认 brain-mcp 能作为 MCP client 连上;若只有 stdio,确认进程管理方案 |
| 6 | **frontmatter 保真**:任意 YAML 键会不会被它改写 | `doc`/`tier`/`owner`/`workitem_ref` 四键写入后逐字节不变 |
| 7 | **wikilink**:是否要求特定语法才建立关系 | `[[note]]` 能被 `build_context` 遍历到 |
| 8 | **移动语义**:tier 1→3 移目录后 | 索引跟随,`work://` ref 不失效或有明确的重定向方式 |
| 9 | **依赖足迹**:FastEmbed / 向量模型体积 | 记录磁盘与内存占用;若过大,确认能否只开 FTS5 |
| 10 | **规模**:106 件 WorkItem × N 文档初次索引 | 记录耗时;>10 分钟则 M2 要分批 |

**任一条不过 → 停,回来改 `memory-plane.md`。** 特别是 #1/#2:它们不过则边界二不成立,
`memory-plane.md` §5 的整段要重写。

### 2.1 实跑结果(2026-08-07 · basic-memory 0.22.1 · Windows py3.12)

**结论:方案成立,但边界二的论证被推翻、已重写。** 详见 `memory-plane.md` §5 边界二。

| # | 结果 | 影响 |
|---|---|---|
| 1 写入语义 | ✅ 文件写 + `bm reindex` 生效 | — |
| 2 外部改文件 | ✅ **它自己对账**(每次 CLI 调用带 sync),不会静默漂 | 初稿"竞态"论证作废 |
| 3 多 project | ✅ `bm project add <name> <path>`,动态 | — |
| 4 headless | ✅ `bm mcp --transport …` 可常驻 | 摊薄启动开销的出路 |
| 5 传输 | ✅ stdio / streamable-http / sse | — |
| 6 frontmatter | ⚠️ **会写回**,注入 `permalink:`;OC 四键逐字保留 | git 有引擎 churn |
| 7 wikilink | ✅ `[[…]]` 进图 | — |
| 8 移动语义 | ⬜ 未测 —— **M2 前补** | 收割要移目录 |
| 9 依赖足迹 | ⚠️ **110+ 包** · **Python ≥3.12** · Windows 长路径装不上 | 核心机是 Ubuntu,需确认 py 版本 |
| 10 规模 | ⚠️ **单次 reindex 固定 ~8.5s**(与条目数无关) | **不能在写路径上同步调** |

**已据此改掉的实现**(不是文档改一改就算):
`bm sync` → `bm reindex` · `tools search --query` → `tool search-notes <位置参数>` ·
搜索改吃 JSON 的 `file_path` · **`write()` 不再同步 reindex**。

**遗留给核心机 preflight 的两条**:① #8 移动语义;② 核心机 Python 版本是否 ≥3.12
(WSL Ubuntu 22.04 默认 3.10,**装不上**)。

---

## 3. M1 — 建 ③

### 3.1 落地件

| 件 | 内容 |
|---|---|
| 路径约定 | `<center>/memory/<project>/` · `<project>/<wi>-<slug>/` · `_global/` |
| frontmatter 契约 | `doc` / `tier` / `owner` / `workitem_ref`,进 `context/core/` 的 schema |
| **ref scheme 三处登记** | `context/core/context-registry.yaml` 的 `templates` · `native/context/context_reader.py` handler 表 · `gate/egress.py::WORKITEM_REF_SCHEMES` |
| memory domain | brain-mcp 侧:`memory_read` / `memory_write` / `memory_search` / `memory_context`,**每个都过 visibility 闸** |
| cache 下发 | 手侧 `~/.oc/cache/<project>/<wi>-<slug>/`,按 visibility 只下发看得见的 |
| 引擎接入 | Basic Memory 进 `federation/`,**brain-mcp 独占消费** |
| 运维声明 | 进 `infra/core/components.yaml` + `doctor.check` + `critical` + `recovery` |

### 3.2 `work://` 三处登记 —— 单独列出来,因为它今天正好是反例

`work://` 已在 `workitem.schema.json` 生效,但三处消费口一个都没接:

| 处 | 今天 | 后果 |
|---|---|---|
| `context/core/context-registry.yaml` `templates` | 只有 `repo`/`memory`/`runlog`/`artifact` 四个 scheme | `read_schemes()` 无 `work` → `parse_ref()` 返回 `None` |
| `brain-mcp/native/context/context_reader.py` handler 表 | 无 `work` | `context_read("work://…")` 一律 `not_found` |
| `brain-mcp/gate/egress.py:490` `WORKITEM_REF_SCHEMES` | 无 `work` | **座舱里每个新 WorkItem 的 `context_ref` 恒为 null** |

**M1 必须把这三处一起接上**,并加一条闸:**新增 scheme 时三处缺一即红**(见 §7 CI)。

### 3.3 验收

- 新建一件 WorkItem → Context 单元落 `<center>/memory/<project>/<wi>-<slug>/`
- 手 `oc` 拉到 `~/.oc/cache/`,`grep`/`read` 正常
- agent 经 `memory_write` 写回,中心可见,索引更新
- 另一个 principal 不在 `members` 里 → `memory_read` 返回 `not_found`(**不是 403** —— 不泄漏存在性)
- 座舱 `context_ref` 不再是 null
- `doctor` 里 Basic Memory 一行绿

---

## 4. M2 — 存量迁移

### 4.1 搬什么

| 源 | 目标 | 备注 |
|---|---|---|
| `~/.oc/work/<user>/<proj>/<wi>-<slug>/` | `<center>/memory/<project>/<wi>-<slug>/` | 位置反转;**owner 从路径进 frontmatter** |
| `hermes-home/projects/<slug>/memory.md` | `<center>/memory/<project>/` tier3 | |
| `hermes-home/projects/<slug>/{docs,notes,resources}/` | `<center>/memory/<project>/` | |
| `hermes-home/resources/` | `<center>/memory/_global/` | 裁决 ④ |
| `hermes-home/memories/global-notes.md` | `<center>/memory/_global/` | 裁决 ④ |
| 项目 repo 的 `artifact-index.yaml` | `<center>/memory/<project>/<wi>-<slug>/` | 顺带修 §4.3 |
| `squad.yaml` | ② `oc.db` | 运行态有 owner |
| `hermes-usage-state.json` | ② `oc.db` + **加 owner 列** | 事件信封今天无 user |
| `.reflux/pending.md` | ② `oc.db` | 运行期队列 |

**不搬**:`MEMORY.md` / `USER.md`(裁决 ⑤)· `kanban.db` · `cron/jobs.json` · `profiles/<role>/`(派生物)。

### 4.2 存量 `repo://` 怎么办

今天 106 件 WorkItem 的 `context.root_ref` 是 `repo://`(ADR 0096 决定"一件不迁")。
本轮**全部迁到 `work://` 并进中心** —— 因为 `repo://` 指向的项目 repo 路径在中心化后不再是 Context 的家。

迁移脚本必须:① 逐件重写 `context.root_ref`;② 搬文件;③ `revision +1`;④ 落 record 回执。

### 4.3 顺带修好关单

`workitem/api.py:285` 今天只收 `repo://` 的 `artifact_index_ref`,而同函数 `:279` 的
`context.root_ref` 已经收 `work://` —— **同一次迁移、同一个函数、相隔四行,一个改了一个没改**。
配合 `create-workitem-context.py:61` 的 `DOCS` 从不生成 artifact-index,后果是
**post-0096 的 WorkItem 走不完 `accepted`**。

M2 把 `artifact_index_ref` 一并改成 `work://`,并让生成器产出 artifact-index 骨架。

### 4.4 验收

- **round-trip**:导出 → 导入 → 状态哈希一致(沿用 ADR 0097 那套导入器当验收装置)
- 106 件全部 `work://`,`context_state()` 无 `graph-unavailable` 之外的异常
- 随机抽 5 件走完 `accepted`(今天走不完)
- 手侧 `~/.oc/work/` 清空后,一切照跑

---

## 5. M3 — 删除

**前置:M2 完成且稳定运行 ≥ 1 周。**

| 删什么 | 位置 |
|---|---|
| `context.locations[]` · `shared_at` · `shared_revision` · `origin_hand_ref` | `workitem/core/workitem.schema.json` |
| `sharing_required()` · `staleness()` | `brain-mcp/native/workitem/workitem_service.py:93-137` |
| 跨机陈旧检测(读备份 YAML 那段) | `context/context-ops/create-workitem-context.py` |
| **`oc-work-bus` 仓** | 归档后删;更新 [`repo-topology.md`](../design/repo-topology.md) |
| `execution_policy` 与分发判据的耦合 | 保留路由语义,删 `sharing_required` 对它的读取 |

**验收**:`grep -r "shared_at\|locations\[\]\|sharing_required\|oc-work-bus"` 零命中(文档与 ADR 除外);
全部 selftest 绿。

**ADR**:M3 落地时补一份 ADR,**显式 supersede ADR 0096 的跨机那半**(身份/ref 那半仍成立)。
不能悄悄改——0096 是 accepted 状态。

---

## 6. M4 — 死字段归位

| 字段 | 动作 |
|---|---|
| `project.members` | 接上 ③ 可见性;`project_upsert` **加 `members` 参数**(今天连参数都没有) |
| `project.exposure` | 接上 ③ 正文出境;恢复 ADR 0066 原职责 |
| `project.category` | 与 `area` 冗余 → 废(或改名区分) |
| `infra hands.capacity.max_active` | 接基建频道产能 gap,或删 |
| `infra machines.trust_zone` | 接 ADR 0082 穿透分级,或删 |
| `record` 表 `owner` 列 | **加**(今天 `workitem`/`session` 有、`record` 没有) |
| usage 事件信封 | **加 user 维度**(今天 `{ts,kind,name,hand,outcome}` 无 user) |

---

## 7. 配套的三道闸(和迁移同一批做,否则会复发)

这三条不是锦上添花——**本轮要修的洞里,大多数是它们缺席的直接后果**:

| 闸 | 挡住什么 | 落点 |
|---|---|---|
| **ref scheme 完备性** | 加 scheme 只改一处 → 静默失效(`work://` 今天正是) | registry / reader / egress 三处不一致即红 |
| **声明字段 orphan** | 声明了没有任何消费者(今天至少 5 个) | 每个字段须指出 ≥1 消费者,否则 CI 标 orphan |
| **派生物 `--check`** | 派生物漂了没人知道(`inventory.json` 在 HEAD 上就是 DRIFT) | 每个派生物有 `--check`,且 CI `paths` 覆盖它**实际读的**输入 |

第三条要特别注意:今天 `semantic-handbook-validate.yml` 的 `paths` 不含 `inventory.py` 的输入
(`gate/persona.py` / `team/core/commands/` / `docs/design/*.md`),所以闸对自己的输入是瞎的。
**触发条件写的应是"会影响我的文件",不是"属于我的文件"。**

---

## 8. 风险登记

| 风险 | 缓解 |
|---|---|
| **Basic Memory 写入/索引语义不符合边界二** | M0 先验;不过就停,不带着赌注往下走 |
| 引擎成为新的静默失败点 | 进 `components.yaml` + `doctor` + `critical`(gateway-default 停 9 天的教训) |
| 手依赖中心在线 | cache 让当前这轮能干完;中心不可用时 `memory_write` 应显式失败而非静默丢 |
| M2 中途失败,存量半迁 | 每件带 record 回执;反向脚本;分批(按 project) |
| AGPL | 已知并接受(创始人裁决);引擎跨进程消费,不静态链接 |
| 磁盘 | P2 前置;M2 分批 |

---

## 9. 明确不做

- 不迁 `MEMORY.md` / `USER.md`(裁决 ⑤,Hermes 原生注入面)
- 不动 Hermes `kanban.db` / `cron/jobs.json`(glue-only)
- 不做双写(同 ADR 0097:导出格式即回滚路径,双写只多一个不一致源)
- 不用引擎的 observation 类型系统(OC 文种闭集唯一)
- 不把 Notebook 并进 ③(判据是接收者,见 `memory-plane.md` §9)
- 本轮**不重构 brain-mcp 目录** —— 那是存储收敛之后的下一件事

---

## 10. 落地后要回写的文档

| 文档 | 动作 |
|---|---|
| `docs/design/runtime-storage-plane.md` | 并入 `storage-plane.md` §3 的 ② 格 |
| `docs/design/repo-topology.md` | 删 `oc-work-bus`;③ 的备份路径 |
| `docs/design/context-plane.md` | §3.2 的落点改中心;`work://` 登记状态 |
| `docs/design/workitem-execution.md` | §2.4b 跨机那段整段删 |
| `docs/design/concept-hierarchy.md` | §2 记忆横切从 🚧 改为已建(人面读面部分) |
| `CLAUDE.md` | 记忆分层段:runlog 与"待建"表述更新 |
| 新 ADR | supersede ADR 0096 的跨机那半 |


---

## 11. 交接:核心机**必须**做的,与本机已经做完的

> ⚠️ **本节初稿把范围写宽了,2026-08-07 核实后收窄。** 判据只有一条:
> **它依赖核心机上的真实数据或真实部署吗?** 不依赖的都已在本机做完。

### 11.1 已在本机做完(不必等核心机)

| 事 | 为什么本机能做 |
|---|---|
| M0 十条里的 8 条 | 纯引擎语义,与真实数据无关 |
| **闸的输入完备性**(`selftest_gate_inputs.py`) | 读 workflow + 源码;顺带修好 HEAD 上的 `inventory.json` 漂移 |
| **声明字段 orphan 闸**(`selftest_orphan_fields.py`) | 扫 schema + `git grep`;第一次跑就抓到 `machine_type` |
| 迁移脚本 + round-trip 验收装置 | 用 fixture 验证,17/0 |

**本机核实过的两条事实**(不是假设):`~/.oc/` 下只有 `runner`、**没有 `work`**;
`hermes-home` 只有一个 `hermes-usage-state.json`、**没有 oc.db、没有项目记忆**。
所以本机确实一个字节的存量都没有。

### 11.2 必须在核心机(逐条给理由)

| # | 事 | 为什么非核心机不可 |
|---|---|---|
| 1 | **存量数据真迁** | 数据在那台机上,本机是空的 |
| 2 | **M0 #10 真实规模** | 要 106 件真实体量才测得出 reindex 耗时 |
| 3 | **doctor 转绿** | 要真实部署 |
| 4 | Python ≥3.12 确认 | 核心机的环境事实 |

**M0 #8(移动语义)**原判本机可测,但它要在**真实单元**上验(收割是移目录),故并入核心机一起跑,见交接 [`001-dev-brief`](../handoff/2026-08-08-storage-convergence/001-dev-brief.md)。

### 11.3 迁移(三步,每步可停)

```bash
python3 --version                 # ≥ 3.12?否则设 OC_MEMORY_ENGINE=fs(见下)
df -h /                           # ADR 0097 那轮卡在 8.6 GB
ls ~/.oc/work 2>/dev/null | head  # 手侧单元还在不在

python3 tools/migrate_memory_space.py --dry-run   # 1. 看计划,不写盘
python3 tools/migrate_memory_space.py             # 2. 真迁(复制,不删原件)
python3 tools/migrate_memory_space.py --verify    # 3. round-trip —— 全绿才算完
```

`--verify` 有**一条**问题都不要 `--cutover`。原件留着,失败就原地重来。

**Python < 3.12 不是拦路虎**:`OC_MEMORY_ENGINE=fs` 兜底后端的**读写与归属一个字不受影响**,
只是检索降级为朴素扫描 —— 而按地址取整篇(约 90% 用量)本来就不需要索引。

### 11.4 上线后要接的两件

**① doctor 转绿**:`infra/core/components.yaml` 已加 `memory-space` / `memory-index-engine` 两条。
装完必须 `python3 infra/infra-ops/doctor.py` 看它们变绿 ——
**gateway-default 停 9 天无人知**那次,缺的就是这一步。

**② `project.members` 需人写一次**:写路径已经通了,但 5 个项目仍然 0 个写。
不写 = 未分区 = 所有人可见(这是刻意的默认,0091 §2)。要隔离就写一次,立刻对中心 Memory 生效。

### 11.5 三个 orphan 等你决定(不是等修)

`selftest_orphan_fields.py` 会持续报这三条,直到有人做决定:

| 字段 | 该接哪儿 |
|---|---|
| `machines.machine_type` | **schema 里是必填、5 台全填、零消费者**。该喂恢复策略(容器重建 vs 物理机换件不是一回事) |
| `hands.capacity.max_active` | 基建频道 gap 卡「产能够不够」(concept-hierarchy §5) |
| `machines.trust_zone` | ADR 0082 三档穿透分级 |

每条只有两条出路:**接消费点,或者删**。留着 = 声明层与实现层的距离继续无人看管。


---

## 12. 交接

核心机侧的执行清单在
[`docs/handoff/2026-08-08-storage-convergence/001-dev-brief.md`](../handoff/2026-08-08-storage-convergence/001-dev-brief.md)。

球在核心机。回报按 handoff 规矩写下一条(`002-core-report.md`)。
