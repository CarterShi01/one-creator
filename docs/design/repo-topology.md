---
doc: design
title: "仓库拓扑 — 五个 git 仓 · 四种关系 · 分仓判据是分发面 × 敏感度"
status: current
summary: "OC 由五个 git 仓构成:one-creator(本体)· oc-cockpit(subtree 投影,单向下行)· oc-brain-bus(大脑之家备份)· oc-notebook-bus(个人知识库)· oc-work-bus(WorkItem 过程文件跨机总线);分仓的唯一判据是『最广的分发面与最敏感的内容不能同仓』,四种关系各有不同的写向与恢复方式"
canon: repo-topology
adrs: ["0096", "0072", "0082", "0049"]
last_reconciled: "2026-08-06"
---

# 仓库拓扑

> **本章 = 「OC 由哪几个 git 仓构成、各装什么、谁能 clone」的单一真相源。**
> 每个仓内部怎么组织,看它自己的章节:`brain-home.md`(hermes-home)·
> `cockpit-layout.md`(cockpit)· `work-context-sync.md`(work 总线)。

## 0. 一句话

**分仓不是洁癖,是分发面。**

> **最广的分发面**(每台执行机都要 clone)与**最敏感的内容**(创始人全量记忆)**不能同仓。**

这一条把下面所有边界都推出来了 —— 不是先有五个仓再找理由,是这条判据逼出了五个。

## 1. 五个仓

| 仓 | 关系 | 物理位置 | 装什么 | 谁 clone |
|---|---|---|---|---|
| **`one-creator`** | **本体** | 本仓 | 声明层(`team/` `project/` `goal/` `infra/` `context/` `workitem/`)· 代码 · `docs/{design,adr,product,research}` | 所有开发机;`windows-vps` **只读** |
| **`oc-cockpit`** | **投影**(派生,单向下行) | `cockpit/` 的 subtree split | 公网座舱应用源码 | 北京公网机 |
| **`oc-brain-bus`** | **备份**(单向上行) | `hermes-home/`(本仓 gitignored,自带 git) | `memories/` · `profiles/*/SOUL.md` · `cron/` · **WorkItem manifest** | **只有核心机** |
| **`oc-notebook-bus`** | **双向同步** | `notebook/`(本仓 gitignored,自带 git) | 个人知识库(纯 md) | 核心机 + Mac(Obsidian) |
| **`oc-work-bus`** | **总线**(多方读写) | 各机 work 根 | WorkItem 过程文件 + 派生索引 | **每台手机器**,含暴露的 `windows-vps` |

## 2. 四种关系,别混

**关系决定了「哪边是真相、坏了怎么恢复」,比"装什么"更要紧。**

### 2.1 投影(`oc-cockpit`)—— 它不是真相源

`cockpit/` 在本仓里是**源**;`oc-cockpit` 是 `git subtree split --prefix=cockpit` 的产出,
经 `tools/publish-cockpit.sh` 单向推出去。所以:

- **改动一律改 `cockpit/`**,不改 `oc-cockpit`。往投影里直接提交 = 下次 split 覆盖掉。
- 出境是**构造式白名单**:split 的产出树**在构造上**只可能含 `cockpit/` 下的内容 ——
  这是主防线,脚本里的模式扫描只是纵深(方向不能反,见 `verification-plane.md` §7)。
- 恢复:重跑 split,零手工。

### 2.2 备份(`oc-brain-bus`)—— 单向上行,白名单制

`hermes-home/` 的 git 是 **cron 自动 commit + push**,没人从它 pull 回来(换机恢复除外)。
`.gitignore` 是 **deny-by-default**(顶层 `/*`,逐条 `!` 放行)—— 加内容要显式放行,
**漏放行只会少备份(fail-closed),不会泄密**。方向对。

⚠️ 正因为它是**单向备份**,它**不能当总线**:总线要多方 pull、高频小写,混进来会让
`git log memories/` 被中转噪音淹没,备份历史失去可读性。

### 2.3 双向同步(`oc-notebook-bus`)

人在 Mac 用 Obsidian 写、核心机上手也读写,两边都推。冲突靠"一人一库"回避,不是靠机制。

### 2.4 总线(`oc-work-bus`)—— 多方读写,唯一一个

机制见 [`work-context-sync.md`](work-context-sync.md)。这里只记它在拓扑上的位置:
**它是唯一一个被"每台机器"clone、且"每台机器"都能写的仓**,所以它的安全约束最严(§4)。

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
| `oc-cockpit` | SSH key | 只接受 subtree split 的产出,不手工提交 |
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
- **备份是单向上行、deny-by-default**;它不兼任总线。
- **`oc-work-bus` 内永不放密钥** —— 它会被暴露机 clone,也会被暴露机写。
- **每台机一把 repo 级 deploy key**,不用账号级 key。

---
*维护:仓的增减或关系变化就**就地更新本章 + 刷 `last_reconciled`**;别在别处再讲一遍。*
