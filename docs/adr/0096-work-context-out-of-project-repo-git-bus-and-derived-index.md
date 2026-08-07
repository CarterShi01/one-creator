---
id: "0096"
title: "过程文件迁出项目 repo —— `work://` 手侧之家 · git 即总线 · 跨机推送判据可算 · 索引派生并钉住 manifest revision"
status: accepted
date: 2026-08-06
deciders: [founder, architect]
tags: [architecture, context, workitem, distribution, cross-machine, storage, index]
decision: "把 WorkItem 的**过程文件**从项目 repo 的 `docs/work/` 迁到**手侧** `~/.oc/work/<user>/<project>/<wi_id>-<slug>/`,并按下面六条落地。① **新 scheme `work://<project>/<wi_id>-<slug>`**(MCP custom URI scheme,context-plane §5 明确允许);`context.root_ref` 同时接受 `work://` 与存量 `repo://`,106 件存量零迁移。② **ref 是身份,位置是状态**:机器/手标识**不进 ref**(推送会改变位置但绝不能改变身份),改由 `context.origin_hand_ref`(产地)+ `context.locations[]`(**复数** —— 哪些手本地有)+ `context.shared_at`(推没推)承载;`machine://` 由 `hand://` 查 `infra/core/hands.yaml` 推导,不重复存。③ **git 就是总线,不是核心机中转**:没有任何机器伸手去另一台机器取东西,大家只跟 remote 说话;核心机降为『又一个 clone』,与其他手平级。总线复用已退役的 `oc-cockpit-bus`,改名 `oc-work-bus`。④ **推送判据是算出来的,不是判断题**:`execution_policy` 涉及的 hand 跨 >1 个 `machine_ref` ⟺ 必须推;不跨机则**一个字节都不出本地**。⑤ **同步粒度是 unit,不是文件** —— 只推 report 会让接收方拿到一份引用着自己读不到的 spec 的报告。⑥ **索引派生、不维护**:`oc-work-bus/index.yaml` 由 bus 里实际存在的 unit 生成,每条**钉住推送当时的 `workitem_revision`**;`--check` 同时守生成漂移与**陈旧**(index 的 revision < manifest 现值 = 那份上下文过期了)。"
why: "① 归属自相矛盾:CLAUDE.md 用户维度那条判据把 WorkItem 明确点名为**运行期、归人**(『声明期的不分区,运行期的归人』),而 WorkItem manifest 已经按用户切(`hermes-home/users/<user>/`)、它的**正文却躺在不按用户切的项目 repo 里**。同一件活元数据切、正文不切,多用户一开就是串台。② 不锁死:`docs/work/wi_<32hex>-slug/` 的**文件名本身就是 OC 的 id**,把它焊进项目 repo = 项目 repo 依赖 OC 存在;而 `docs/design`/`docs/adr` 是通用格式,换掉 OC 照样能读。③ 生命周期不匹配:tier-1 单期产物关单即退役,context-plane 明写『`docs/work/` 空是设计稳态』——一个设计上就该空的目录不该常驻项目 repo 并进每个 PR 的 diff。④ 现在是最便宜的时刻:`docs/work/` 当前**只有一个 README**,迁移成本为零;每积一件活成本就涨一点。⑤ 为什么不放 `hermes-home`/`one-creator-notebook`:那个仓装着 `memories/`(77 份:用户画像、跨项目约定)与所有项目记忆,当总线就意味着**每台手机器都要 clone 它**,包括 `windows-vps` 那台暴露执行机 —— 而它之所以对 `one-creator` 只读,正是为了『被攻陷也炸不了』。最广的分发面与最敏感的内容不能同仓。另外 hermes-home 的 git 是**单向自动备份**,把高频小写的中转混进去会让备份历史被噪音淹没。⑥ 为什么机器标识不能进 ref:一个 unit 从『只在本地』变成『已推送』是最常发生的状态迁移,若地址里编了机器,这次迁移会让所有引用失效。git-annex 解同一问题的教训是『whereis 是复数 + 内容可验 + 有 fsck』,不是『记一个机器加路径』。⑦ 为什么索引必须钉 revision:跨机最危险的失败不是『找不到』,是**找到了但是旧的** —— 手 B 拉到手 A 在 manifest 第 5 版时推的 spec,而 manifest 已经到第 9 版(判据改过了),B 照着旧 spec 干完一整轮,而**没有任何东西会报错**。这正是 verification-plane §1 那类『不产生任何信号的失效』,只能被结构消灭。"
design_refs: ["memory-plane", "storage-plane", "repo-topology", "context-plane", "workitem-execution", "cross-domain-data-plane"]
project: "one-creator"
superseded_by: null
depends_on: ["0081", "0085", "0086", "0095"]
related_to: ["0004", "0049", "0062", "0063", "0064", "0069", "0072", "0078", "0091"]
kanban: ""
---


# 0096. 过程文件迁出项目 repo:`work://` · git 即总线 · 索引派生

> ⚠️ **追记(2026-08-07,ADR 0098):本篇的【跨机那半】已退役,【身份那半】仍成立。**
>
> | 半 | 状态 |
> |---|---|
> | **身份**:`work://` 是身份且恒定;机器与手一律不进 ref | ✅ **仍然成立**,0098 显式保留 |
> | **位置是状态**:`locations[]` · `shared_at`/`shared_revision` · `origin_hand_ref` · `sharing_required()` · `staleness()` · `index.yaml`/`.gitignore` · `oc-work-bus` | ❌ **全部删除** |
>
> 理由一句话:**Memory 中心化之后位置是常量**,而上面那套存在的唯一理由是"位置是变量"。
> 故 frontmatter **不标 `status: superseded`** —— 整篇作废与半篇退役不是一回事,
> 标死会让仍然成立的那半也一起失效。
>
> `design_refs` 里的 `work-context-sync` 已换成 `memory-plane`/`storage-plane`:
> 那一章随本次退役删除(历史在 git),现状真相源换了地方。**改的是指针,不是决策。**

> **一句话(Y-statement)**:在「WorkItem 正文躺在项目 repo,而它按自己的规矩是运行期、该归人;
> 且跨机手协作没有数据面」的 context 下,面对「过程文件该住哪、跨机怎么找准上下文」,
> 我们决定**把它迁到手侧 `~/.oc/work/`,用 `work://` 寻址、git 当总线、推送判据从声明算出来、
> 索引派生并钉住 manifest revision**;放弃「机器标识编进 ref」与「复用 one-creator-notebook 当总线」,
> 以达成跨机可找准且陈旧可被发现,接受多一个 git 仓与 PR review 里看不到 spec。

---

## 1. 迁什么、迁到哪

```
项目 repo docs/work/<wi>-<slug>/     ← 迁出(现在只有一个 README,零成本)
        │
        ▼
手侧 ~/.oc/work/<user>/<project>/<wi_id>-<slug>/
        context/{spec,plan,acceptance}.md
        reports/<role>/…
        outputs/
```

**地址按 owner → project → workitem;产地(哪只手/哪台机)记在文件与 manifest 里,不进路径。**
理由:最常见的查询是「给我 `wi_xxx` 的全部东西」,不是「给我某台机上的东西」;而且手换机器时
路径不该失效 —— `hands.yaml` 改一行就表达了同一件事。

**留在项目 repo 的**:`docs/{design,adr,product,research,runbook}` —— 判据是
**「没有 OC 的人还需不需要它」**。一个接手 repo 的陌生人需要 design/adr;
不需要一个以 `wi_<32hex>` 寻址的工作副本。

## 2. `work://` —— 身份,且只有身份

```
work://<project>/<wi_id>-<slug>
```

MCP **custom URI scheme**,context-plane §5 明确写着这不是自造。现有 12 个 scheme 里没有 `work`。

**ref 是身份,位置是状态。** 这条是本 ADR 最承重的一句:

| 装什么 | 字段 | 会变吗 |
|---|---|---|
| **身份** | `context.root_ref` | ❌ 恒定 |
| 产地 | `context.origin_hand_ref` | ❌ 建的时候定 |
| **谁本地有** | `context.locations[]` —— **复数** | ✅ |
| 推没推 | `context.shared_at` | ✅ |

**机器不重复存**:`hand://cc-core` → `machine://core-host` 由 `infra/core/hands.yaml` 推导。
存两份就会漂,而漂了没人会发现(第一不变量:同一份真相不许人手抄第二遍)。

**为什么机器不能进 ref**:一个 unit 从「只在本地」变成「已推送」是最常发生的状态迁移。
地址里若编了机器,这次迁移就会**改变它的地址**,所有引用它的地方一起失效。

**向后兼容**:`context.root_ref` 同时接受 `work://` 与 `repo://`。106 件存量一件都不动 ——
它们的 `repo://one-creator/docs/work/…` 仍然合法。

## 3. git 就是总线,核心机只是一个 clone

```
每台机一个 work 根(= 本仓 clone)
  core-host: <hands-workspace>/.oc-work · windows-*: ~/.oc/work
    │  push
    ▼
oc-work-bus(私有)
    │ clone
    ├─▶ core-host    (手与脑同机:同一个目录,手 RW / 脑 RO,复用既有 /workspace 卷)
    ├─▶ windows-dev
    └─▶ windows-vps
```

**没有任何机器伸手去另一台机器取东西** —— 大家只跟 remote 说话。这让
`cc-codex-collab-standard`「两机不互 SSH、不共享盘,只经 git 交接」**逐字成立**,
比「核心机当中转」更干净(那个方案要求核心机能反向拉暴露机的文件)。

**总线复用 `oc-cockpit-bus`,改名 `oc-work-bus`。** 那个仓已于 2026-07-26 完全退役
(ADR 0072 §7;`infra/core/components.yaml` 里记着它的 doctor「永远是红的」)。
改名而不是沿用旧名,是因为**错名是他们判过的反模式**(`direction` 字段就是因为
「是持久度的错名」被删的);GitHub 改名自动重定向,运维零中断,但**陈旧引用必须同批扫掉** ——
重定向让它们继续能用,正是最坏的情况。

### 3.1 暴露机的三条配套约束(必须同时成立)

`windows-vps` 是**暴露执行机**,它要交报告就得对 bus 有 **push** 权 —— 而它对 `one-creator`
是刻意只读的。所以:

1. **bus 里永远不放密钥/凭证**(它会被暴露机 clone,也会被暴露机写);
2. bus 是**独立仓** —— 暴露机被攻陷炸不到 `one-creator` 与 `one-creator-notebook`;
3. **每台机一把独立 repo 级 deploy key**,严禁账号级 SSH key(`cockpit/PLAN.md` 既有纪律)。

## 4. 推送判据是算出来的

```
需要推  ⟺  execution_policy 涉及的 hand,跨了 >1 个 machine_ref
```

`preferred_hand_refs` / `allowed_hand_refs` 已在 manifest 里,`hands.yaml` 给出每只手的
`machine_ref` —— **拆完图那一刻就算得出来,不是判断题**(与 `/do` 的上板判据同一种性质:
先给判断、人能一句话推翻)。

**不跨机 = 一个字节都不出本地。** 这让绝大多数活零同步成本 —— 现役四只手里
`hermes-core` 与 `cc-core` 同在 `core-host`。

**同步粒度是 unit,不是文件。** 只推 `reports/` 不行:`spec/plan` 的生成块能从 manifest 重算,
但**人写的那几节**(用户故事、边界情况、关键取舍)推不出来;而跨机那只手多半没有
`one-creator-notebook` 的 clone(也不该有),连 manifest 都读不到。拆着推就破了
「Context 最小持久粒度 = Project × WorkItem」这条不变量。

## 5. 索引:派生、不维护,且钉住 revision

**跨机最危险的失败不是「找不到」,是「找到了但是旧的」。** 手 B 拉到手 A 在 manifest 第 5 版时
推的 spec,而 manifest 已经到第 9 版(判据改过);B 照着旧 spec 干完一整轮,
**没有任何东西会报错**。

所以索引有两层,各管一件事:

| 层 | 位置 | 是什么 | 谁是真相 |
|---|---|---|---|
| **归属** | manifest `context.locations[]` / `shared_at` | 哪些手有它、推没推 | 核心机 manifest |
| **可发现** | `oc-work-bus/index.yaml` | bus 里**实际存在**哪些 unit,各自钉在哪一版 | **派生**自 bus 里的 unit |

`index.yaml` 每条:

```yaml
- ref: work://one-creator/wi_x-slug
  workitem_ref: workitem://one-creator/wi_x
  workitem_revision: 7          # ★ 推送当时 manifest 的版本
  title: "…"
  pushed_by: hand://cc-core
  pushed_at: 2026-08-06T…Z
  docs: [context/spec.md, context/plan.md, reports/qa/report-qa.md]
```

**三道检查(`--check`)**:

1. **索引 in-sync** —— `index.yaml` 必须等于从 bus 里实际 unit 重新生成的结果(生成 + 比对,验证面第①档);
2. **生成块不漂** —— unit 内 `OC:GEN` 块 == 从 manifest 重新渲染(ADR 0095 已建);
3. ★ **陈旧** —— `index.workitem_revision` < manifest 现值 ⇒ **那份上下文过期了,响亮报出来**。
   够不到 manifest 时降级为前两道,并**明说降级**(`hermes-home` 不进 git,CI 上读不到 manifest 属正常)。

第 3 道就是这一节存在的全部理由。没有它,跨机协作是在**沉默地**用旧上下文干活。

## 6. 后果

**好**

- 归属一致:manifest 与正文都按 owner 切,多用户不串台。
- 不锁死:项目 repo 里不再有以 OC id 寻址的目录。
- 跨机手协作**第一次有了数据面**(控制面 `work_next` pull runner 早就有了)。
- 陈旧上下文从**沉默**变成**响亮**。
- 顺手清掉一个「永远是红的」假红指标(`oc-cockpit-bus` 的 doctor)。

**坏 / 代价**

- **PR review 看不到 spec** —— 真损失。缓解:关单收割摘要进 PR 描述;但收割 ADR 0095 才刚接上
  输入源、**还没跑过一次真实关单**,所以这条缓解目前是承诺不是事实。
- 多一个 git 仓(第四个)。理由是分发面:最广的分发与最敏感的内容不能同仓 —— 这是被
  blast radius 逼出来的,不是偏好。
- 暴露机获得对 bus 的 push 权(§3.1 三条约束是它的对价)。
- `~/.oc/work/` 是**手侧第一份原生真相** —— 此前手侧全是可弃物化产物(`.oc/project.json` 自己写着
  「丢了重跑 `apply.py`」)。手侧从此有了不可重建的东西,备份责任随之而来:
  **不跨机的 unit 只存在于一台机上**,那台机没了就没了。这是明知的接受,不是遗漏。
- spec 里引用的代码路径与代码分家后会漂(同 repo 时至少能被同一个 PR 改到)。

**后续动作**

- ✅ **已完成(2026-08-06)**:创始人在网页改名 `oc-cockpit-bus` → `oc-work-bus`;14 处陈旧引用
  同批扫掉;ADR 0063 / 0064 正文 append-only,只加历史 banner;bus 仓已重置为单分支单提交
  (旧 master/brain/bundles/cockpit 归档在 `archive/*-2026-07-26` 五个 tag)。
  同日另两个仓一并改名:`one-creator-notebook` → `oc-brain-bus`、
  `notebook-manager`(仓)→ `oc-notebook-bus`。对照表见 [`../repo-map.md`](../repo-map.md)。
- **work 根必须是宿主持久目录,不是容器内的 `~/.oc/work`(2026-08-06 同日更正)。**
  `cc-core` 跑在 `hermes-agent` **容器内**,而 `hands.yaml` 的 recovery 明写它会被
  `infra/infra-ops/up.sh` **重建** —— 容器内的家会随之清空。把「手侧唯一一份不可重建的真相」
  放在那里是**数据丢失**,不只是可见性问题。
  **落点 = 既有 `/workspace` 卷下的 `.oc-work/`**(宿主 `oc-hands-workspace/.oc-work`):
  那个卷对手已是 RW、对脑已是 `:ro`,**权限对、宿主持久、零新增卷** ——
  compose 只多两行 `OC_WORK_ROOT=/workspace/.oc-work`。
  ⚠️ 不要另挂 `~/.oc`:它还装着 runner,而 `~/.claude` 装着 `.credentials.json`,都不该进大脑。
  **默认值 `~/.oc/work` 保留给原生手**(`codex-windows-dev` / `codex-windows-vps` 不跑容器,
  那里的家本来就持久)—— 同一份实现,两种拓扑靠 `OC_WORK_ROOT` 区分。
- **待创始人执行**:`git clone git@github.com:CarterShi01/oc-work-bus.git ../../oc-hands-workspace/.oc-work`,
  再 `infra/infra-ops/up.sh` 让两行 `OC_WORK_ROOT` env 生效。
- 关单收割跑通一次真实关单后,把「收割摘要进 PR 描述」从承诺变成流程。

> 注:这是**决策档案**,不是现状参考。系统**现在**怎么样看 `docs/design/`。
