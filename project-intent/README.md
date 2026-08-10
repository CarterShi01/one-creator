# project-intent

Project 内部的规范性意图图。业务 Goal 是它的上游，不是它的同义词。

- `core/protocol.yaml`：人写的协议词汇与关系约束。
- `model.py`：节点契约与纯图推理，是公共读边界。
- `manager.py`：唯一领域操作面；存储、时钟、ID 与 Project 闭集由运行时注入。
- `project-intent-ops/`：协议验证、Dream packet 工具与后续存储适配器接点。
- `materialize/`：Hermes profile/cron 的派生配置，不保存 canonical graph。

本阶段没有存储实现。未绑定 `$OC_PROJECT_INTENT_STORE` 时，Brain MCP 必须 fail closed。
