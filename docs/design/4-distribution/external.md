---
doc: design
title: "External — 预构建三方件，按执行层功能角色分区"
status: current
canon_ref: distribution
owns: [external]
summary: "external/ 装预构建、只配置、不自己 build 的三方件，六个功能区按角色分（手·工具端点·推理路由·出站枢纽·入站连接器·知识库壳），分区判据是跟谁同生共死，不是谁写的——同一角色永远同一个区，具体实现随时可换。"
last_reconciled: "2026-08-17"
---

# External

## 它解决什么问题

第三方组件不按"谁写的"分类，会很快变成一个"其他三方件"的杂物间——下次要换一个实现，
翻遍全仓找它散落在哪。`external/` 按**执行层的功能角色**组织：每个子目录是一类可替换的
能力，同一作用永远进同一功能区，具体实现随时可换。这是 [`docs/design/README.md`](../README.md)
glue-only、不锁死的目录层落法。

## 与 `vendor/` 同轴，方向相反

`vendor/` 是源码，我们自己 build；`external/` 是**预构建、只配置、不 build**。
两者都是"第三方所有权"这同一根轴上的两端。

## 六个功能区

| 子目录 | 角色 | 装的是什么 |
|---|---|---|
| `cli/` | 手 · 命令行 | 手/大脑直接 `exec` 的 CLI 二进制：cc、gh、codex、video-render |
| `mcp/` | 手 · 工具端点 | 手要调的 MCP server：playwright、lark 等，也是 `gateway/` 背后聚合的叶子 |
| `router/` | 推理路由 | 大脑/手调模型都经这层：`cli-proxy-api`（计量 key 路由）+ `oauth-haiku-shim`（自研订阅通道） |
| `gateway/` | 出站工具枢纽 | 一个 Streamable HTTP 端点聚合 `mcp/` 的叶子，收敛 N×M 集成 |
| `connectors/` | 入站事件连接器 | 原生没覆盖的中国平台（钉钉/公众号/个人微信）+ RSS |
| `notebook/` | 知识库的壳 | notebook 编辑器接入槽，当前实现 SilverBullet（`external/notebook/silverbullet`）；壳可换，导入脚本见 `external/notebook/notion-import.py`；承重墙 md+git 在 provider home |

`gateway/`、`connectors/`、`mcp/` 三个合起来是外部交互的三个角色：A 线入站、B 线出站、叶子。

## 为什么里面有自研代码

分类轴是**功能区角色**，不是作者是谁。`external/router/oauth-haiku-shim/` 是零依赖自研脚本，
但它做的事（订阅 OAuth 走模型路由）和 `external/router/cli-proxy-api/config.example.yaml`
声明的 OSS 计量 key 路由是同一件事的两种实现，所以住在同一个功能区——这样以后换/删某个
实现不需要跨目录搬家。**判据是"跟谁同生共死"，不是"谁写的"。**

网关侧的配置生成有自己的漂移门：`external/gateway/agentgateway/gen-gateway-config.py --check`
守着"生成的网关配置必须与源声明一致"，这条闸挂在 team-roster-validate 里跑，
因为网关路由最终由 [Team](../../glossary.md#team) 的资源绑定驱动。

## 通用约定

- **配置**：入库的是 `*.example.yaml` / `.env.example` 等模板；真实密钥/凭证一律 gitignore，
  不进本仓库。
- **占位**：没具体实现的子目录用 `.gitkeep` 占位，槽位先声明，等真正接入时再填内容。
- **加新组件**：先看该功能区自己的 README 有没有"组件一览"表，新增一行 + 新建子目录；
  不新建一级功能区，除非这是一类全新的执行层角色。

## 这一层怎么被装配进来

`external/` 本身不参与 [分发](distribution.md) 的六段流水线——它是**执行层的物理落点**，
被 `router/`、`gateway/`、`mcp/` 里的具体组件在运行时调用，不是编译期的发布物来源。
它与 [`../3-control/`](../../3-control/) 的关系是消费而非生产：手和大脑调它，
它不发布 [DomainSurface](../../glossary.md#domainsurface)。
