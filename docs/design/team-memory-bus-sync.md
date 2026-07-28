---
doc: design
title: "team + 项目 memory 的公网化与双向同步 — dumper 意图流实现契约(窄范围)"
status: draft
summary: "bus 意图流字段白名单(memory 已实现/team 落 .oc-suggestions.json)+ 公网 bundle 只读端点契约 + 私域侧 materialize 暴露改动清单"
adrs: ["0055", "0062", "0063", "0064"]
last_reconciled: "2026-07-26"
---

# team + 项目 memory 的公网化与双向同步(线 B 实现设计)

> ## ⚠️ 部分去锚定(2026-07-28)
>
> 本文写于 bus 时代,其**传输层部分已作废** —— ADR 0072(2026-07-26)把跨域主路
> 从 bus 邮筒换成 tailnet 隧道,bus 已完全退出;`dumper/dump_bundle.py` 与 `dumper/cron.sh`
> 已于 2026-07-28 **删除**(本文 §7 仍写着它们"新增",那是历史语境,别照做)。
>
> | 本文内容 | 现状 |
> |---|---|
> | bus 分支契约 / `dump_bundle.py` 推送 / 10 分钟 cron | ⛔ **作废**,改走隧道直调 |
> | 公网 bundle 只读端点 | ⛔ 改由大脑 `GET /bundle/*` 直发(ADR 0055) |
> | **意图流字段白名单**(§4) | ✅ **仍然有效** —— 落在 `dumper/intents.py` |
> | **SLUG_RE 规则**(§4) | ✅ **仍然有效** —— `project/materialize/model/project_resolver.py` 引它 |
>
> 权威现状见 [ADR 0072](../adr/0072-cross-domain-tunnel-replaces-bus-as-primary-path.md)。

> **交接契约**:[`docs/briefs/thread-b-team-memory-public-sync.md`](../briefs/thread-b-team-memory-public-sync.md)。
> **权威边界**:ADR-0055(client-server 分发)/ 0062(跨域感知宪法)/ 0063(bus 双向)/ 0064(team 公网服务)。
> **落点纪律**:私域 glue 全部落 `dumper/`;公网端点服务代码属于 `oc-cockpit` repo,本文只钉契约,不落那边的实现。

## 0. 这篇是什么 / 不是什么

这是线 B(team + 项目 memory 双向同步)的**实现级设计**,回答"`dumper/` 具体怎么改、公网端点长什么样",
供落地前对齐,不是新的架构决策(没有新增 ADR)。

**范围边界(2026-07-26 创始人拍板)**:本篇**不采纳** ADR-0066(status: `proposed`)与
[`cross-domain-data-plane.md`](cross-domain-data-plane.md)(status: `draft`)引入的 **squad 双向对象 / 逐项目
`exposure` 分级 / append-only 回流重构**——那条线仍在提案阶段,等它转 `accepted` 再并轨。本篇按**原交接简报
§2/§3 的窄范围**实现:双向只有 **team**(推荐流)与**项目 memory**(upsert 意图,`hermes-home/projects/<slug>/memory.md`),
**不含 squad,不改现有 `intents.py` 的 upsert 意图模型**。见 §6 与 ADR-0066 的关系。

## 1. 现状盘点(读代码得出的结论,不是猜测)

`dumper/` 的意图流骨架(`intents.py` + `apply.py`)已经把 **memory** 这条基本做完:字段校验、slug 越权写防护、
selftest 全绿,`_apply_memory` 已经在调用既有的 `memory_tools.write()`。真正的缺口只有三处:

| 缺口 | 现状 | 本文对策 |
|---|---|---|
| team 写入未接通 | `apply.py::_apply_team` 无条件 `Reject("待创始人放行")` | §3.2:落 `.oc-suggestions.json` 推荐台账 |
| memory 索引混入 profile 级全局文件 | `adapters/memory.py::index()` 把 `MEMORY.md`/`USER.md`/`global-notes.md` 也吐进快照 | §4:`index()` 只出 `projects` 部分 |
| 公网 bundle 端点不存在 | `serve/bundle_server.py` 只有 tailnet 私域这一份 | §2 + §5:契约 + 送达通道 |

## 2. 公网只读分发端点契约(ADR-0055/0064)

服务代码本身在 `oc-cockpit` repo(不在本仓库),本节只钉契约,供两边对齐实现。

**路由**(照抄 `team/materialize/serve/bundle_server.py` 已验证的形状):

```
GET /oc                      → oc 客户端脚本(curl | sh 上手第一步)
GET /bundle/<hand>           → <hand>.tar.gz          (全量 bundle,不切子集,ADR-0064 裁决)
GET /bundle/<hand>/manifest  → <hand>.manifest.json   ({schema, hand, version, files, tar})
```

**准入**:请求头 `X-OC-Key: <token>`。服务端只持有 **key 的 sha256**,不持明文——泄漏准入清单也换不回
可用 key。校验失败(缺失/不在清单)→ `401`。**吊销** = 从清单摘掉该 hash;因为 token 是无状态 bearer,
不需要"撤销"动作本身,下一次准入清单刷新即生效。

**缓存/判变**:客户端与服务端都以 `manifest.version`(内容哈希)判断"要不要重拉",**不用 etag/mtime**——
`build_bundle.py` 产的 `tar.gz` **不是字节确定的**(同内容两次构建,sha256 不同但 `version` 恒定,已实测)。

**部署形态**:一台北京机、两个独立 systemd 服务(Cockpit 面板 / team 资源服务,ADR-0064),互不共享进程。
具体端口分配是 `oc-cockpit` 部署时定的事,本文不越权建议具体数字。

## 3. team + 项目 memory 意图流字段白名单

### 3.1 memory —— 已实现,确认口径,不改整体设计

`dumper/intents.py::validate()` 现状(有 `selftest` 兜底,读代码确认):

| 字段 | 规则 |
|---|---|
| `id` / `target=memory` / `op=upsert` | 必填,`op` 只此一种 |
| `content` | 必填,≤20000 字符(`MAX_CONTENT`) |
| `scope` | 锁死为 `"project"`,传别的一律拒(公网不许碰全局记忆) |
| `slug` | 必填(因 `scope` 锁定 project);须匹配 `SLUG_RE`(`^[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?$`)**且**在 `projects_registry.list_all()` 已注册名单里(`apply.py::_require_known_slug`,公网不许凭空建项目) |
| `title` | 可选 |

应用路径:`memory_tools.write(content, scope="project", slug=slug, title=title)`——和手侧 `learn_deposit` 走
同一个底层函数,不新开写通道。**这条链路已达标,本文不改动 `intents.py`/`apply.py::_apply_memory`。**

### 3.2 team —— 新设计:落 `.oc-suggestions.json` 推荐台账(2026-07-26 已确认)

`team_tools.py` / `materialize/api.py` **没有任何程序化写 `team/core/*.yaml` 的入口**——现有的团队编辑方式是
team-builder 在 chat 里直接改 yaml,不是可调用函数。ADR-0064 已明确团队这条线的写侧原则:
**只收推荐,不做裁决**,并指定复用 [`team-suggestions.md`](team-suggestions.md) 现成的 `.oc-suggestions.json`
台账格式(team-builder 产、`gen-portal-view` 读、创始人在 webui Team 面板 review)。故公网 team 写意图
**落进这份台账**,不是假装存在一条"team yaml 既有写入路径"。

字段白名单(复用 `intents.py` 现有通用校验,**不需要新增字段或改 `intents.py`**):

| 字段 | 规则 |
|---|---|
| `id` / `target=team` / `op=upsert` | 必填 |
| `content` | 必填,≤20000 字符,作为建议正文 |
| `title` | 可选,建议标题 |
| `slug` / `scope` | 不使用(team 是独立 tab,不按项目切) |

应用路径(`apply.py::_apply_team` 新实现):路径经 `team/materialize/state/oc_paths.py::resolve_hermes_home` +
`oc_ledger` 解析(调用既有纯函数取路径,不改 `team/` 代码),追加一条记录到
`$HERMES_HOME/projects/one-creator/.oc-suggestions.json`:

```json
{
  "id": "cockpit-<intent-id>",
  "type": "cockpit-intent",
  "priority": "medium",
  "title": "<title 或默认『来自 Cockpit 的团队提案』>",
  "targets": [],
  "reason": "<content>",
  "handoff": "<content>",
  "source": "cockpit",
  "submitted_at": "<submitted_at>"
}
```

`id` 加 `cockpit-` 前缀,和 team-builder 自己写的 `sug-NN` 区分开,避免 ID 撞车。写入语义是
"读全量数组 → 按 id 去重 → append → 写回",**不覆盖** team-builder 已写的其它建议。

> **面板文案提醒(供 `oc-cockpit` 前端参考)**:team 意图的"已应用" ≠ "已生效"——落地动作是"排队进
> 创始人的 review 队列",不是"team 已改"。`applied_intents` 回写的语义因此是"私域已收到并入队",
> 前端应措辞为"已提交给团队治理队列",避免创始人误以为团队已经变了。

## 4. materialize 公网暴露改动清单(落 `dumper/`,不改 `team/`)

| 文件 | 改动 | 说明 |
|---|---|---|
| `dumper/apply.py` | 改 | 实现 `_apply_team`(§3.2) |
| `dumper/adapters/memory.py` | 改 | `index()` 去掉 `global` 部分,只保留 `projects`(见 §1 缺口二;简报 §2:"profile 维度的策展快照 MEMORY.md/USER.md 不在本线范围") |
| `dumper/_bootstrap.py` | 改 | 新增 `ensure_materialize_state()`,挂 `team/materialize/state` 到 `sys.path`,供 `apply.py` 读 `oc_paths` |
| `dumper/dump_bundle.py` | **新增** | 私域侧:读 `team/.gen/bundles/<hand>.manifest.json`,`version` 未变则跳过;变了就把 `.tar.gz` + `.manifest.json` 推到 bus 第三分支(§5),覆盖式单提交,和 `dump.py` 同款纪律。**不改 `build_bundle.py`**,只新增一个消费其产物的推送脚本 |
| `dumper/admission.py` | **新增** | 准入 key 的生成/吊销/清单管理:`secrets.token_urlsafe` 生成明文、只把 **sha256** 写进随 bundle 一起推的 `admission.json`;明文 key 走 bus 之外的私下渠道交给用它的人 |
| `dumper/.state/admission_keys.json` | **新增(不进版本库)** | 本地台账,同 `.state/applied.json` 一个纪律,已被 `dumper/.gitignore` 的 `.state/` 规则覆盖 |
| `team/materialize/serve/bundle_server.py` / `build_bundle.py` | **零改动** | 只管编译产物,不需要知道"谁在公网验证请求" |

## 5. bundle 送达通道:bus 第三分支(2026-07-26 已定)

ADR-0064 只是"建议"复用 `oc-cockpit-bus` 加第三条分支、未定;本文**确认采用**这个方案(而非私域主动
`rsync`/`scp` 到公网机的替代方案)——理由:心智模型与 `brain`/`cockpit` 两条已用分支统一,复用现成的
deploy-key 凭据纪律,不必新开一条凭据管理线。

**分支布局(建议名 `bundles`,最终名由落地时对齐 `oc-cockpit-bus` 一方确认)**:

```
oc-cockpit-bus:
  master    人工,契约文档
  brain     私域推,公网拉 —— brain/latest.json(状态快照)
  cockpit   公网推,私域拉 —— cockpit/pending.json(操作意图)
  bundles   私域推,公网拉 —— bundles/<hand>.tar.gz + <hand>.manifest.json + admission.json  ← 本文新增
```

同款纪律:每方向一分支、`commit --amend` + `push --force-with-lease` 覆盖式单提交、历史恒 1 commit。
`dumper/dump_bundle.py` 推送前先比较本地 `manifest.version` 与 bus 上现有版本,相同则跳过——避免每轮
CI/cron 无条件重传二进制并在远端堆悬挂对象(同 §2 的缓存判变逻辑,写侧的镜像)。

**后续动作(不在本轮范围)**:`oc-cockpit-bus/README.md` 需要补一节描述 `bundles` 分支契约,待 `dumper/dump_bundle.py`
落地时一并提 PR 到该仓库。

## 6. 与 ADR-0066 / cross-domain-data-plane.md 的关系(避免未来读者混淆)

`cross-domain-data-plane.md`(status: `draft`,对应 ADR-0066 status: `proposed`)描述的是**更大范围**的方案:
squad 作为第三个双向对象、逐项目 `exposure` 分级、memory/squad 回流改成 append-only 流(而非本文沿用的
upsert 意图模型)。**两篇不冲突,是范围包含关系**:本文是 ADR-0066 落地前、在 ADR-0062/63/64 既有范围内
的**过渡实现**;若 ADR-0066 转 `accepted`,本文描述的 `intents.py` upsert 模型、`memory.py` 索引口径会被
其 append-only 回流机制替换,届时本文应加历史 banner 或直接由 `cross-domain-data-plane.md` 收编。

**判据**:讨论"squad / exposure / 项目 memory 正文出境"→ 看 `cross-domain-data-plane.md`;讨论
"`dumper/` 现在具体怎么写、bundle 端点契约、team 建议台账落点"→ 看本文。

## 7. 未决事项(留实现期 / 需回私域对齐)

1. `bundles` 分支的最终命名、`admission.json` 的具体 schema 字段,落地时与 `oc-cockpit` 一方对齐一次。
2. 准入 key 的轮换频率/流程(§4 `admission.py` 只提供机制,不代创始人定运营节奏)。
3. 公网两个服务(Cockpit 面板 / team 资源服务)的端口划分——`oc-cockpit` 部署时定,本文不越权建议。
4. `apply.py::_apply_team` 落地后,`.oc-suggestions.json` 面板文案(§3.2 提醒)需要 `oc-cockpit` 前端配合调整措辞。
