---
doc: design
title: "External — OC 的真实外部运行依赖"
status: current
canon_ref: distribution
owns: [external]
summary: "external/ 只登记和装配 OC 运行时真正依赖的外部组件；第一方领域、策略和业务代码必须留在 oc_app。"
last_reconciled: "2026-08-25"
---

# External

术语：[Host](../glossary.md#host)

`external/` 不是 OC 的扩展业务层，也不是未归类代码的收纳箱。它只承载 OC 在运行时依赖、
但不由 OC App 拥有其业务语义的外部进程或产品的部署配置。OC App 是唯一业务门面；外部组件
只能作为 OC App、Hermes 或执行基础设施的被调用依赖，不能自行形成第二个 OC API。

## 当前分类

| 目录 | 运行责任 | 当前组件 |
|---|---|---|
| `gateway/` | 外部工具协议聚合 | AgentGateway |
| `inference/` | 模型供应商协议与配额路由 | CLI Proxy API |
| `execution/` | 被 WorkItem/Runner 域适配的执行引擎 | Prefect、Kanboard |
| `tools/` | 可由 Hermes/网关调用的外部工具端点 | Lark MCP、Playwright MCP |
| `notebook/` | 可替换的人类知识编辑器 | SilverBullet |
| `connectors/` | 外部事件源和自动化产品 | LangBot、RSSHub、n8n |

准确清单以 [`external/catalog.yaml`](../../../external/catalog.yaml) 为准。每个活动组件必须有
`component.yaml`，字段由 [`external/component.schema.json`](../../../external/component.schema.json)
定义，并明确：`required/optional` 状态、上游与固定版本、部署入口、健康检查、状态、密钥、
真实消费者和 owner。`python3 external/validate.py` 对目录和清单做 fail-closed 校验；没有真实
消费者或仍处于 planned 状态的内容不得留在这里。

## 所有权边界

- [WorkItem](../glossary.md#workitem)/Kanban、[Runner](../glossary.md#runner)/Prefect、Hermes agent run、[Distribution](../glossary.md#distribution) 都是 OC App 的内部领域或
  integration；外界只能通过 OC App 的 REST/MCP 门面驱动它们。
- Prefect、Kanboard 等实现虽然登记在 `external/`，它们的宿主端口不对用户发布；OC App 的
  adapter 才能调用其内网接口。
- 第一方鉴权、信任策略、内容路由和业务抽取属于 OC App，放在对应
  `oc_app/modules`；独立进程 DMZ Proxy 作为技术服务部署在 `external/`，不能拥有业务策略。
- 计划、调研、复盘和 CLI 使用参考属于 `docs/`；没有运行事实的占位目录不得进入清单。
- 真实凭证和运行状态必须 gitignore；仓库只保存模板、固定版本和装配声明。

## 与 `vendor/`、Distribution 的区别

`vendor/` 是随仓维护或自行构建的第三方源码；`external/` 是独立运行的外部产品配置，二者都
不拥有 OC 业务语义。Distribution 则负责在用户尚未连接 OC App/MCP 时，通过 OC App 同一 Host
提供的 REST bootstrap 下载和安装 OC 客户端；安装完成后的管理仍回到 OC App 门面。

新增外部组件时，先证明真实消费者和运行必要性，再增加固定版本的部署声明、manifest 和
健康检查。删除最后一个消费者时，应同时删除组件或把历史说明移入 `docs/`。
