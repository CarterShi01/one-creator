# External gateways

`agentgateway/` 是当前实际运行的工具聚合服务。它只聚合外部 MCP leaf，不承载 OC 身份或业务授权；
消费者仍由 OC App/Hand 配置决定可见工具。版本、部署、健康与状态见
[`agentgateway/component.yaml`](agentgateway/component.yaml)。
