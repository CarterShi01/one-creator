# Infra Core

Infra 的持久声明只保留 Machine。部署单元与断言属于
`oc_app/modules/operations/adapters/declaration_data/core`；旧 `hand://` placement alias 位于
`hands/control/adapters/declaration_data/legacy`，仅服务存量执行策略引用。

| 对象 | URI | 含义 |
|---|---|---|
| Machine | `machine://<name>` | 具体计算节点 |
| Legacy Placement | `hand://<name>` | Runtime 迁移期的静态 placement alias，不是现场真相 |
| Deployed Unit | `deployed-unit://core/<name>` | Operations 清单中的物理部署数据，携带 Contexture `owner_ref` |

Hermes Provider contract 由 `hermes/resident-runtime/contract` Tool 拥有，Infra 不校验 Hermes 内部职责。

边界:

- Agent (`agent://`) 是 Team/A2A 的逻辑身份，不是 Runtime Placement。
- Hand (`claude-code`、`codex`、`hermes`) 是实际使用的 Agent runtime kind。
- Runtime Placement 表示执行运行时与 Machine 的放置关系；Provider 的 Host/Harness/Session 是现场权威。
- Task 不复制 MachineRef；逻辑 host selector 由部署侧解析为 Omnigent Host。
- 凭证、真实密钥、登录态与私有网络地址不得进入声明。

消费者不得直接解析这些 YAML。Machine 经 `MachineDeclarationRepository` 读取；跨域部署目录由
[`operations/adapters/declarations.py`](../../../../operations/adapters/declarations.py)
的 `OperationsDeclarationRepository` 聚合。校验入口是 `python3 tools/infra/validate.py`。
