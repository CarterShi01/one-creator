# Infra Core

Infra 的标准声明层。三类对象各有一份 YAML 和 Draft 2020-12 schema；常驻 Agent Provider
作为 Component 的类型化 contract 声明：

| 对象 | URI | 含义 |
|---|---|---|
| Machine | `machine://<name>` | 具体计算节点 |
| Hand | `hand://<name>` | 某个 Engine 在某台 Machine 上的具体执行席位 |
| Component | `infra://<name>` | mechanism、hardware 或 account |

`infra://hermes-agent.agent_provider_contract` 是 Hermes 系统身份的结构化真相：身份严格只有
`hand` 与 `resident-agent-provider`；外部交互、定时触发和常驻运行是职责，Provider 私有状态落
`provider.hermes.home`；Brain、业务编排、WorkItem/Backlog、OC Memory、Storage 均列入禁止 authority。

边界:

- Agent (`agent://`) 是 Team/A2A 的逻辑身份,不是 Hand。
- Engine (`claude-code`、`codex`、`hermes`) 是执行平台类型;当前键来自 `team/core/hands.yaml`。
- 同一 Engine 装在两台 Machine 上必须声明为两个 Hand。
- Hand 只存 `machine_ref`;Card/WorkItem 不复制 MachineRef，执行席位经 Role 的 Engine/Hand 绑定解析。
- 凭证、真实密钥、登录态与私有网络地址不得进入声明。

消费者不得直接解析这些 YAML。统一使用 `infra/api.py` 的
`machines()`、`hands()`、`components()`、`resources()` 或 `resolve()`。
校验入口是 `python3 infra/infra-ops/validate.py`。
