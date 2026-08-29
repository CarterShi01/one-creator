# external — OC 实际依赖的外部运行服务

`external/` 只登记并承载当前可运行的第三方服务资产。它不是未来集成占位区，也不拥有 OC 的业务、
身份、安全或 mutation policy。

边界：

- 第三方服务的来源、固定版本、部署、健康检查和状态位置在这里；
- OC 对 Prefect、Kanboard、Hermes、Lark 等系统的语义适配在对应
  `oc_app/modules/*/adapters`；
- 未来想法放 `docs/roadmap/integrations/`；CLI 参考放 `docs/reference/external-cli/`；
- 自研内容入口在 `oc_app/modules/content_ingress/`；独立部署的 DMZ 消毒代理是
  OC Host，位于 `oc_app/hosts/dmz_proxy/`，不登记为第三方组件。

当前目录：

| 目录 | 外部承重 |
|---|---|
| `gateway/agentgateway` | 工具聚合网关 |
| `inference/cli-proxy-api` | 模型推理路由 |
| `execution/prefect`、`execution/kanboard` | 外部 flow 与 Card/DAG authority |
| `execution/omnigent` | Agent Host/Harness/Session authority 与统一 Workbench |
| `tools/lark`、`tools/playwright` | 外部工具 runtime |
| `tools/chubbyskills` | ContentIngress 使用的固定版本第三方抽取工具源 |
| `notebook/silverbullet` | 可替换的人用 Notebook 壳 |
| `connectors/langbot`、`connectors/rsshub`、`connectors/n8n` | 已有可运行声明的可选连接器 |

每个外部运行时必须有 `runtime.yaml`，且只能是 `required` 或 `optional`。这里刻意不用
`Component`：它表示一个已登记的第三方运行时来源，但不会因目录或部署方式成为 Contexture Role。
验证：

```bash
uv run python external/validate.py
```
