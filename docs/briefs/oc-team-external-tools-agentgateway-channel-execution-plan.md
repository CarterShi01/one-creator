# OC Team 外部工具、AgentGateway 与 Channel —— 执行计划

> **状态：已实施（2026-09-21），Cointent 真实合同已激活。** 本文保留执行顺序与验收收据；
> 目标架构和理由见
> [`oc-team-external-tools-agentgateway-channel-detailed-design.md`](oc-team-external-tools-agentgateway-channel-detailed-design.md)。
>
> 代码、部署声明、Windows/公共 MCP 合同、Cockpit、回归测试和 as-built `docs/design/` 已完成。
> Cointent 原有生产服务位于 Beijing EXPOSED 区。激活时从其 mode-0600 部署环境临时读取既有 token，
> 对公网端点执行真实 `initialize/tools/list`；secret 未进入 Git、日志、合同或 Team 声明。

---

## 0. 执行原则

1. **先拆内部边界，再接外部能力。** `goal_api` 等内部 Service 与 Channel 不分开，后面的 gateway 接入会
   继续扩大混合容器。
2. **先 cointent，后 Windows。** cointent 是远程 HTTP + Bearer Token，边界单一，适合作为第一只 canary。
3. **静态图先成立，外部可用性后叠加。** 任何外部 MCP 不可达都不能导致 OC 核心能力消失或启动失败。
4. **合同先固定，再生成 Tool。** 不从运行时 `tools/list` 动态修改正在服务的 Contexture Index。
5. **配置由声明生成。** 不长期维护一份手改 gateway route 和一份 Team binding。
6. **不长期双轨。** 一个 binding 验收完成后，删除对应 Hand 直连和旧 connector 归属。
7. **框架责任回到框架。** 如真实 schema 无法通过 Contexture 当前 Binding seam 无损表达，修 Contexture 的
   通用 Binding 扩展，不在 OC 内 monkey patch。
8. **每个 Wave 可单独回滚。** 在下一 Wave 开始前完成本 Wave 的测试和收据。

---

## 1. 本次交付物

### 1.1 代码

- 普通 `ApplicationServices` 与真正的 `OcApplicationRuntime(Channels)`；
- 内部 Service typed accessor，Goal Context 不再声明 `channel="goal_api"`；
- 可工作的 `AgentGatewayChannel`；
- `McpBinding` 声明、DTO、contract snapshot 和 Tool proxy 生成链；
- `HumanAgentCoIntent` Profile/Role；
- `windows-vps-operation` Profile/Role 及 browser/windows-ui/computer-use 子 Role；
- cointent、a-browser、a-win、a-cu 的 agentgateway target/route；
- External Tools 运行状态 projection 和 Cockpit 页面；
- 更新后的 capability manifest、role map 和 gateway config。

### 1.2 文档和运维材料

- 一篇新决策记录，明确取代“a-* 不进 gateway”和“connector 自动成为 Resource”的旧结论；
- agentgateway/cointent/Windows binding 的部署与恢复说明；
- contract 同步和 schema drift 处理说明；
- 实施完成后的 as-built `docs/design/` 更新；
- 不含 secret 的协议、部署和 UI 验收收据。

---

## 2. 开始前必须冻结的基线

### 2.1 当前代码基线

记录以下命令输出或结构化 fixture：

- `uv run contexture check`；
- Runtime MCP 的根 Role、`team` 子树和 Goal Tool schema；
- `python3 tools/architecture/generate_gateway_config.py --selftest`；
- 当前 `substrate/tool_access/gateway/config.yaml` 的 normalized digest；
- 当前 capability manifest 和 role-map digest；
- OC App 在 agentgateway 停止时能否启动、当前错误是什么；
- Cockpit System / Connections、Health、Infrastructure 的现有 contract fixture。

基线只用于比较，不复制 credential、Token 或用户内容。

### 2.2 获取四个真实 MCP 合同

对下面四个 server 执行真实 `initialize` 和 `tools/list`：

| binding | 连接特点 | 合同用途 |
|---|---|---|
| cointent | Streamable HTTP + Bearer | 第一只 canary、认证和远端错误语义 |
| a-browser | Windows bridge + 特殊 Host/route 条件 | 浏览器 schema、图片/内容返回 |
| a-win | Windows bridge，工具较多 | 完整工具目录、复杂参数和高风险 primitive |
| a-cu | Windows bridge，视觉结果 | image/content block 和长调用 |

输出经规范化后保存为 fixture，至少包含：

- protocol version；
- server info/capabilities；
- tool name、description、input schema、annotations；
- normalized digest；
- 采集时间和 target identity；
- 不含 Authorization、Cookie、IP 私密值和响应正文。

如果任一合同无法获得，不猜 Tool 名称；可以继续完成内部 Services/Channels 拆分，但不得宣称对应 Role
接入完成。

### 2.3 Contexture schema 表达能力门

在开始生成生产 Tool 前，对四份合同运行一个 spike：

1. 从 snapshot 生成临时 typed Tool；
2. 用 Contexture 正式 `TypeHintBinding` 编译；
3. 对上游 schema 与编译 schema 做规范化 equality；
4. 覆盖 `$defs`、union、array/object、required、enum、nullable、additionalProperties 等实际出现的关键词；
5. 调用无效参数，确认披露 schema 和运行校验来自同一事实。

结果二选一：

- **全部无损：** 采用生成 typed Python Tool 的应用层方案；
- **存在无法表达的合法 MCP schema：** 先在 Contexture 增加可注入/可选择的 explicit-schema Binding，补框架
  conformance tests，再继续 OC 实现。

禁止通过修改私有 `_bindings`、覆写 card、保留一个 `dict` 参数但展示另一份 schema 等方式通过此门。

---

## 3. Wave 1：拆开内部 Services 与真正的 Channels

### 3.1 目标

完成后，`goal_api`、`project_api`、`team_api`、`memory_api` 和其他内部 Application Service 都是普通
进程内依赖；Contexture 的生命周期只打开真实外部 handle。

### 3.2 结构改造

建议落点：

```text
oc_app/bootstrap/services.py          ApplicationServices（不继承 Channels）
oc_app/bootstrap/runtime.py           OcApplicationRuntime(Channels)
oc_app/capabilities/access.py         services(tool) / agent_gateway(tool) typed accessor
```

执行：

1. 从 `ApplicationServices` 移除 `Channels` 继承。
2. 从 `ApplicationServices.__init__` 移除 `configured_gateway()`；内部 Service 构造保持无网络 I/O。
3. 新建 `OcApplicationRuntime(Channels)`：
   - 构造一个 `ApplicationServices`；
   - 构造一个 `AgentGatewayChannel`；
   - `open()` 只进入真正外部 handle 的 lifespan；
   - `close()` 清理 runtime 自己的引用或后台 task。
4. `oc_app/bootstrap/application.py` 的 `channels=` 改为新 Runtime factory。
5. `build_service_host()` 从 `compiled.index.channels.services` 构造 Human HTTP API。
6. 为 Capability 提供 typed accessor，禁止继续把内部 API 摊平在 `.channels` 上。

### 3.3 Goal 和共享 Context Role

必须明确改动：

- `ContextRole.__init__(channel=...)` 改为 `service=...` 或更强类型的 resolver；
- `GoalContextRole(channel="goal_api")` 改成 Service 语义；
- `ListContext`、`ReadContext`、`WriteContext`、`AppendContext` 从 `runtime.services` 取 API；
- Goal queries/commands 从 `services(tool).goal_api` 取 API；
- HTTP Goal route 从相同 `runtime.services.goal_api` 取 API；
- 不增加 OC → OC HTTP 回调。

### 3.4 系统性迁移其他内部 API

本 Wave 不只修 Goal 的字面命名。机械迁移所有 `self.channels.*_api`、`tool.channels.*_api` 和
`compiled.index.channels.*_api`：

- Project、ProjectIntent、ProjectAdoption；
- Work、Memory、Notebook、Desk；
- Team、TeamOps；
- Account、Audit、Information；
- Hands facade、RuntimeCenter、Automation、Schedule；
- Infrastructure、Operations 和其他内部 facade。

这些对象即使内部再调用 Provider，仍然是 OC 的 Application Service；Provider 的远端 Adapter/Channel
在它自己的边界管理。

### 3.5 Wave 1 测试门

- Contexture 应用可以编译；
- MCP 与 HTTP 调同一 Goal 用例时读到同一对象图；
- Goal Context list/read/write/append 的回归测试通过；
- Runtime `open/close` 各执行一次，多次 serve 能重复打开；
- 内部 Service 构造不会访问 agentgateway；
- `rg 'channel="[a-z_]+_api"' oc_app/capabilities` 无命中；
- `rg '(self|tool)\.channels\.[a-z_]+_api' oc_app/capabilities` 无命中；
- Contexture vendor 测试不需要为了 OC 命名变化而修改。

### 3.6 回滚点

本 Wave 不改 gateway route 或 Team roster。出现回归时可整体回滚 Runtime/Service wiring，不影响当前外部
MCP 配置。

---

## 4. Wave 2：建立 `McpBinding`、合同与 Tool 生成链

### 4.1 声明模型

在 Team capability 层增加不可变 `McpBinding`，并在 Profile/子 Role 上显式组合。不要新增 Module Domain。

建议文件：

```text
oc_app/capabilities/team/external_mcp/binding.py
oc_app/capabilities/team/external_mcp/catalog.py
oc_app/capabilities/team/external_mcp/curated.py
oc_app/capabilities/team/external_mcp/contracts/*.json
oc_app/capabilities/team/external_mcp/generated/<binding>.py
oc_app/capabilities/team/external_mcp/tool.py
tools/team/sync_mcp_contract.py
```

实现约束：

- binding ID 全局唯一；
- contract 文件存在且 digest 可重复；
- Team 声明不包含 endpoint 和 secret；
- 生成文件有 source digest 和“不得手改”头；
- `--check` 模式只比较，不访问网络；
- `--sync` 才访问指定 gateway route 并更新 snapshot/generated source；
- schema normalization 规则版本化，升级规则必须显式刷新全部 digest。

### 4.2 Profile/DTO 投影

扩展以下投影链：

- `Profile` 声明；
- `ProfileDescriptor`；
- `ContextureProfileCatalog`；
- Team roster JSON；
- Distribution capability manifest；
- gateway config generator；
- role-map/compiler。

对外 DTO 只投影 binding identity、Role 所属关系、contract digest 和逻辑 route，不投影 secret。

### 4.3 修正 Resource 语义

删除 `TeamApplication.list_resources()` 中：

```python
ResourceDescriptor(name, "mcp")
```

以及所有依赖 `kind=mcp` 推导 connector/server 的下游逻辑。替代关系：

- Team Resources API 继续返回真正 Resource；
- MCP bindings 通过 Role descriptor 或专用只读 binding projection 返回；
- Distribution 从 bindings 构建 connector manifest；
- Cockpit Team 页面把 binding 显示为 Role 的技术装备，不显示成 Resource object。

### 4.4 两种暴露模式

- `native-all`：cointent、a-browser、a-win、a-cu 使用；snapshot 中全部工具生成到 Role。
- `curated`：既有 Context7/GitHub/Playwright wrapper 在本轮可继续使用；其 binding 与现有 Tool 集合一致。

本轮不要求一次性重命名所有既有 wrapper，但新的 dedicated Role 不得手写 primitive 同义 wrapper。

### 4.5 Wave 2 测试门

- duplicate binding、missing contract、digest mismatch 都在编译/检查时失败；
- snapshot → generated Tool → Contexture schema 与 snapshot 规范化相等；
- generated Tool 调用只携带固定 binding ID 和 wire tool name；
- `list_resources(kind="mcp")` 返回空，不再把 connector 当 Resource；
- capability manifest 不从 Resource 列表反推 MCP；
- 生成两次文件 byte-for-byte 相同；
- 运行时不可达不改变 Contexture Tool 数量和 ref。

---

## 5. Wave 3：实现 `AgentGatewayChannel` 与状态台账

### 5.1 替换 gateway stub

重写 `oc_app/platform/connectors/gateway.py`，或拆成清晰模块：

```text
oc_app/platform/connectors/agent_gateway/channel.py
oc_app/platform/connectors/agent_gateway/session.py
oc_app/platform/connectors/agent_gateway/status.py
oc_app/platform/connectors/agent_gateway/errors.py
```

公开最小接口：

```python
async def call(binding_id: str, tool: str, arguments: dict) -> object
async def ensure_ready(binding_id: str) -> BindingStatus
def statuses() -> tuple[BindingStatus, ...]
```

### 5.2 生命周期与并发

- 一个 Channel 对象管理所有 binding session；
- 每个 binding 独立锁，避免同一 binding 并发建立多个 session；
- 不使用一把全局锁串行化所有 Tool 调用；
- `open()` 创建共享 HTTP/MCP client 并并发 warm bindings；
- 外部不可达写入 `unavailable`，不抛出导致 OC Host 退出；
- 本地合同损坏、重复 binding 等静态错误在 compile/startup fail fast；
- background task 由 Runtime lifespan 持有并可确定取消；
- `close()` 先停重连，再关闭 session/client。

### 5.3 状态投影

建立一个应用级、内存内 `ExternalToolStatusRegistry`：

- Runtime 在构造 `ApplicationServices` 和 `AgentGatewayChannel` 前创建；
- Channel 写 observed state；
- Operations/System query 只读；
- Team bindings 和 gateway config 仍是声明事实，Registry 不复制它们；
- 重启后状态从 `declared` 重新探测；
- 不落数据库。

状态至少支持：`declared`、`warming`、`ready`、`degraded`、`unavailable`、`contract-drift`。

### 5.4 错误与重试

定义稳定错误类别：

- `binding_unknown`；
- `gateway_unavailable`；
- `target_unavailable`；
- `authentication_failed`；
- `contract_drift`；
- `tool_not_found`；
- `invalid_arguments`；
- `outcome_unknown`；
- `upstream_error`。

只自动重试只读、initialize/list 和确定性幂等调用。写请求已经发送后连接断开，一律返回
`outcome_unknown`。

### 5.5 Wave 3 测试门

- 一个 Channel 管理多个 mock route；
- 一个 route 初始化失败不影响另一个 route ready；
- gateway 全停时 OC Host 仍能服务 Goal/Project；
- 并发首次调用只建立一个 binding session；
- close 后无后台 task 泄漏；
- read-only 超时按政策重试；
- unknown-outcome write 不重放；
- schema drift 阻止调用但不删除 Tool；
- status error 不含 Authorization/token；
- Contexture lifespan 重复打开两次时 Channel 也正确打开/关闭两次。

---

## 6. Wave 4：迁移 cointent canary

### 6.1 Team Role

新增：

```text
oc_app/capabilities/team/profiles/human_agent_co_intent.py
oc_app/capabilities/team/profiles/human_agent_co_intent.md
```

采用设计文档中固定的身份：

- Role name：`HumanAgentCoIntent`；
- Hand：`CLAUDE_CODE`；
- division：`engineering`；
- model：`tc-code`；
- binding：`cointent`，`native-all`。

Profile `.md` 写完整 instructions，不把它们散落在每个 proxy Tool description 中。

### 6.2 gateway target 与认证

在 `substrate/tool_access/gateway/` 增加 cointent target 的部署声明：

- Streamable HTTP endpoint；
- Bearer Token 的 secret reference；
- OC → agentgateway 的入站认证；
- gateway → cointent 的出站 Authorization 注入；
- 日志 header redaction；
- route path 使用稳定小写 key，不以 endpoint 生成。

不得把 Token 写进 Team、contract、生成 config 的 Git 跟踪正文、测试 fixture 或 Cockpit。

### 6.3 canary 顺序

1. gateway 单独启动，验证 route initialize；
2. 经 gateway 取得 tools/list，与固定 snapshot 相等；
3. 启动 OC，确认 binding `ready`；
4. 从 Contexture `team/HumanAgentCoIntent` 打开 Tool card；
5. 调一个安全只读 Tool；
6. 调一个有明确、可清理结果的写 Tool（若 Cointent 合同提供）；
7. 停 Cointent，确认 OC core 仍可用且状态变 unavailable/degraded；
8. 恢复 Cointent，确认后台重连到 ready；
9. 用修改后的 mock tools/list 验证 contract-drift 会关闭调用。

### 6.4 Wave 4 验收

- Hand 配置中没有 cointent 直连；
- cointent Tool 只能通过 OC Team 发现；
- Role instructions 正确区分 Observation、Target Design、Implementation Context；
- gateway 和 OC 日志无 Token；
- cointent 停机不影响 OC 启动；
- Cockpit API（即使 UI 尚未完成）能返回其状态。

### 6.5 回滚

- 从 Team roster 移除新 Role；
- 关闭 cointent route；
- 保留合同 fixture 作为诊断材料；
- 不需要回滚 Goal/Project 等内部 Service wiring。

---

## 7. Wave 5：迁移 Windows VPS Operation

### 7.1 Team Role 和子 Role

新增：

```text
oc_app/capabilities/team/profiles/windows_vps_operation.py
oc_app/capabilities/team/profiles/windows_vps_operation.md
oc_app/capabilities/team/windows_tools/       # generated/native proxy declarations
```

结构固定为：

```text
windows-vps-operation
├── browser       → a-browser / native-all
├── windows-ui    → a-win / native-all
└── computer-use  → a-cu / native-all
```

Profile 元数据：

- Hand：`CODEX`；
- division：`operations`；
- model：`tc-code`。

### 7.2 gateway targets

把现有 bridge endpoint 纳入生成配置：

- a-browser：现有 browser bridge；
- a-win：现有 Windows MCP bridge；
- a-cu：现有 computer-use bridge。

特别验证：

- a-browser 所需 Host header/allowed-hosts 行为；
- Streamable HTTP session 与 bridge 超时；
- image/content block 不被 proxy 丢失；
- a-win 工具名的大小写和参数 schema 不被 gateway target prefix 改写；
- 每条 route 单 target，避免 agentgateway 自动前缀造成 contract drift。

### 7.3 全工具开放的准确含义

- snapshot 中三个 MCP 的全部 Tool 都生成并进入对应子 Role；
- a-win 的 PowerShell、Registry、Process、FileSystem 不单独分组或审批；
- gateway 可以从 snapshot 生成“精确等于当前全部工具”的 authorization rule，以防 drift 时自动新增；
- 更新 snapshot 后规则同步更新；
- route 认证、固定 target、日志清洗仍然保留。

### 7.4 删除旧归属和直连

从以下 Profile 删除 `a-browser`、`a-win`、`a-cu`：

- `dev_codex.py`；
- `code_reviewer_codex.py`；
- `office_docs_codex.py`。

同时删除 Distribution/Hand 安装链中这三个 MCP 的直接配置。不要删除 Windows bridge 或 Machine 声明；
bridge 是部署机制，Machine 是基础设施事实，只是它们不再决定 Team Role 归属。

修正 Operations 注释中“Team connector 直接落在 bridge”的过度归属描述，改成独立的部署支撑关系。

### 7.5 live canary

至少完成：

| binding | 安全 canary | 需要证明 |
|---|---|---|
| a-browser | snapshot、导航到测试页、截图 | browser context、元素引用和 image 返回 |
| a-win | Snapshot、打开测试应用、Click/Type | UIA 基本链路 |
| a-win PowerShell | 只读版本/环境查询 | 高风险工具确实可路由，不做破坏性写 |
| a-win Registry | 读取安全测试键或系统只读键 | schema 与结果透传 |
| a-win Process | 列出/查询测试进程 | process 工具可用 |
| a-win FileSystem | 在专用临时目录创建、读、删测试文件 | 有界可清理写操作 |
| a-cu | inspect screen、对测试窗口完成一次可逆点击 | 视觉内容和长调用 |

canary 不使用真实付款、主邮箱、主社交账号或不可逆业务动作。

### 7.6 Wave 5 验收

- Team 只有一个 `windows-vps-operation` owner；
- 三个子 Role 工具数与 snapshot 完全一致；
- a-win 全工具可执行，没有普通/特权目录；
- DevCodex/Reviewer/OfficeDocs 不再声明三条 connector；
- Hand 只通过 OC MCP 使用它们；
- Windows Machine 页面没有被错误改成 Team owner 页面；
- 任一 bridge 断开只影响自己的 binding。

---

## 8. Wave 6：Gateway 配置生成与部署收口

### 8.1 单一生成链

改造 `tools/architecture/generate_gateway_config.py`：

- 输入 Team `McpBinding` descriptor；
- 与 substrate target declaration 按 stable target key join；
- 生成 route、backend、认证和 authorization；
- 保留现有 static routes 的合并；
- 不从 `Resource(kind=mcp)` 或手写 Tool module 名反推 target；
- 保持 one target per route；
- 输出 deterministic YAML；
- `--check` 比较 normalized config。

### 8.2 配置版本兼容

实施时以仓库 pin 的 agentgateway 版本和实际 config schema 为准：

- 不直接照抄最新官网字段到旧 pin；
- 若升级 agentgateway，单独记录版本、breaking change、config migration 和 rollback；
- 当前 `binds`/per-route 形态可以继续使用；升级到统一 `gateways` 配置不是本需求的前置；
- runtime health 描述必须与真实 route 一致，不能继续声称不存在的聚合 `/mcp`。

### 8.3 认证与 secret custody

- OC → gateway 使用部署 secret/identity；
- gateway → cointent 使用独立 Bearer secret；
- Windows bridge 继续依赖 tailnet/ACL/firewall，并可叠加 gateway route auth；
- config generator 只写 secret reference，不读取 secret 正文；
- admin UI 不暴露到非预期网络；
- trace/debug 对敏感 header 做 redaction。

### 8.4 部署顺序

1. 生成新 config 到临时文件；
2. schema/静态检查；
3. 对每条 target 做独立 preflight；
4. 原子替换受管 config；
5. restart/reload agentgateway；
6. 对全部 route 执行 initialize/list；
7. 启动/重载 OC；
8. 检查 External Tool 状态；
9. 完成 live canary；
10. 保存不含 secret 的部署收据。

### 8.5 回滚

- 保留上一份 generated config digest 和可恢复副本；
- gateway reload 失败立即恢复上一份 config；
- OC 在 gateway 故障时仍可启动，回滚不要求停止数据库或内部 Module；
- 不用 `git reset --hard` 或删除用户本地 MCP 配置作为回滚方法。

---

## 9. Wave 7：Cockpit External Tools

### 9.1 后端 projection

通过现有 Operations/System 查询面增加只读接口，建议：

```text
GET /v1/system/external-tools
```

返回：

- observed_at；
- source 状态；
- binding ID、Role ref、target、route；
- declared/observed tool count；
- contract/observed digest；
- state；
- last initialize/success/failure；
- sanitized error 和 next retry；
- deployed unit ref（能从 Operations catalog 解析时）。

数据由查询时 join 得出，不落新表。

### 9.2 Panel 和 Web

增加：

- Panel tunnel `/api/system/external-tools`；
- TypeScript contract；
- React query key/API；
- `System / Connections / External Tools` tab；
- ready/degraded/unavailable/contract-drift 的文字与非颜色信号；
- 手动刷新只重读当前 observation，不触发 destructive repair；
- detail 展示错误、digest 和 Role 链接；
- 不显示 Token、完整 Authorization header 或敏感 arguments。

### 9.3 Team 与 System 双视角

- Team Role detail：显示“使用 cointent/a-win binding”，回答业务归属；
- System External Tools：显示 route/session/health，回答运行状态；
- Infrastructure：继续显示 gateway、bridge、deployed unit；
- Machine：继续显示机器事实；
- 不建立 Role → Machine 的伪归属边。

### 9.4 UI/E2E 验收

- 四个 binding 全 ready 时显示合同和最近成功；
- 一个 binding unavailable 时，其余三个不受影响；
- contract-drift 与 unavailable 文案可区分；
- API 失败显示不可达，不显示“0 个工具”；
- 键盘和窄屏可进入每个 binding detail；
- 页面无 secret；
- System E2E 记录真实网络请求和 authority source。

---

## 10. Wave 8：清理、生成物与最终设计文档

### 10.1 删除旧路径

- 删除 `UnreachableGateway` 作为配置成功时的永久实现；未配置时保留 typed unavailable 状态而非假 client；
- 删除 connector → `Resource(kind=mcp)` 投影；
- 删除 a-* 从 gateway 排除的 selftest/注释；
- 删除三个旧 Profile 的 a-* connector；
- 删除 Hand 侧 cointent/a-* 直接 MCP 物化；
- 删除与新 binding projection 重复的 manifest 推导；
- 清理 `ApplicationServices(Channels)` 和 `channel="goal_api"` 术语。

### 10.2 重生成

- agentgateway config；
- MCP contract/generated proxy files；
- capability manifest；
- Contexture MCP Role Map；
- Cockpit contract fixtures；
- design index。

所有生成器必须有 `--check` 或等价 drift gate。

### 10.3 更新 as-built design docs

只写最终实际实现，不复制本计划中的未来语气。至少更新：

| 文档 | 最终必须写入 |
|---|---|
| `10-application/composition.md` | Runtime、Services、Channels 的真实类和启动路径 |
| `10-application/capabilities.md` | `McpBinding`、Tool contract、proxy Binding |
| `20-modules/collaboration.md` | 两个新 Role、Resource 与 binding 边界 |
| `30-interfaces/mcp.md` | Hand → OC → gateway → leaf MCP 链路 |
| `30-interfaces/cockpit.md` | External Tools 页面与查询合同 |
| `40-runtime/integrations.md` | Channel/agentgateway/MCP server 分工 |
| `70-operations/observability.md` | 状态机、drift、错误和诊断 |

同时检查并修正：

- `docs/design/30-interfaces/mcp-role-map.md`；
- gateway/runtime README；
- Windows VPS runbook 中要求 Hand 直连 a-* 的过时步骤；
- Operations declarations 中把 a-* 当 Team connector 直接归属 bridge 的注释；
- ADR 0060 的后续 superseding decision/provenance。

最后运行文档索引和校验；目标设计中未落地的建议必须从 current design 删除。

---

## 11. 总体验证矩阵

| 层 | 验证 | 必须证明 |
|---|---|---|
| 静态 | imports、bindings、contracts、generated drift | 声明唯一、无 secret、可重复生成 |
| Contexture compile | check/list/inspect/schema | 静态树稳定，schema 准确 |
| 内部应用 | Goal/Project/Team/Memory tests | Service 不经过 Channel，MCP/HTTP 同对象图 |
| Channel unit | lifecycle、并发、重连、错误 | 一个 manager、多 binding、无泄漏 |
| Gateway contract | config check、auth、initialize/list/call | 路由和认证真实生效 |
| Live MCP | cointent + Windows canary | 四个 leaf 端到端可用 |
| Failure | stop leaf、stop gateway、schema drift | OC core 可用，状态准确，不误报空 |
| Distribution | client manifest/install | Hand 只接 OC，不直连四个 leaf |
| Cockpit | API/UI/E2E | External Tools 可诊断且无 secret |
| Documentation | design validator、活锚点 | as-built 与代码一致 |

---

## 12. 最终验收清单

### 内部边界

- [x] `ApplicationServices` 不继承 `Channels`。
- [x] `goal_api` 等内部 API 通过 `runtime.services` 直接调用。
- [x] Goal Context 不再使用 `channel="goal_api"`。
- [x] HTTP 与 MCP 复用同一 Application Service，不回调本机 REST。
- [x] 只有真正外部生命周期 handle 进入 Runtime Channel 生命周期。

### Team 与 Tool

- [x] `team/HumanAgentCoIntent` 存在并带完整 instructions。
- [x] `team/windows-vps-operation` 下只有 browser/windows-ui/computer-use 三个执行面。
- [x] 三个 Windows MCP 的全部原生 Tool 都按真实合同可发现；无破坏性 live write canary。
- [x] a-win 没有普通/特权目录或审批分层。
- [x] 普通 primitive 没有被手工改成同义 OC wrapper。
- [x] a-* 不再归属于 DevCodex/Reviewer/OfficeDocs。

### Binding 与 Resource

- [x] `McpBinding` 有固定合同、route、target 和 digest。
- [x] Team/contract 不含 endpoint secret。
- [x] `list_resources()` 不再产生 `kind=mcp`。
- [x] Windows Operation Role 与 Windows Machine 没有伪归属。

### Gateway 与 Channel

- [x] `AgentGatewayChannel` 替代 stub。
- [x] Context7、GitHub、Playwright、cointent、a-browser、a-win、a-cu 都有固定 binding、合同和 gateway route。
- [x] Cointent 使用真实 Bearer 合同生成四个原生 Contexture Tool 和 binding route。
- [x] Hand 不直接配置这四个 MCP。
- [x] OC → gateway Bearer 拒绝/通过路径已验证；GitHub/Cointent backend secret 都只在 gateway 部署引用。
- [x] gateway → Cointent 的生产 live 验证已完成并记录于本节收据。
- [x] session、重连和状态在一个 Channel manager 中管理。
- [x] 外部故障不阻止 OC core 启动。
- [x] unknown-outcome write 不自动重放。
- [x] contract drift 会关闭对应 binding 调用。

### Channel 使用纪律

- [x] 新依赖分类测试/文档覆盖进程内、集中 MCP、Hand-local MCP、非 MCP 长连接和普通 HTTP 五类。
- [x] MCP server 保留 Tool 业务实现和领域错误，agentgateway 不承载业务逻辑。
- [x] agentgateway 只承担 route/auth/policy/proxy/telemetry。
- [x] 专用非 MCP Channel 只在存在共享连接生命周期时建立。
- [x] Tool 不直接保存远端 URL、Token 或连接池。

### Cockpit 与文档

- [x] System / Connections 有 External Tools。
- [x] 页面区分 ready/degraded/unavailable/contract-drift。
- [x] 页面和日志不泄露 secret。
- [x] current `docs/design/` 已按实际代码校准。
- [x] 本计划已标记实施结果，不再被当作当前事实源。

### As-built 收据

- Runtime：`OcApplicationRuntime(Channels)` 只托管 lifecycle-aware gateway；`ApplicationServices` 是普通对象图。
- 合同：Cointent 4、a-browser 12、a-win 19、a-cu 9、Context7 2、Playwright 12、GitHub 15 个 wire tools 均有冻结
  snapshot、digest 和生成代理。GitHub 保留 20 个稳定 OC typed tools，并把 `owner/name`、合并后的 read/write
  method 与 Actions 参数显式翻译到官方 v1.12.2 合同。
- 框架：Contexture 新增通用 `ExplicitSchemaTool`，原样保留 JSON Schema（包括
  `additionalProperties: false`），没有把框架缺口塞进 OC 应用层。
- 网关：生成配置通过 pinned agentgateway schema；每个 binding 单 target、固定 route、入站 bearer 和
  合同精确 allow-list。Context7 的真实 initialize/list 已通过，未认证请求被拒绝。GitHub 原先无承载服务的
  known-gap 已关闭：core 部署官方 Streamable HTTP leaf，镜像按 digest 固定，PAT 由 agentgateway 仅向该 target
  注入；当前环境无 PAT，因此完成 stdio 合同采集和 HTTP 401 fail-closed 证明，不伪造 live-ready 收据。
- 状态：启动 warm-up 有界且非致命；每 binding 独立 session/queue/backoff；只读调用至多重试一次，
  结果未知的写不重放；工具合同 drift fail closed。
- 产品：`GET /v1/system/external-tools`、Panel tunnel 和 System/Connections/External Tools 已落地，桌面与
  mobile layout 均有自动化覆盖。
- 分发：能力 manifest 只给 Hand 物化 OC App/Architecture 两个产品 MCP；leaf endpoint 不再进入 Hand。
- 验证：最终 `agent_interface_gate.py offline` 从 11/11 产品旅程、Contexture 73/58/333 编译、模块与
  vertical ownership，一直通过到 source locks、34 项 startup catalog、generated runtime 和 repository
  hygiene；七份 MCP snapshot/generated proxy 的确定性与 schema equality 逐份通过。Contexture 上游补丁的
  499 项测试、Panel 28 项测试、Cockpit lint/build 和 External Tools layout contract 也分别通过。
- Cointent 采集：生产端点返回协议 `2025-11-25`、server `cointent/0.14.0` 和四个 Contexture 原生工具；
  snapshot digest 为 `sha256:02b145d13964fdf97d91a6392e1253a09daf9c888156e27ca0d8bb6ebd440246`。
- Cointent live：2026-09-21 从干净的 `master@921195d0` 定向替换 `oc-app` 与 `oc-agentgateway`；未认证
  initialize 被 `401` 拒绝，经 `OC_GATEWAY_TOKEN` 初始化 `/bindings/cointent` 后精确观测到四个合同工具，
  `contexture_discover` 只读调用成功。`GET /v1/system/external-tools` 将 `team/HumanAgentCoIntent` 报告为
  `ready`，声明/观测工具数均为 4、`error=null`。验证过程未输出任何 token 或响应正文。
- 故障修正：首次替换暴露 agentgateway 1.3.1 会因另一个 binding 的空 `backendAuth` key 退出；Compose
  现在为所有未配置的可选 backend credential 注入非 secret、必然无效的 fail-closed sentinel，使该 leaf
  单独 unavailable 而不拖垮共享网关，并由离线回归测试守住此行为。

---

## 13. 停线条件

遇到以下情况必须停止当前 Wave，不得自行发明兼容层：

- 无法取得真实 MCP `tools/list`；
- Contexture 编译 schema 与上游 schema 无法无损对齐；
- agentgateway pin 不支持所需认证或 content block；
- a-browser Host header 无法通过 gateway 正确代理；
- gateway 修改导致现有 Context7/GitHub/Playwright route 回归；
- Windows live canary 会触碰不可逆真实账号或数据；
- 实现需要把 Machine 与 Team Role 合并才能继续；
- 需要把 secret 写进版本控制才能启动。

停线时应保留已通过 Wave 的改动与证据，报告精确阻塞条件，再决定升级 agentgateway、增强 Contexture 或
调整部署；不能用应用层旁路把架构边界重新混回去。
