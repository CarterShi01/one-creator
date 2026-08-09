---
doc: design
title: "存储拓扑 — 四个 git 仓 + 一处无备份的运行态 · 五种关系 · 分仓判据是分发面 × 敏感度"
status: current
summary: "OC 的存储面共四处:三个 git 仓(one-creator 本体 · oc-brain-bus 大脑之家备份 · oc-notebook-bus 个人知识库;oc-work-bus 已随 ADR 0098 退役)+ 一处【完全无备份】的脑侧运行态(kanban 129 个板库 1231 张卡、state.db、sessions);oc-cockpit 是 cockpit/ 的 subtree 投影不是独立真相源;分仓唯一判据是『最广的分发面与最敏感的内容不能同仓』"
canon: repo-topology
adrs: ["0098", "0096", "0072", "0082", "0049"]
last_reconciled: "2026-08-08"
---

# 存储拓扑

> **本章 = 「OC 的数据存在哪几处、各装什么、谁能 clone、坏了怎么恢复」的单一真相源。**
> 每个仓内部怎么组织,看它自己的章节:`brain-home.md`(hermes-home)·
> `cockpit-layout.md`(cockpit)。

## 0. 一句话

**分仓不是洁癖,是分发面。**

> **最广的分发面**(每台执行机都要 clone)与**最敏感的内容**(创始人全量记忆)**不能同仓。**

这一条把下面所有边界都推出来了 —— 不是先有几个仓再找理由,是这条判据逼出了它们。

## 1. 五处存储

⚠️ **五处里只有四处有 git。第五处一个字节的备份都没有** —— 先看 §1.2,那是本章最要紧的一节。

### 1.1 四个 git 仓

| 仓 | 关系 | 物理位置 | 装什么 | 谁 clone |
|---|---|---|---|---|
| **`one-creator`** | **本体** | 本仓 | 声明层(`team/` `project/` `goal/` `infra/` `context/` `workitem/`)· 代码 · `docs/{design,adr,product,research}` | 所有开发机;`windows-vps` **只读** |
| **`oc-brain-bus`** | **备份**(单向上行) | `hermes-home/`(本仓 gitignored,自带 git) | `memories/` · **`memory/`(中心 Memory 空间,ADR 0098 新增)** · `profiles/*/SOUL.md` · `cron/` · **WorkItem manifest** | **只有核心机** |
| **`oc-notebook-bus`** | **双向同步** | `notebook/`(本仓 gitignored,自带 git) | 个人知识库(纯 md) | 核心机 + Mac(Obsidian) |
| ~~`oc-work-bus`~~ | ⛔ **已退役(ADR 0098)** | — | 过程文件已并入中心 Memory 空间,随 `oc-brain-bus` 备份 | — |

> **`oc-cockpit` 不在此表** —— 它是 `cockpit/` 的 **subtree split 投影**(§2.1),
> 派生物、不是独立真相源,丢了重跑 `tools/publish-cockpit.sh` 即可。
>
> ⚠️ **创始人 2026-08-06 裁定:只停「不再 publish」这一档,其余一律不动。**
> 已执行 —— `tools/publish-cockpit.sh` 加了 fail-closed 闸(§2.1.1)。
> **`oc-cockpit` 远端仓、`cockpit/` 255 个文件、`cockpit-validate` 闸、
> `oc-brain-mcp-cockpit-bot` 容器、34 篇 ADR 全部照旧。**
> 本章仍按"仍在役"描述它们的现状 —— 文档写在事实前面,下一个人就会照着一个
> 不存在的状态推理。

### 1.2 ★ 第五处:脑侧运行态 —— **完全无备份**

`hermes-home/` 的 `.gitignore` 是 deny-by-default 白名单,下面这些**刻意不进 `oc-brain-bus`**:

| 内容 | 量(2026-08-06 实测) | 丢了会怎样 |
|---|---|---|
| **`kanban/`** —— 129 个板库 · **1231 张卡** · 411 条 run | **33 MB** | ★ **全部执行图、卡正文、评论、DAG 依赖边归零** |
| `state.db` | 25 MB | 大脑运行态 |
| `sessions/` | 2.1 MB | 会话历史 |
| `logs/` | 72 MB | 可弃 |
| `.env` · `gh/hosts.yml` | — | **刻意不备份**(是密钥,备份即泄漏),正确 |

**最要命的不对称:WorkItem manifest(106 件)有备份,它们的执行图一张都没有。**
盘挂了之后能恢复出「有哪 106 件活」,但 1231 张卡连同全部正文与运行历史消失 ——
**业务层活着、执行层归零**,而两边本来是靠 `runtime.root_card_ref` 一一对应的。

`brain-home.md` 把这记成「已知取舍」,但那句话写下时没有这个数字。
**这是本章唯一一处已知、未缓解的数据丢失风险**,处置见 `docs/TODO.md`。

## 2. 五种关系,别混

**关系决定了「哪边是真相、坏了怎么恢复」,比"装什么"更要紧。**

### 2.1 投影(`oc-cockpit`)—— 它不是真相源

`cockpit/` 在本仓里是**源**;`oc-cockpit` 是 `git subtree split --prefix=cockpit` 的产出,
经 `tools/publish-cockpit.sh` 单向推出去。所以:

- **改动一律改 `cockpit/`**,不改 `oc-cockpit`。往投影里直接提交 = 下次 split 覆盖掉。
- 出境是**构造式白名单**:split 的产出树**在构造上**只可能含 `cockpit/` 下的内容 ——
  这是主防线,脚本里的模式扫描只是纵深(方向不能反,见 `verification-plane.md` §7)。
- 恢复:重跑 split,零手工。

#### 2.1.1 退役进度:只走了第一档

| 项 | 状态 | 说明 |
|---|---|---|
| **`tools/publish-cockpit.sh`** | ✅ **已停用** | 脚本内 fail-closed 闸;`OC_COCKPIT_PUBLISH_ACK=1` 可显式恢复 |
| `oc-cockpit` 远端仓 | ⏸ 不动 | 保留,不归档 |
| `cockpit/`(255 文件) | ⏸ 不动 | 仍在本仓,仍被 `cockpit-validate` 守 |
| `oc-brain-mcp-cockpit-bot` 容器 | ⏸ 不动 | 照跑 |
| 公网 Gateway / 北京机 | ⏸ 不动 | 见 `system-topology.md` |
| 34 篇引用它的 ADR | ⏸ 不动 | append-only,不加 banner(没有实质变化可记) |
| `PANEL_SURFACE` / `BOT_*` 面 | ⏸ 不动 | 收窄会改 `selftest_persona` 的相等断言 |

**为什么只走第一档**:34 篇 ADR 加一道 CI 闸说明它曾经承重,**承重件退役要留观察期**。
先停最可逆的那一步,观察确认真的无人使用,再决定要不要动容器与代码。

**这一步基本是把既成事实固化**:本脚本自 2026-08-04 起就不是上线必经路径
(日常发布改走 `tools/release-cockpit.sh` rsync 到北京机),而最后一次 publish 是 08-03 ——
自它变成 legacy 之后一次都没跑过。

**为什么闸在脚本里而不是一句注释**:注释挡不住手滑。这是**唯一的控制点** ——
`cockpit-origin` remote 刻意保留(要恢复时不用重配),控制权全在这道闸上,
一个开关而不是两个。

### 2.2 备份(`oc-brain-bus`)—— 单向上行,白名单制

`hermes-home/` 的 git 是 **cron 自动 commit + push**,没人从它 pull 回来(换机恢复除外)。
`.gitignore` 是 **deny-by-default**(顶层 `/*`,逐条 `!` 放行)—— 加内容要显式放行,
**漏放行只会少备份(fail-closed),不会泄密**。方向对。

⚠️ 正因为它是**单向备份**,它**不能当总线**:总线要多方 pull、高频小写,混进来会让
`git log memories/` 被中转噪音淹没,备份历史失去可读性。

### 2.3 双向同步(`oc-notebook-bus`)

人在 Mac 用 Obsidian 写、核心机上手也读写,两边都推。冲突靠"一人一库"回避,不是靠机制。

### 2.4 总线(`oc-work-bus`)—— ⛔ 已退役(ADR 0098)

> Memory 中心化之后位置是常量,"多方读写的过程文件总线"这个角色不再存在。
> 过程文件现在住中心 Memory 空间,随 `oc-brain-bus` 一起备份。以下保留决策语境。

#### (历史)多方读写,唯一一个

机制见 [`memory-plane.md`](memory-plane.md)(⛔ 本节所述总线已随 ADR 0098 退役)。这里只记历史位置:
**它是唯一一个被"每台机器"clone、且"每台机器"都能写的仓**,所以它的安全约束最严(§4)。

### 2.5 无备份(脑侧运行态)—— 它没有"关系",因为它不出这台机

§1.2 那一处**没有远端、没有第二份**。密钥那部分不备份是对的;
**`kanban/` 那 33 MB 不备份不是取舍,是欠账** —— 取舍要有理由,而当前的理由
(「二进制、不是项目 repo 里的可读线」)只解释了**为什么不进 git**,
没有解释**为什么可以完全没有备份**。这两件事被混成了一件。

## 3. 为什么不能更少

三条硬边界,每条排除一种合并:

| 想合并 | 为什么不行 |
|---|---|
| work → brain | **分发面 vs 敏感度。** work 要被每台手机器 clone(含暴露机 `windows-vps`);brain 装着用户画像与全部跨项目记忆。合并 = 给暴露机一份创始人全量记忆,直接推翻"那台机被攻陷也炸不了"的前提 |
| work → brain(第二条) | **备份 vs 传输。** §2.2 |
| work → one-creator | **通用格式 vs OC 专有。** `docs/design`/`docs/adr` 不用 OC 的人也能读;而 `<wi_id>-<slug>/` **文件名本身就是 OC 的 id**,焊进项目 repo = 项目依赖 OC 存在,违反"不锁死" |
| cockpit → one-creator | **出境面。** 公网机只该拿到座舱源码;整仓过去 = 私域脑一起出境(ADR 0082 reach tiering) |

## 4. 凭证与出境纪律

| 仓 | 认证 | 硬约束 |
|---|---|---|
| `one-creator` | SSH key | `windows-vps` **不给 push 权** —— 暴露机被攻陷炸不了 repo |
| `oc-cockpit` | SSH key | **已停止 publish**(§2.1.1);仓保留,只接受 subtree split 的产出,不手工提交 |
| `oc-brain-bus` | fine-grained PAT(`hermes-home/.git/config`) | ⚠️ **明文在磁盘上**;profile 是状态隔离**不是文件系统沙箱**,任何一只手都读得到。建议换 credential helper 或 SSH key |
| `oc-notebook-bus` | SSH key | |
| `oc-work-bus` | **每台机一把独立 repo 级 deploy key** | 严禁账号级 SSH key(`cockpit/PLAN.md` 既有纪律);**仓内永不放密钥/凭证/`.env`** |

## 5. 2026-08-06 改名对照

创始人在 GitHub 网页改名,本仓引用同批扫过。**旧 URL 自动重定向,运维零中断** ——
但正因为重定向让陈旧引用继续能用,才必须一次扫干净,否则它们永远不会被发现。

| 旧名 | 新名 | 为什么 |
|---|---|---|
| `one-creator-notebook` | **`oc-brain-bus`** | 旧名说"笔记本",实际装的是**大脑之家**,而笔记本在另一个仓 —— 错名 |
| `notebook-manager` | **`oc-notebook-bus`** | 与**同名的项目 slug 和角色**撞名;仓与角色不该共用一个词 |
| `oc-cockpit-bus` | **`oc-work-bus`** | 用途整个换了:座舱双向总线 2026-07-26 退役(ADR 0072 §7),改作过程文件总线(ADR 0096) |

`oc-*-bus` 三个仓构成一致的命名族:`bus` = 跨边界同步的介质,前缀标明搬的是什么。
`one-creator` 是本体、`oc-cockpit` 是投影,都不带 `bus`。

### 没改的(别顺手一起改)

- **项目 slug `notebook-manager`**(`project/core/notebook-manager.yaml`)—— 是项目,不是仓。
- **roster 里的角色**(`notebook-gardener` / `notebook-synthesizer` / …)。
- **`docs/adr/` 正文** —— append-only 决策档案,记的是**当时**的名字。用途实质变化的
  0063 / 0064 加历史 banner;顺带提到旧名的(0024)不动,由本章承担对照。
- **`e2e/report/` 的历史 transcript** —— 当时真实发生过的记录,同 ADR 正文。

## 6. 换机恢复

```bash
git clone git@github.com:CarterShi01/one-creator.git
git clone git@github.com:CarterShi01/oc-brain-bus.git      hermes-home
git clone git@github.com:CarterShi01/oc-notebook-bus.git   notebook
git clone git@github.com:CarterShi01/oc-work-bus.git       ../oc-hands-workspace/.oc-work
# oc-cockpit 不用 clone —— 它是投影,由 tools/publish-cockpit.sh 重新推出
```

各仓的 `.gitignore` 是白名单或生成物,clone 下来即正确形态,不需额外配置。

## 关键不变量

- **分仓判据只有一条**:最广的分发面与最敏感的内容不能同仓。新增仓必须先过这条。
- **投影不是真相源** —— 改 `cockpit/`,不改 `oc-cockpit`;出境走构造式白名单。
- **不再 publish 到 `oc-cockpit`**(2026-08-06);要发必须显式 `OC_COCKPIT_PUBLISH_ACK=1`。
- **备份是单向上行、deny-by-default**;它不兼任总线。
- **`oc-work-bus` 内永不放密钥** —— 它会被暴露机 clone,也会被暴露机写。
- **每台机一把 repo 级 deploy key**,不用账号级 key。
- **`kanban/` 无备份是欠账不是取舍** —— 「不进 git」与「完全没有备份」是两件事,别再混。

---
*维护:仓的增减或关系变化就**就地更新本章 + 刷 `last_reconciled`**;别在别处再讲一遍。*
