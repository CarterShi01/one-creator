---
doc: design
title: "external/ 顶层目录设计 — 按执行层功能角色分区,不按作者分区"
status: current
summary: "external/ 是『第三方·预构建/只配置』这个桶,内部按执行层功能角色切六个功能区(cli/mcp/router/gateway/connectors/notebook);分区判据是『跟谁同生共死』而非『谁写的』,所以自研薄 glue 也住功能区内;同一角色永远同一区、具体实现随时可换"
canon: external-layout
adrs: ["0044", "0060", "0024", "0016"]
last_reconciled: "2026-08-04"
---

# external/ 顶层目录设计

> **本章讲 `external/` 为什么存在、内部按什么切、边界在哪。**
> 各功能区怎么配、怎么起、组件一览 → `external/<区>/README.md`。
> 外部信息交互的角色语义 → [`info-interaction.md`](info-interaction.md)。

## 1. 它在哪根轴上

顶层目录按**形态**切(它怎么被消费),不按角色切(它是脑还是手):

| 桶 | 形态 | 谁的 |
|---|---|---|
| `vendor/` | 第三方 · **源码**(我们 build) | 第三方 |
| **`external/`** | 第三方 · **预构建 / 只配置**(不 build)+ 包裹它们的薄 glue | 第三方 |
| `infra/` | **我们写的**、让系统跑起来的代码 | 我们 |

`vendor/` 与 `external/` 在同一根轴上(第三方所有权与生命周期),`infra/` 在另一根轴上。
两者并存不是"不正交",是两根独立的轴各管各的事。真正要盯住的只有一条:
**同一件东西只能落在其中一个**。

选桶只问一句:**它是什么形态**(源码?预构建服务?),不问它是什么角色。
所以不会"来一个三方件就建一个一级目录" —— 同形态进同一个桶。

## 2. 六个功能区

`external/` 内部不是杂物间。每个子目录是**一类可替换的能力**:

| 区 | 角色 | 装了什么 |
|---|---|---|
| `cli/` | **手 · 命令行** | 手或大脑直接 `exec` 的 CLI:`cc/`(核心)· `gh/` · `codex/`(占位)· `video-render/` |
| `mcp/` | **手 · 工具端点** | 17 个 MCP 叶子:`playwright/` `lark/` `inbound/` `langbot/` `rsshub/` `douyin/` `xiaohongshu/` `wechat-mp/` `pay-cn/` `ads-cn/` `posthog/` `n8n/` `asr-tts/` `image-gen/` `mongolian/` `mt-zh-mn/` `dmz-proxy/` |
| `router/` | **推理路由** | `cli-proxy-api/`(计量 key,`:8317`)· `oauth-haiku-shim/`(订阅 OAuth,`:8788`) |
| `gateway/` | **工具枢纽** | `agentgateway/` —— 一个 Streamable HTTP `/mcp` 端点聚合 `mcp/` 的叶子 |
| `connectors/` | **感知连接器** | 角色槽位;当前实现物理落在 `mcp/{langbot,rsshub,inbound}` |
| `notebook/` | **知识中枢的壳** | `silverbullet/`(当前壳)· `mac/` · 备份与发布脚本 |

> `connectors/` 目前只有一份 README。**角色声明成立,物理分区还没兑现** ——
> 读代码时以 `mcp/` 为准,读角色语义时以 [`info-interaction-inbound.md`](info-interaction-inbound.md) 为准。

## 3. 分区判据:跟谁同生共死

`router/oauth-haiku-shim/` 是零依赖的自研脚本,却住在 `external/` 里。这不是分类错误。

分类轴是**功能区角色**,不是作者。shim 做的事(订阅 OAuth 走模型路由)和 `cli-proxy-api/` 是
**同一件事的两种实现**,所以住同一个功能区 —— 这样"以后换掉或删掉某个实现"不需要跨目录搬家。
**判据是「跟谁同生共死」,不是「谁写的」。**

这条判据兑现两条总纲:**能用开源就用,自己只写让流程跑通的薄 glue**;
**上层只认端点,不认实现** —— 有个本地端点能打模型、有个 `/mcp` 能调工具,换实现不改上层配置。

加新组件 = 在该区 README 的组件表加一行 + 新建子目录。**不新建一级功能区**,
除非出现的是一类全新的执行层角色。

## 4. 一个区里为什么可以有多个实现

`router/` 是这条规则的样板:两个组件不可互换,因为两条**计费模型**天差地别。

| 组件 | 走什么 | 约束 |
|---|---|---|
| `cli-proxy-api/` | 计量 API key,多 provider | 统一出 `:8317`;大脑兜底与批量手都走它 |
| `oauth-haiku-shim/` | 订阅 OAuth | 订阅这条路进不了通用代理:登录流程被人机校验挡住,也接不进长效 token;且服务端按模型档位分流,只有特定档位 + OAuth 才走订阅车道,更高档位会被甩进按量计费 |

shim 做的事极薄:注入 Bearer 与协议头后转发。**token 只活在 shim 进程的环境变量里,不进大脑。**

## 5. 通用约定

- **配置**:入库的是 `*.example.yaml` / `.env.example` 模板;真实密钥与凭证一律 gitignore,不进仓库。
- **占位**:没有具体实现的子目录用 `.gitkeep` —— **槽位先声明**,等真正接入再填。
- **可换性靠端点契约兑现**,不靠约定俗成。

## 6. gateway:唯一带生成器与构建期闸的功能区

`agentgateway` 的路由配置由 `team/core/roster.yaml` 生成,构建期比对磁盘上的配置与重新生成的结果。
**把某个角色从 roster 改名却没同步网关配置,就会红。**

聚合形态是**扁平 + target 名前缀**,与 roster 的"扁平 profile + 标签分部门"同构 ——
一套组织哲学同时管 team 与 tools。N 个客户端 × M 个叶子的集成组合,由此收敛成 N+M。

## 7. 关键不变量

1. **不 build** —— 要 build 源码的走 `vendor/`。
2. **同一件东西只落一个桶。**
3. **真凭证永不入库**,入库的只有模板。
4. **不新建一级功能区**,除非出现全新的执行层角色。
5. **上层只认端点** —— 换组件不改上层配置。
6. `mcp/` 的叶子**既是**手直接调的工具端点,**也是** `gateway/` 背后聚合的叶子:一份实现两种消费,不复制。

## 8. 相邻章节

| 想知道 | 去哪 |
|---|---|
| 入站 / 出站 / 叶子三个角色的语义 | [`info-interaction.md`](info-interaction.md) 及其附属 |
| 模型路由的成本纪律与订阅通道 | [`../subscription.md`](../subscription.md) |
| 这些组件怎么被拉起、怎么恢复 | [`system-topology.md`](system-topology.md) |
| 手怎么被装配、能力怎么物化 | [`team-meta-model.md`](team-meta-model.md) |

---
*维护:这一面有新取舍就**就地更新本章 + 刷新 `last_reconciled`**;别新开第二处讲同一面。*
