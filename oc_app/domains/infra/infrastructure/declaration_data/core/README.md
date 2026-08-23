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
- Engine (`claude-code`、`codex`、`hermes`) 是执行平台类型,声明在
  [`oc_app/domains/team/hands.py`](../../../../team/hands.py)。
  ⚠️ **Team 管那个东西叫 `Hand`,这里管它叫 `engine`,两个词指的不是一回事**:
  Team 的 Hand 是运行时**类型**(3 个),Infra 的 Hand 是**席位** —— 一个运行时装在一台机器上(5 个)。
  撞词已登记未解决,见 `docs/briefs/infra-contexture-migration-spec-and-plan.md` §2.2。
- 同一 Engine 装在两台 Machine 上必须声明为两个 Hand。
- Hand 只存 `machine_ref`;Card/WorkItem 不复制 MachineRef，执行席位经 Role 的 Engine/Hand 绑定解析。
- 凭证、真实密钥、登录态与私有网络地址不得进入声明。

消费者不得直接解析这些 YAML。统一使用
[`../../declarations.py`](../../declarations.py) 的 `InfraDeclarationRepository`:
`machines()`、`hands()`、`components()`、`resources()`、`resolve()`。
校验入口是 `python3 oc_app/domains/infra/assets/infra-ops/validate.py`。
