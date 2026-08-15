# distribution/ — OC 客户端与制品分发

`distribution/` 回答一个问题：**已经由各领域生成的 OC 制品，怎样被打包、发布并送到目标 Agent Runtime。**

它不是新的能力目录，也不拥有 Team、Runner 或 Domain 的源码。源码仍由各自领域拥有；
`distribution/` 只拥有跨目标的运输协议和用户入口。

```text
distribution/
├── cli/                 # 用户入口：curl 安装的 oc
├── bundle/              # bundle 构建与只读分发端点
└── tests/               # repo apply 与 bundle apply 的等价性门
```

当前 v2 编译链已经落地：

- `resolve/` 只 join `McpClientManifest + AgentProfileRelease`；
- `render/` 按 target capability 生成原生树，`package/` 产出 repo-less v2 bundle；
- `apply/` 维护 owned-file ledger，支持原子应用、no-op、漂移诊断和失败回滚；
- `team/materialize` 只剩迁移期兼容实现，不再进入 v2 bundle。

术语：

- `compile/render`：领域声明生成目标无关或目标相关制品；
- `bundle`：可运输、无 secret、自足的制品；
- `distribute`：发布或下载 bundle，不修改目标 Runtime；
- `apply/install`：在目标 Runtime 上产生副作用；
- `sync/reconcile`：令已安装状态与期望版本一致。

边界约束：

1. `distribution/` 可以消费 Team/Runner 的公开制品，不取得其源码所有权。
2. Team 不再新增 CLI、HTTP 分发端点或 bundle 生命周期实现。
3. Infra 的服务部署不属于这里。
4. `curl | sh`、`oc join/sync/doctor/run` 是产品契约，迁移中保持兼容。
