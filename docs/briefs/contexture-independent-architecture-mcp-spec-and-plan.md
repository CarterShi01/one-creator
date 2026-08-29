---
doc: plan
title: "Contexture 独立 Architecture/Brain MCP：双 Application、双数据与双 Index 规格及实施计划"
status: completed
owner: architect
summary: "保留现有 OC Runtime Contexture Application，另建使用独立架构数据和 unbound Index 的 Architecture Application；两者以独立进程、MCP、凭证和 Hand profile 服务，Architecture/Brain 可渐进读取并参与决策但不存在业务 Tool 执行路径。"
design_refs: [application, mcp, security, hand-installation, verification, operations]
last_reconciled: "2026-08-29"
---

# Contexture 独立 Architecture/Brain MCP 规格与实施计划

> **状态：已完成。** Contexture 0.9、独立数据模型、隔离服务、身份、Distribution 和离线 Gate 已落地；
> ADR 0124 已接受并取代 ADR 0123 的暂停状态。Runtime 与 Architecture 持续使用独立数据和独立 Index。
>
> 跨仓库起始基线：One Creator `a024cf30`；Contexture `aaee088`（0.8.0）。框架侧设计见
> `Contexture/docs/adr/018-separate-disclosure-from-execution.md` 与
> `Contexture/docs/07-independent-disclosure-application-plan.md`。

## 0. 最终裁定

1. **Runtime 与 Architecture 是两个独立 Contexture Application。** 不共享声明对象、数据、Manager、
   Index、Binding、Channels、Telemetry、Server 或 MCP session。
2. **Runtime 保持现状。** `oc_app.bootstrap.application.app`、`/mcp`、四个 gateway、Prompt、Resource 与
   所有业务 Tool 行为不因 Architecture 建设而改变。
3. **Architecture 使用独立数据和 unbound Index。** 它表达产品责任、依赖、实现与部署关系，不从
   Runtime Index 复制，也不持有 Tool Binding。
4. **Architecture MCP 是独立进程和独立 endpoint。** 推荐 `/architecture/mcp` 仅作为外部 URL 语义；
   实际由独立 listener/service 承载，不在 Runtime MCP 内用参数切换。
5. **Architecture 只有渐进查询。** MCP gateway 只有 `contexture_discover`、`contexture_open`；可以发布
   Architecture/Brain Prompt，不发布 Resource，不存在 invoke。
6. **Brain 能读、能判断、能提出决策，但不能在这条通路执行。** 方案落地必须显式交给拥有 Runtime MCP
   或代码工具的另一 Hand/Session；Architecture profile 自身不安装 `oc-app`。
7. **不恢复目录派生 Role。** `external`、`ops`、`runner`、`storage`、`distribution`、`cockpit`、
   `hermes` 等目录名不会自动成为产品 Role；Provider 和部署事实只能由明确的数据 owner 发布。
8. **两份数据不要求镜像。** Runtime 负责“可调用能力”；Architecture 负责“架构事实”。重叠事实通过
   source ref 和 differential gate 校验，不通过共享对象强制相同。

一句话：

> **运行面是一套可执行 Application；运营面是另一套只披露 Application。二者用同一 Contexture 语言，
> 但不使用同一份数据或 Index。**

## 1. 与 ADR 0123 的关系

ADR 0123 暂停 Architecture/Brain，是因为旧模型把源码来源、部署方式、产品 owner 和运行位置混成同一棵
Role 树。本计划不复活任何旧代码或静态清单，只解决新的承载机制。

ADR 0123 的四个重建门槛在本计划中的落点：

| 门槛 | 本计划回答 | 仍需业务 ADR 决定 |
|---|---|---|
| owner / Module / Provider / Deployed Unit | 使用独立 Architecture 数据，来源必须显式、可归因 | 它们最终怎样映射到 Role/Skill/Tool |
| Brain 是什么 | Architecture MCP 上的只读决策 Prompt/Skill，不是超级 Runtime Role | Brain 的具体方法、输出和人类批准合同 |
| 全景事实来源 | source contract + deterministic compile + differential gate | 每类事实的具体 authority 清单 |
| 渐进披露 Provider | 独立 Disclosure，Provider 不进 cold roster | 每类 Provider 在哪一级打开时出现 |

因此本计划可以先交付 Contexture 机制和隔离基础；Architecture 数据内容与 `/brain` 激活必须在后续
One Creator ADR 中接受。未通过该 Gate 时，服务保持未部署，现有负向测试继续成立。

## 2. 目标拓扑

```text
                         ┌─────────────────────────┐
                         │ Contexture framework 0.9│
                         └───────────┬─────────────┘
                                     │ same language, not same objects
                   ┌─────────────────┴─────────────────┐
                   │                                   │
            OC Runtime service                  OC Architecture service
                   │                                   │
       runtime Contexture declaration         architecture declaration/data
                   │                                   │
            bound Runtime Index              unbound Architecture Index
       bindings · schemas · channels        structure · refs · instructions
                   │                                   │
      DisclosureAPI + ExecutionAPI                 DisclosureAPI
                   │                                   │
               /mcp :8932                  /architecture/mcp :8933
          discover/open/invoke                    discover/open
          prompts + resources                   brain prompts
                   │                                   │
       Runtime Hand credential             Architecture credential
                   │                                   │
              `oc-app` MCP                  `oc-architecture` MCP
```

两个服务可以使用同一个 release image，但必须以不同 command/process 启动。生产 ingress 可以把两个
listener 放在同一域名下；内部端口、health、凭证和进程生命周期保持独立。

## 3. 数据边界

### 3.1 Runtime 数据

Runtime 继续由 `oc_app/bootstrap/application.py` 声明，其数据回答：

- Agent 可发现和调用哪些业务 capability；
- Tool 参数 schema、read-only 分类与 Binding；
- Prompt/Resource 如何进入同一业务能力；
- 调用期使用哪些 ApplicationServices Channels。

它不是 Architecture 的输入 API，Architecture 进程不得 import 已编译 Runtime Application 或连接其
Index。

### 3.2 Architecture 数据

Architecture 是独立、可版本化、可重建的数据集，最终建议落在：

```text
oc_app/architecture/
  application.py              disclosure-only Contexture application
  roles.py                    经业务 ADR 接受的架构 Role/Skill/Tool
  prompts.py                  Brain/Architecture prompts
  sources.py                  显式 source contract 与编译入口
  validation.py               来源、关系、渐进层级和漂移检查
```

这不是新的顶层产品 owner，也不与 `oc_app`、`hermes` 平级；它是 OC App 内的只读 Architecture
Application。目录名不投射成 Role。

Architecture 数据只持设计/结构事实：

- 稳定产品责任与 owner；
- owner Module 及公开合同；
- 责任之间的 containment/uses；
- 明确关联的 Runtime Provider；
- 需要深层诊断才显示的 Deployed Unit/implementation 事实；
- Architecture/Brain 的决策方法和阅读指引。

它不持：

- live health、队列深度、Session、Pod、进程或连接状态；
- 业务对象副本；
- Tool Binding、token 或 Provider client；
- 从目录名推断的 owner；
- Runtime Index dump。

### 3.3 Authority 与 source contract

“独立数据”不等于“随手复制”。每个 Architecture 事实必须带有可验证来源，至少能回答：

```text
谁拥有这条事实？
来源是业务声明、Module contract、Provider contract 还是部署声明？
它是设计意图还是运行观测？
源消失或改变时，哪个 gate 会变红？
```

第一版不在 ContextNode 上增加通用 source 字段。来源合同由 One Creator 的 Architecture compiler/validator
维护，Contexture 仍只认识 Role/Skill/Tool。可接受的来源是显式文件或 API；禁止 `find/rg` 顶层目录后
自动生成节点。

对于重叠事实，采用差异门而不是对象共享：

- Architecture 声称存在的 Runtime capability ref 必须在 release-time capability manifest 中存在；
- Architecture 声称的 Module owner 必须解析到明确的 Module API/声明；
- Provider relation 必须解析到 owner 模块声明的 provider contract；
- deployment relation 只能读取 Operations 的声明投影，不能把 live status 固化进 Architecture；
- 差异失败阻止 Architecture release，不阻止已运行的 Runtime service。

## 4. Contexture 合同

本仓只消费框架已经冻结的两个 API：

```text
DisclosureAPI
  discover
  open
  open_for_person

ExecutionAPI
  invoke_read_only
  invoke
  read_for_host
```

Runtime compiler 产生 bound Index，组合 DisclosureAPI + ExecutionAPI。Architecture compiler 产生 unbound
Index，只能组合 DisclosureAPI。

Architecture 中出现 Tool 时，它是 Architecture 数据集里的结构节点：可显示 kind/name/description/ref 和
关系，不带 `input_schema`。它不是 Runtime Tool 的 live object，也不要求逐项镜像 Runtime Tool。

框架升级必须先满足：

- 默认 `compile_application(app).server()` wire 不变；
- 新 `compile_disclosure_application(architecture_app)` 拒绝 Channels 和 Resources；
- unbound Index 不能取得 binding/schema，也不能构造 ApplicationRuntime；
- Disclosure Surface 的 tools/list 只有 discover/open。

## 5. Architecture 与 Brain 的产品形状

### 5.1 Architecture 不是全能 owner

Architecture Application 组织“如何阅读系统”，不接管各业务责任。它可以把稳定产品责任作为渐进入口，
也可以使用 `uses` 表达依赖，但不得复制 Goal、Project、Runtime 等 Role 的操作 instructions。

最终 Role 设计必须通过以下反例检查：

- 节点若只因为存在同名顶层目录而存在，拒绝；
- 节点若把第三方来源等同于产品 owner，拒绝；
- 节点若把 Session 现场等同于 WorkExecution，拒绝；
- 节点若把 Prefect/Omnigent/Hermes 组合成宽泛 Runtime，拒绝；
- 节点若只是为了让图“对称”，拒绝。

### 5.2 Brain 是只读决策入口

Brain 最终以 Architecture Surface 上的 Prompt/Skill 提供：

- 理解当前责任与依赖；
- 对变更做 impact/alternative/trade-off 分析；
- 输出 ADR proposal、风险、验证和迁移建议；
- 明确区分已知事实、推断和缺失证据。

Brain 不拥有：

- `ExecutionAPI`；
- Runtime MCP；
- Resource；
- 自动 commit/push/deploy；
- 绕过用户批准把建议交给执行面的隐式桥。

第一版 Brain 输出只是文本/结构化提案。后续若要持久化 ADR，必须由用户显式交给另一个有写权限的
Session；不得给 Architecture MCP 增加“写 ADR Tool”作为捷径。

## 6. Prompt、MCP 与能力隔离

Prompt 与四个 Runtime gateway 是不同的 MCP primitive，但会在 Contexture 内进入各自 Application 的
DisclosureAPI。Architecture Prompt 必须满足：

1. `opens` 只解析 Architecture Index；
2. `goto` completion 只列 Architecture refs；
3. signpost 和 server instructions 只遍历 Architecture Index；
4. Prompt 正文不得携带 Runtime Tool schema 或 token；
5. Architecture Surface 不安装 Resource Door。

Architecture MCP 的固定工具只有：

```text
contexture_discover
contexture_open
```

这里的 MCP tool 是只读查询协议入口，不是业务 Tool。任何
`contexture_invoke*` 请求应得到 MCP method-not-found；任何猜测的 Runtime ref 只会在独立 Architecture
Index 中 lookup，不能落到 Runtime。

## 7. 身份、endpoint 与 OC Client

### 7.1 独立身份

现有 `hand` credential 继续只用于 Runtime `/mcp`，scope 为 `oc:mcp`。新增独立 credential kind：

```text
kind: architecture
scope: oc:architecture
claim: credential_kind=architecture
```

签发、撤销、suspend、Account owner/project 可见范围继续由 Account authority 管理，但 token material 与
Runtime Hand token 分开保存。Architecture credential 默认只允许 owner/architect 角色签发；具体成员范围
由恢复 Architecture 的业务 ADR 决定。

准入矩阵：

| Credential | `/mcp` | `/architecture/mcp` |
|---|---:|---:|
| hand + oc:mcp | allow | 403 |
| architecture + oc:architecture | 403 | allow |
| runner/activity/client/bootstrap/session | 403 | 403 |
| missing/invalid | 401 | 401 |

若生产 OAuth 使用 resource/audience，两个 MCP 使用不同 resource；当前 opaque credential 至少以 kind +
scope 双重校验。

### 7.2 OC Client 状态

建议私有布局：

```text
~/.oc/client/
  app-base-url
  architecture-base-url
  credentials/hands/<hand>
  credentials/architecture/<hand>
```

Proxy 使用显式 surface，不能由服务端 query 参数切换：

```text
oc mcp proxy --surface runtime --hand codex
oc mcp proxy --surface architecture --hand codex
```

`--surface` 只决定 endpoint/token 选择，不是安全边界；服务端仍按 kind/scope 拒绝交叉凭证。旧命令不带
surface 时默认 runtime，保持现有安装兼容。

### 7.3 Hand profile

Distribution 发布两个逻辑 MCP registration：

```text
oc-app                 Runtime
oc-architecture        Architecture/Brain
```

严格 Brain profile 只能安装 `oc-architecture`，不能同时安装 `oc-app`。否则 Architecture MCP 虽不可执行，
同一 Agent 仍能转去 Runtime MCP。普通工作 Hand 默认只保留 `oc-app`；不是所有用户都为第二个 MCP 付启动
和认知成本。

该保证仅覆盖 OC capability。Claude Code/Codex/Hermes 自带 shell/filesystem 等能力仍由宿主 profile 和
sandbox 管理，不能由 Contexture 冒充全局安全边界。

## 8. 服务与部署

建议新增：

```text
oc_app/hosts/architecture/
  main.py                    独立进程入口、配置与 listener
  service.py                 编译 architecture app、build MCP
  health.py                  只报告自身 build/version

oc_app/architecture/
  application.py
  roles.py
  prompts.py
  sources.py
  validation.py
```

默认端口建议 `8933`，Runtime 保持 `8932`。最终外部 URL：

```text
https://<oc-app>/mcp
https://<oc-app>/architecture/mcp
```

反向代理负责路径到独立 upstream 的映射。Architecture health 不读取 Runtime health；Runtime readiness 也
不依赖 Architecture。Architecture 数据编译失败时该服务 fail closed，Runtime 继续服务。

部署资源和日志独立：

- 独立 service/container 或至少独立 process；
- 独立 restart policy、healthcheck、rate limit；
- 日志不得记录 Prompt payload、token 或完整架构数据；
- Architecture image/command 不初始化 `ApplicationServices`、Object DB、Provider client；
- 备份只覆盖 Architecture 的源码/声明，无运行数据库状态需要备份。

## 9. 跨仓库执行顺序

两个 Git 仓库不能原子提交，必须建立向后兼容窗口：先发布框架能力，再让 One Creator 消费。

```text
Contexture C0  runtime baseline
Contexture C1  DisclosureAPI / ExecutionAPI
Contexture C2  unbound Index + disclosure compiler
Contexture C3  DisclosureSurface + compatibility
Contexture C4  0.9.0 release/tag
        │
        ▼
One Creator O0 upgrade only, Runtime parity
One Creator O1 Architecture data contract + ADR gate
One Creator O2 independent Architecture service
One Creator O3 auth + OC Client
One Creator O4 Distribution isolated profile
One Creator O5 Brain prompt/content
One Creator O6 canary + activation
```

禁止先在 One Creator 引用尚未发布的 Contexture symbol 后再补框架；也禁止为了跨仓库同步把 Contexture
源码复制进 One Creator。

## 10. One Creator 执行阶段

### O0 — 基线与框架升级

进入门：Contexture 0.9.0 已发布，Runtime compatibility suite 全绿。

动作：

- 更新 sibling dependency/lock 到明确的 Contexture commit/tag；
- 不创建 Architecture 服务，先运行 OC App 全套检查；
- 保存当前 Runtime MCP tools/list、Prompt、Resource、discover/open/invoke wire baseline；
- 把直接构造 `SystemAPI` 的测试逐步迁到 DisclosureAPI/ExecutionAPI，业务代码不得依赖兼容 facade；
- 保留 `SystemAPI` compatibility smoke，证明外部迁移窗口真实存在。

退出门：只升级 Contexture 时 `git diff` 中没有 Runtime payload、manifest 或 Hand 安装变化。

建议提交：`build(contexture): adopt disclosure-only compiler without enabling architecture`。

### O1 — Architecture 数据规格与 ADR Gate

进入门：O0 完成；ADR 0123 仍 accepted。

动作：

- 审计产品 owner、Module、Provider、Deployed Unit 的现有 authority；
- 为每类 Architecture 事实声明 source owner 和 differential check；
- 设计第一棵 Architecture Role/Skill/Tool 树，但不按目录生成；
- 明确 cold discover、open 一层、深层 Provider 的 token budget；
- 明确 Brain Prompt 输入、输出、证据和批准边界；
- 新建 One Creator ADR（预计 0124，编号以落地时仓库为准）接受数据模型，并说明它如何满足 ADR 0123
  四个重建门槛。

退出门：数据模型能回答以下问题，且没有悬空节点：

1. HandManagement、WorkExecution、Omnigent Session 与 Prefect 分别属于谁；
2. Kanboard、SilverBullet、Hermes 等是 owner、provider、deployed unit 还是外部 authority；
3. 每条依赖由谁声明；
4. Provider 何时才在渐进打开中出现；
5. Brain 如何区分事实、推断、建议和待确认事项。

未通过即停止；不得先恢复旧 Architecture 文件填空。

### O2 — 独立数据编译与离线验证

- 建 `oc_app/architecture`，只依赖静态 source contract；
- 构造独立 Contexture declaration；
- 使用 `compile_disclosure_application` 产生 unbound Index；
- 建 validation：source resolvable、ref 唯一、uses 可解析、无目录扫描、无 live state、无 Channels/Resource；
- 建 Runtime manifest differential checks，但不 import Runtime compiled Index；
- 验证 Tool card 无 schema，Brain Prompt 只解析 Architecture ref。

退出门：离线编译确定性；重复编译 digest 相同；删除/更改一个来源事实会让明确的 differential gate 变红。

建议提交：`feat(architecture): compile independent disclosure data`。

### O3 — 独立 Architecture MCP 服务

- 建 `oc_app.hosts.architecture` 独立入口；
- 独立端口、health、logging 和 transport security；
- 只安装 discover/open 与 Architecture prompts；
- 不实例化 ApplicationServices、Runtime Contexture app 或 provider clients；
- 增加 method-not-found、resources empty、unbound no-binding 负向测试；
- Compose/service 默认不启用，先以显式 canary profile 运行。

退出门：停止/破坏 Architecture 进程不影响 :8932 Runtime；Runtime 挂掉时 Architecture 静态读取仍可工作。

建议提交：`feat(architecture): serve isolated disclosure MCP`。

### O4 — Account、OC Client 与路由隔离

- Account 增 `architecture` credential kind 和 `oc:architecture` scope；
- 限定签发者、撤销、suspend、ledger migration 和 secret redaction；
- Service/ingress 实现双 endpoint 准入矩阵；
- OC Client 增 architecture endpoint/token 路径与 `--surface`；
- 旧 proxy 命令默认 runtime；
- 加交叉 token 403、invalid 401、撤销立即失效测试。

退出门：不存在一个 token 同时进入两个 MCP；客户端参数不能绕过服务端准入。

建议提交：`feat(account): isolate architecture MCP credentials and client route`。

### O5 — Distribution 与 Hand profile

- capability manifest 支持两个 MCP registration，但按 profile 选择；
- 普通 Claude Code/Codex/Hermes 安装仍只有 `oc-app`；
- Architecture/Brain profile 只安装 `oc-architecture`；
- renderer 为两个目标生成不同 proxy surface；
- 安装、sync、repair、revoke、uninstall 对第二凭证保持对称；
- 不把 Architecture 正文复制进本地 plugin，继续 live MCP。

退出门：三个 Hand target 的安装 golden 都证明 profile 不混装；卸载不残留 architecture token/config。

建议提交：`feat(distribution): publish isolated architecture hand profile`。

### O6 — Brain 与 Architecture 内容

- 按 O1 ADR 恢复新的 `/brain` Prompt/Skill；
- Brain 只依赖 Architecture DisclosureAPI；
- 输出固定包含 facts/inferences/options/trade-offs/risks/verification/decision-needed；
- Provider 只在进入对应 implementation branch 后出现；
- 不恢复 search/inspect Runtime Tool；查询仍是 discover/open 渐进路径；
- 为旧目录派生 Role 名建立负向测试。

退出门：Brain 能完成一次真实架构变更分析，但 Architecture MCP tools/list 仍只有两个 query gateway，且
Agent profile 没有 Runtime MCP。

建议提交：`feat(brain): restore read-only architecture decision surface`。

### O7 — Canary、激活与文档积分

- 在独立 owner/architect credential 上 canary；
- 验证 Claude Code、Codex、Hermes 中至少目标 Brain Host 的完整渐进旅程；
- 做 token 交叉、猜 ref、调用 invoke、读 Resource、Runtime/Architecture 互相宕机等负向演练；
- 观察日志、token 消耗、启动失败和数据漂移；
- 通过 Gate 后启用生产 architecture service/profile；
- 更新 `docs/design/10-application/application.md`、`30-interfaces/mcp.md`、security、delivery、operations、
  verification 与 glossary；ADR 0123 通过 superseding/补充 ADR 明确从“暂停”进入“独立只读面已启用”。

退出门：设计文档描述已运行现状，不提前写未来；旧负向测试被新的双面合同测试替代，而不是简单删除。

## 11. 验证矩阵

### 11.1 框架/应用边界

| 断言 | 证明方式 |
|---|---|
| 两个独立 Index | 构造 identity/graph digest 测试；Architecture 不 import runtime compiled app |
| Architecture unbound | binding/schema/runtime 构造均失败 |
| Runtime 零回归 | wire-baseline、Contexture golden、OC live interface gate |
| Prompt 不串面 | 两个 Index 使用同名/不同 ref fixture，completion/open 只命中所属数据 |
| Resource 无旁路 | Architecture resources/list 为空，声明 Resource 构造失败 |
| invoke 无旁路 | tools/list 无 invoke，直接 tools/call 为 method-not-found |
| Tool 仅结构 | Architecture open/card 不含 input_schema/read_only execution facet |

### 11.2 身份矩阵

必须覆盖 hand/architecture/runner/activity/client/bootstrap/account_session/missing/invalid/revoked，并对两个
endpoint 全排列。仅测 happy path 不允许放行。

### 11.3 Distribution 矩阵

| Target/Profile | `oc-app` | `oc-architecture` |
|---|---:|---:|
| Claude Code runtime | yes | no |
| Codex runtime | yes | no |
| Hermes runtime | yes | no |
| Architecture/Brain selected host | no | yes |

若未来确需某个人类工作台同时看到两面，必须建立新的显式 profile 和风险 ADR；不能修改默认 Brain profile。

### 11.4 内容反回归

以下顶层 Role 必须保持不存在，除非未来分别证明真实产品 owner：

```text
external
operations
distribution
storage
runner
cockpit
hermes
```

测试还需证明 HandManagement/WorkExecution 归 OC App，Omnigent Session 是物理现场，Prefect 是自动执行
Provider；它们通过关系连接但不被合成一个 Runtime 超级 Role。

### 11.5 建议命令

Contexture 发布门由上游 Design 07 定义。One Creator 至少运行：

```text
uv run contexture check
uv run python -m oc_app.tests.check_application_root
uv run python -m oc_app.tests.check_single_facade_host
uv run python -m oc_app.tests.check_account_credentials
uv run python -m oc_app.tests.check_system_roles
uv run python tools/verification/check_live_agent_interface.py
python3 distribution/tests/selftest_client_mcp_bridge.py
python3 distribution/tests/selftest_credential_lifecycle.py
python3 distribution/tests/selftest_v2.py
python3 distribution/tests/selftest_native_install.py
python3 docs/adr/scripts/validate-adr.py docs/adr
```

实现时新增 architecture compile/service/auth/distribution/E2E 专项命令，并纳入统一 offline gate；真实 LLM
journey 只在组件和协议 Gate 全绿后运行。

## 12. 发布、提交与合并纪律

### 12.1 Contexture 仓库

推荐至少五个可回滚提交：

```text
test(runtime): freeze disclosure and execution wire baseline
refactor(api): separate DisclosureAPI from ExecutionAPI
feat(index): add unbound disclosure application compiler
feat(surface): add disclosure-only MCP surface
docs(release): publish Contexture 0.9 compatibility contract
```

先合并并发布/tag，再进入 One Creator O0。

### 12.2 One Creator 仓库

O0–O7 不压成一个提交；每个提交均满足 Runtime 可部署。Architecture service 在 O7 前保持 deployment
disabled。当前工作分支不是远端 master，实施者在开工前必须重新确认目标分支和两仓 clean 状态；本计划
不授权从脏工作树跨仓库 cherry-pick。

### 12.3 版本合同

- One Creator production lock 明确指向包含 ADR 018 的 Contexture 0.9.x；
- sibling path 只用于本地开发，不作为跨仓库发布顺序；
- Contexture 0.9 保留 SystemAPI/Surface/GATEWAY compatibility；
- One Creator 业务代码迁完后仍保留一条兼容 smoke，直到 Contexture 1.0 决策是否删除 facade。

## 13. 回滚与失败处理

- Contexture C1–C4 任一 Gate 失败：回滚该仓提交，One Creator 不升级。
- O0 Runtime parity 失败：回退 dependency lock，Architecture 尚未存在。
- O1/O2 数据模型失败：保留 ADR 0123 暂停，不启动服务。
- O3–O6 失败：停止/删除 Architecture service/profile/token，Runtime 无需回滚或重启。
- O7 激活后发现数据漂移：下线 Architecture MCP 并撤销 architecture credential；不以 Runtime Index 临时
  回填，也不恢复旧目录图。
- 任何 Architecture 请求能触达 Binding、Resource 或 invoke，视为 release blocker 和安全缺陷，不以
  文档警告或前端隐藏降级处理。

## 14. 明确不做

- 不共享或在线读取 Runtime Index；
- 不把 Runtime capability manifest 原样当 Architecture 数据；
- 不从目录树、Compose service 名或 vendor 来源自动造 Role；
- 不把 live health/Session/queue 固化成 Architecture 节点；
- 不新增通用 Element、ProviderNode 或 DeployedUnitNode；
- 不给 ContextNode 增加 runtime/architecture flag；
- 不在同一 MCP 通过 mode 参数切换；
- 不让 Brain 自动写 ADR、commit、push、deploy；
- 不要求所有普通 Hand 安装第二个 MCP。

## 15. 完成定义

只有同时满足以下条件，本计划才算完成：

1. Contexture 0.9 提供通过验证的 disclosure-only Application；
2. OC Runtime 在新版本上 wire 与行为无回归；
3. Architecture 数据模型经独立 One Creator ADR 接受，且不含目录派生 Role；
4. Architecture 以独立 unbound Index、进程、MCP、凭证运行；
5. Architecture/Brain Prompt 能完成真实架构分析；
6. Architecture profile 不拥有 Runtime MCP，所有执行旁路负向测试通过；
7. 三端目标安装/卸载、认证和故障隔离通过；
8. active design 文档在激活提交中更新，ADR 0123 的暂停状态得到明确后继决策；
9. 两个仓库分别形成可发布、可回滚、clean 的提交链。
