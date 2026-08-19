# `external/` — 预构建三方件 + 执行层功能区注册表

> 🧭 架构/现状见 [`docs/design/4-distribution/distribution.md`](../docs/design/4-distribution/distribution.md)。**本文只讲怎么用。**
<!-- design-ref: distribution -->

## 定位

跟 `vendor/` 同轴(第三方所有权),但反过来:`vendor/` 是源码我们 build,这里是**预构建/只配置,不 build**
——判据见根 [`README.md`](../README.md#放置判据决策树)「目录」一节的决策树。

内部真正的组织依据是**执行层的功能角色**:每个子目录是一类可替换的能力(手 / 通道 / 壳),
不是一堆"其他三方件"的杂物间。**同一作用永远进同一功能区,具体实现随时可换**——这是承接根
`docs/design/README.md` glue-only / 不锁死的落地方式。

## 六个功能区

| 子目录 | 角色 | 装的是什么 | README |
|---|---|---|---|
| `cli/` | **手 · 命令行** | 手/大脑直接 `exec` 的 CLI 二进制:cc、gh、codex、video-render | [cli/README.md](cli/README.md) |
| `mcp/` | **手 · 工具端点**(兼 ADR-0044 3c 工具叶子) | 手要调的 MCP server:playwright、lark 等,也是 `gateway/` 背后聚合的叶子 | [mcp/README.md](mcp/README.md) |
| `router/` | **推理路由** | 大脑/手调模型都经这层:cli-proxy-api(OSS 计量 key 路由)+ oauth-haiku-shim(自研订阅通道) | [router/README.md](router/README.md) |
| `gateway/` | **ADR-0044 3b 工具枢纽** | B 线出站工具:一个 Streamable HTTP 端点聚合 `mcp/` 的叶子,收敛 N×M 集成 | [gateway/README.md](gateway/README.md) |
| `connectors/` | **ADR-0044 3a 感知连接器** | A 线入站事件:原生没覆盖的中国平台(钉钉/公众号/个人微信)+ RSS | [connectors/README.md](connectors/README.md) |
| `notebook/` | **知识中枢的壳** | notebook 编辑器接入槽,当前实现 SilverBullet(壳可换,承重墙 md+git 在 `hermes-home/notebook`) | [notebook/README.md](notebook/README.md) |

`gateway/`、`connectors/`、`mcp/` 三个合起来是 ADR-0044「外部交互三角色」(A 线入站 / B 线出站 / 叶子),
详见 [`docs/briefs/info-interaction-draft-design.md`](../docs/briefs/info-interaction-draft-design.md)。

## 为什么里面有自研代码(不是纯"第三方")

分类轴是**功能区角色**,不是"作者是谁"。`router/oauth-haiku-shim/` 是零依赖自研脚本,但它做的事
(订阅 OAuth 走模型路由)和 `cli-proxy-api/` 是同一件事的两种实现,所以住在同一个功能区——这样
"以后换/删某个实现"不需要跨目录搬家。**判据是"跟谁同生共死",不是"谁写的"。**

## 每个功能区内部的通用约定

- **配置**:入库的是 `*.example.yaml` / `.env.example` 等模板;真实密钥/凭证(`config.yaml`、`.env`、
  `auths/`、`logs/`)一律 gitignore,不进本仓库。
- **占位**:没具体实现的子目录用 `.gitkeep` 占位,等真正接入时再填内容,槽位先声明。
- **加新组件**:先看该功能区自己的 README 有没有"组件一览"表,新增一行 + 新建子目录,不新建一级功能区
  (除非这是一类全新的执行层角色,那属于根 README 决策树里的"其余(域代码)"讨论范围)。
