# Information Hermes

Information Hermes 是独立常驻、按事件启动推理的 Hermes 实例。它不承载 Cockpit 对话，固定使用 OC App
Team 树中的 `InfoInteractionOfficer`，处理 `Information Event` 的富化、判断、业务行动和出站意图。

实例复用 `one-creator/hermes-agent:cc` 镜像，不复制 Hermes 底座；`Home`、Session、workspace、API key
和 token 位于 `OC_INFORMATION_STATE_ROOT`，可单独构建、重启和回滚。连接器只向该实例的
`POST /information/inbound` 写传输信封。实例先持久化信封，再启动 Officer Run；Officer 的第一个动作
是通过 OC App Contexture 的 `automation/sources/ingest-event` 建立规范 Information Event。

启用前：

1. 将 `config.example.yaml` 复制到 `${OC_INFORMATION_STATE_ROOT}/home/config.yaml`；
2. 在该 Home 的 `.env` 中配置 `HERMES_MODEL_API_KEY`，在部署环境配置独立的
   `OC_INFORMATION_HERMES_KEY` 与带 `information.manage` 的 `OC_INFORMATION_TOKEN`；
3. 运行 `python3 ops/generate_runtime.py --environment core --check`；
4. 用 Operations 的 `information-hermes` feature 单独部署本 Compose project。

该实例不持有飞书等平台发送凭据。线程回复和主动外发都先进入 Information Module 内部的
ContentOutgress 阶段；delivery worker 才能调用平台 adapter，并把结果写回
`/v1/information/delivery-result`。Conversation Hermes 不参与这条链路。
