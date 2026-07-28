# Infra Core

Infra 的标准声明层。三类对象各有一份 YAML 和 Draft 2020-12 schema:

| 对象 | URI | 含义 |
|---|---|---|
| Machine | `machine://<name>` | 具体计算节点 |
| Hand | `hand://<name>` | 某个 Engine 在某台 Machine 上的具体执行席位 |
| Component | `infra://<name>` | mechanism、hardware 或 account |

边界:

- Agent (`agent://`) 是 Team/A2A 的逻辑身份,不是 Hand。
- Engine (`claude-code`、`codex`、`hermes`) 是执行平台类型;当前键来自 `team/core/hands.yaml`。
- 同一 Engine 装在两台 Machine 上必须声明为两个 Hand。
- Hand 只存 `machine_ref`;TaskAttempt 存 `executorRef + handRef`,不复制 MachineRef。
- 凭证、真实密钥、登录态与私有网络地址不得进入声明。

消费者不得直接解析这些 YAML。统一使用 `infra/api.py` 的
`machines()`、`hands()`、`components()`、`resources()`、`resolve()` 或 `task_backend_specs()`。
校验入口是 `python3 infra/infra-ops/validate.py`。