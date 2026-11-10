# Infra Core

Infra 的持久声明只保留 Machine。部署单元与断言属于
`oc_app/modules/operations/adapters/declaration_data/core`；Agent 的运行现场由 Agent 自己拥有，OC 不托管。

| 对象 | URI | 含义 |
|---|---|---|
| Machine | `machine://<name>` | 具体计算节点 |
| Deployed Unit | `deployed-unit://core/<name>` | Operations 清单中的物理部署数据，携带 Contexture `owner_ref` |

外部 Agent 的 Provider contract 由对应软件包拥有，Infra 不校验其内部职责。

边界:

- Agent (`agent://`) 是 Team/A2A 的逻辑身份，不是 Runtime Placement。
- Hand (`claude-code`、`codex` 等) 是实际使用的 Agent runtime kind。
- Task 不复制 MachineRef；Agent 通过 MCP 租约领取 Task，OC 不选择运行主机。
- 凭证、真实密钥、登录态与私有网络地址不得进入声明。

消费者不得直接解析这些 YAML。Machine 经 `MachineDeclarationRepository` 读取；跨域部署目录由
[`operations/adapters/declarations.py`](../../../../operations/adapters/declarations.py)
的 `OperationsDeclarationRepository` 聚合。校验入口是 `python3 tools/infra/validate.py`。
