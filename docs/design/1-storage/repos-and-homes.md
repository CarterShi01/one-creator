---
doc: design
title: "四种落点 — 声明仓、数据仓、Provider 家目录、手侧缓存"
status: current
canon_ref: storage
summary: "同一个项目的东西散落在四个物理落点，分法不是随意的：按分发面、敏感度、写入模型与恢复故障域切。只有前两个是真相，后两个随时可丢。"
last_reconciled: "2026-08-17"
---

# 四种落点

## 它解决什么问题

"这个项目的东西在哪"没有单一答案，而且**不该有**。人写的声明、机器写的运行数据、
外部 provider 的私有状态、某台机器上的临时缓存——四者的变化速度、敏感度和恢复方式都不同。
硬塞进一个仓，就会同时得到最差的组合：改一行配置产生一堆噪声提交，而真正要备份的数据
反倒因为混着密钥不敢往外推。

## 四个落点

| 落点 | 谁写 | 是真相吗 | 恢复 |
|---|---|---|---|
| **声明仓** `one-creator/` | 人 | 是（声明的真相） | 普通 git 远端 |
| **数据仓** `OC_STORAGE_ROOT` | 机器 | 是（运行的真相） | 见 [`storage.md`](storage.md) |
| **Provider 家目录** `providers/<名>/home` | provider 自己 | 是（provider 私有） | 由 provider 定 |
| **手侧缓存** 各机器上的 `.oc/` | 机器 | **否，随时可丢** | 不恢复，重新物化 |

分法的判据是四条，任何一条不同就该分开：**谁写它** · **它出不出私域** ·
**写入模型是不是并发** · **它坏了会连累谁**。

## 声明仓：人写的慢变真相

`oc_app/domains/project/declaration_data/core/*.yaml`、[Team](../glossary.md#team) profile 类、[Goal](../glossary.md#goal) 的 Object DB 这些
——项目、角色、领域配额的声明。加上产品与设计文档，加上把这些编译成可用形态的代码。

它是普通的开源风格 git 仓：一个人改一行、提一次、可以 review。
**它不装任何运行数据**，所以可以放心地公开或分享。

## 数据仓：机器写的运行真相

`OC_STORAGE_ROOT` 指向的那棵树，29 个登记位，结构见 [`storage.md`](storage.md)。
里面是 [WorkItem](../glossary.md#workitem)、记忆正文、卡片、台账、租约。

**它和声明仓分开的核心理由是写入模型**：多个进程并发写，提交由机器生成，一天可能几百次；
混进声明仓会让人的提交历史彻底不可读。

它的 git 远端是**单向推送**的——只往外推做异地备份，不接受从远端改回来。

## Provider 家目录：不理解，但保管

[Provider](../glossary.md#provider)（当前是 Hermes）有自己的原生家目录：它的配置、
定时任务、会话延续、私有记忆。

**OC 拥有这个目录的位置和生命周期，但不拥有里面的结构**（`storage/provider_home.py:1`）。
搬迁时逐字节保留文件、目录与符号链接，不解释内容。

有意思的是它的排除清单（`storage/provider_home.py:26`）：搬迁时会在顶层**排除掉**
一批目录——那些是 OC 自己的权威（项目、记忆、台账、资源），它们的家在数据仓。
**这条排除是防止 OC 的真相顺着 provider 搬迁悄悄回流出第二份副本。**

`secret_policy` 是 `exclude`：备份时整段跳过，因为 provider 的私有目录里几乎一定有凭证。

## 手侧缓存：可丢是它的定义

每只[手](../glossary.md#hand)在自己那台机器上有个 `.oc/` 目录，装的是从数据仓物化下来的
上下文和资源。

**它没有任何东西是原创的**——所有内容都能从数据仓重新生成，所以不备份、不同步、
出问题直接删掉重来；任何一次"从手侧缓存恢复"都说明有东西放错了地方。

这条边界的实际作用是：**允许手在任意机器上被随时创建和销毁**。
如果手侧存了独有的东西，换台机器工作就会丢东西，整个可替换性就没了。

## Notebook 是第五个，但它不归 OC 管

个人知识库住 `$OC_NOTEBOOK_DIR`，是一个独立的双向同步库。
OC 只通过 `oc_app/domains/notebook/controllers/role.py` 投递和读取，**不备份它、不管它住哪**——
见 [`../2-citizens/notebook.md`](../2-citizens/notebook.md)。它是人的东西，不是系统的。

实现锚点：`storage/api.py`、`storage/core/layout.yaml`、`storage/provider_home.py`。
