# project-intent

Project 内部的规范性意图图。业务 Goal 是它的上游，不是它的同义词。

- `core/protocol.yaml`：人写的协议词汇与关系约束。
- `model.py`：节点契约与纯图推理，是公共读边界。
- `manager.py`：唯一领域操作面；存储、时钟、ID 与 Project 闭集由运行时注入。
- `project-intent-ops/`：协议验证、Dream packet 工具与后续存储适配器接点。
- `materialize/`：Hermes profile/cron 的派生配置，不保存 canonical graph。

存储真相在中心 Object DB 的 `project_intent_node` 表，与 area/goal/focus/project/workitem
同处一库；行存实现是 `brain-mcp/kernel/project_intent_rows.py`，在 brain-mcp 的 composition
root(`wiring.py::_wire_project_intent_citizen`)绑定。**声明层不自带该实现**——本目录的依赖面
仍是 stdlib + yaml + domain。

未绑定 store 时 Brain MCP 仍必须 fail closed(返回 `project-intent-storage-unavailable`),
不得静默落到临时文件或内存。这条在隔离测试里仍然成立并被断言。
