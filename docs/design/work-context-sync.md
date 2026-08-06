---
doc: design
title: "过程文件跨机同步 — work:// 是身份 · git 即总线 · 推送判据可算 · 索引钉住 revision"
status: current
summary: "WorkItem 过程文件住手侧 ~/.oc/work(核心机为 <hands-workspace>/.oc-work),用 work:// 寻址;机器标识不进 ref 而进 locations;跨机才推、判据从 execution_policy × hands.yaml 算出来;index.yaml 与 .gitignore 都是派生物,每条钉住推送当时的 workitem_revision——跨机最危险的失败不是找不到,是找到了但是旧的"
canon: work-context-sync
adrs: ["0096", "0095", "0086", "0085", "0081"]
last_reconciled: "2026-08-06"
---

# 过程文件跨机同步

> **本章 = 「一件活的过程文件住哪、怎么跨机、怎么保证拿到的是新的」的单一真相源。**
> 为什么不在项目 repo 里 → [ADR 0096](../adr/0096-work-context-out-of-project-repo-git-bus-and-derived-index.md)。
> 仓与仓的关系 → [`repo-topology.md`](repo-topology.md)。生命周期 → [`context-plane.md`](context-plane.md)。

## 0. 一句话

**跨机最危险的失败不是「找不到」,是「找到了但是旧的」。**

手 B 拉到手 A 在 manifest 第 3 版推的 spec,而判据后来改到了第 7 版;B 照着旧的干完一整轮,
**没有任何东西会报错**。本章的全部结构都是为了让这件事响起来。

## 1. 住哪

```
<work 根>/
└── <user>/<project>/<wi_id>-<slug>/
    ├── context/
    │   ├── spec.md         要做什么 + 验收(不写怎么实现)
    │   ├── plan.md         怎么实现
    │   └── acceptance.md   做完的标准
    ├── reports/<role>/     评审 / 测试 / 交接报告   ← 唯一由溢出驱动的一格
    └── outputs/            跨 Task 仍需引用的角色产出
├── index.yaml              ★ 派生:有哪些单元、各自钉在第几版
└── .gitignore              ★ 派生:没推过的单元不进 git
```

**work 根按机器形态取值**,同一份实现靠 `OC_WORK_ROOT` 区分:

| 机器 | work 根 | 为什么 |
|---|---|---|
| `core-host` | `<hands-workspace>/.oc-work`(容器内 `/workspace/.oc-work`) | 手与脑是同机上的两个容器,那个卷**本来就是手 RW / 脑 RO**;容器内的家会被 `up.sh 重建 hermes-agent` 清空,而这是手侧唯一一份不可重建的真相 |
| `windows-dev` / `windows-vps` | `~/.oc/work`(默认值) | 原生跑、不在容器里,家本来就持久 |

> ⚠️ 一台机上只能有一个 work 根。核心机的宿主会话默认走 `~/.oc/work`,已 symlink 到
> `<hands-workspace>/.oc-work` —— 否则同机会出现两份分叉的 clone。

**`spec`/`plan`/`acceptance` 不是溢出**,是这件活自身的基本定义(要做什么/怎么做/什么算做完),
建 WorkItem 那一刻已是已知信息,由 manifest **生成**。只有 `reports/` 是撞到
`context-plane` §2.2 四条边界才产生的溢出。

## 2. `work://` —— 身份,且只有身份

```
work://<project>/<wi_id>-<slug>
```

MCP custom URI scheme(`context-plane` §5 明写这不是自造)。

**ref 是身份,位置是状态。** 本章最承重的一句:

| 装什么 | 字段 | 会变吗 |
|---|---|---|
| **身份** | `context.root_ref` | ❌ 恒定 |
| 产地 | `context.origin_hand_ref` | ❌ 建时定 |
| **谁本地有** | `context.locations[]` —— **复数** | ✅ |
| 推没推 / 钉第几版 | `context.shared_at` + `context.shared_revision`(**schema 强制成对**) | ✅ |

**为什么机器不能进 ref**:一个单元从「只在本地」变成「已推送」是最常发生的状态迁移;
地址里若编了机器,这次迁移就会**改变它的地址**,所有引用一起失效。

**机器不存第二份**:`hand://cc-core` → `machine://core-host` 查 `infra/core/hands.yaml` 推导。

`locations` 是复数 —— 这是 git-annex `whereis` 的教训:**单数就是单点失效**。

**向后兼容**:`root_ref` 同时接受 `work://` 与存量 `repo://`,106 件老 manifest 一件不迁。

## 3. git 就是总线,核心机只是一个 clone

```
每台机一个 work 根(= oc-work-bus 的 clone)
    │  push(跨机才推)
    ▼
oc-work-bus(私域;无密钥;每机独立 deploy key)
    │ clone
    ├─▶ core-host    (手 RW / 脑 RO,同一个目录)
    ├─▶ windows-dev
    └─▶ windows-vps  (可写 —— 它要交报告)
```

**没有任何机器伸手去另一台机器取东西**,大家只跟 remote 说话。这让
`cc-codex-collab-standard`「两机不互 SSH、不共享盘,只经 git 交接」**逐字成立**,
比「核心机当中转」更干净 —— 那个方案要求核心机能反向拉暴露机的文件。

核心机在这张图里**降为又一个 clone**,与其他手平级。它多的那一份能力(brain 只读挂载)
是为了 `context_state` / `harvest_summary` / `work://` Resource,不是为了中转。

## 4. 推送判据是算出来的

```
需要推  ⟺  execution_policy 涉及的 hand,跨了 >1 个 machine_ref
```

`preferred_hand_refs` / `allowed_hand_refs` 在 manifest 里,`hands.yaml` 给出每只手的机器 ——
**拆完图那一刻就算得出来,不是判断题**(与 `/do` 的上板判据同一种性质:先给判断、人能一句话推翻)。
实现 `workitem_service.sharing_required()`,结果进 `workitem_get` 的 `sharing`。

三态,**`None` 不许被压成 `False`**:

| 返回 | 含义 | 手该怎么做 |
|---|---|---|
| `False` | 全在同一台机 | **一个字节都不出本地**(绝大多数活是这档) |
| `True` | 跨了机 | push,并让大脑记 `shared_at` + `shared_revision` |
| `None` | hand 不在 infra 声明里,机器未知 | **如实说,不要猜** —— 猜"不用推"会让跨机那只手拿不到上下文 |

**同步粒度是 unit,不是文件。** 只推 `reports/` 不行:`spec/plan` 的生成块能从 manifest 重算,
但**人写的那几节**(用户故事、边界情况、关键取舍)推不出来;而跨机那只手多半没有
`oc-brain-bus` 的 clone(也不该有),连 manifest 都读不到。拆着推就破了
「Context 最小持久粒度 = Project × WorkItem」。

## 5. 索引:派生、不维护,且钉住 revision

两个派生物,**由同一个函数一起落盘**(`refresh_derived()`):

| 派生物 | 管什么 | 漂了会怎样 |
|---|---|---|
| `index.yaml` | bus 里**实际存在**哪些单元、各自钉在第几版 | 跨机找不到 / 找到幽灵条目 |
| `.gitignore` | **哪些单元能进 git** | **该留本地的被推上一个暴露机也能 clone 的仓** |

> 必须一起落盘:曾经 create 只刷索引不刷 `.gitignore`,于是一个刚建出来的本地单元
> **没有任何忽略规则**,一次 `git add -A` 就把它推了出去。两个派生物同源,就必须同时写。

### 5.1 三道检查

`create-workitem-context.py --check`:

1. **索引 in-sync** —— `index.yaml` == 从实际单元重新生成(生成 + 比对,`verification-plane` 第①档)
2. **生成块不漂** —— 单元内 `OC:GEN` 块 == 从 manifest 重新渲染(ADR 0095)
3. ★ **陈旧** —— `shared_revision < manifest.revision` ⇒ **总线上那份过期了**

第 3 道就是本章 §0 那句话的机器实现。输出分档,陈旧**单独一档**(它不是格式错,
是"你正在用旧上下文干活"):

```
ERROR …/spec.md: 生成块与 WorkItem manifest 漂移
STALE work://one-creator/wi_x-oauth: 总线上那份钉在第 3 版,WorkItem 已到第 7 版 —— 上下文过期
```

### 5.2 够不到 manifest 时的降级(必须明说,不许静默通过)

`hermes-home` 不进 git,**CI 上读不到 manifest**。索引的多数字段派生自 manifest,
此时全文比对必然假红。所以:

- **逐单元**判断(不是"整个 manifest 源在不在"):有单元够不到 manifest → 降级
- 降级后索引只做**成员比对**(磁盘单元 ↔ 索引条目一一对应,不漏、无幽灵)—— 这一条不依赖 manifest
- 生成块只做**形检**(GEN/END 配对、id 在闭集里)
- **打印 `NOTE …只做了形检`** —— 静默通过才是错的

### 5.3 重生成不清 STALE(刻意)

本地重跑 scaffolder 只清「生成块漂移」;**`STALE` 仍在,直到真的重推一次**。
语义正确:本地重生成 ≠ 总线上那份被更新了。

## 6. 写入纪律(照抄 `docs/handoff/`)

- **一条消息一个文件,推上去就不再改。** 改已推的文件 = 对方在 `git status` 里看不见,必漏读。
- **绝不改对方的文件。** 要更正就新写一条,开头点明更正哪一条。
- 冲突面天然很小:`context/` 目录下三份是**单写者**(spec→pm · plan→architect · acceptance→qa,
  frontmatter 的 `owner` 已声明),`reports/<role>/` 按角色分目录。**布局本身就是防冲突的。**

## 7. 已接受的代价

- **PR review 看不到 spec。** 缓解是关单收割摘要进 PR 描述 —— 但收割 ADR 0095 才刚接上输入源、
  **还没跑过一次真实关单**,所以这条目前是承诺不是事实。
- **手侧第一份不可重建的真相。** 此前手侧全是可弃物化产物(`.oc/project.json` 自己写着
  "丢了重跑 `apply.py`")。**不跨机的单元只存在于一台机上**,那台机没了就没了。
- **暴露机获得对 bus 的 push 权。** 对价是 `repo-topology.md` §4 那三条(仓内无密钥 / 独立仓 /
  每机独立 deploy key)。
- spec 里引用的代码路径与代码分家后会漂(同 repo 时至少能被同一个 PR 改到)。

## 关键不变量

- **`root_ref` 是身份、恒定**;机器/手不进 ref,位置由 `locations`/`shared_at` 承载。
- **`shared_at` 与 `shared_revision` 必须成对** —— 缺后者,陈旧就算不出来且不会报错。
- **不跨机一个字节都不出本地**;判据算出来,`None` 不许压成 `False`。
- **同步粒度是 unit**,不是文件。
- **索引与 `.gitignore` 是派生物**,一起生成、一起校验;手改即漂移。
- **够不到 manifest 就降级并明说**,绝不静默通过。
- **bus 内永不放密钥。**

---
*维护:同步机制有新取舍就**就地更新本章 + 刷 `last_reconciled`**。*
