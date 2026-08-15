# Team Hand 的边界

Team 的 Hand 只回答：某个 Business Role/Resource 适用于哪些 Agent 生态。它是类型和选择维度，稳定编译到
`AgentProfile.applicability.hands`。

它不回答：

- 具体机器上有没有一个在线 Hand；这是 Infra/运行状态；
- CC、Codex 或 Hermes 文件放在哪里；这是 Distribution target descriptor；
- 如何安装、升级和回滚；这是 Distribution adapter + InstalledState；
- Brain endpoint 与认证如何绑定；这是 McpClientManifest 与本地 reconcile。

当前 `team/core/hands.yaml` 只保留 `claude-code`、`codex`、`hermes` 的稳定 identity/status/card。
目标 capability matrix、project context strategy、plugin manifest 和 native validator 分别在
`distribution/targets/<target>.yaml`。

因此同一个 Business Role 可以声明适用多个 Hand，但一次 `oc sync` 只根据实际 target 安装对应子集。
