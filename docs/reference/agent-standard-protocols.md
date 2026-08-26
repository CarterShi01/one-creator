---
doc: reference
title: "三大 agent 标准协议 — Agent Skills · MCP · A2A(架构 + 字段 schema 学习文档)"
sources:
  - https://agentskills.io/specification
  - https://modelcontextprotocol.io/docs/learn/architecture
  - https://a2a-protocol.org/latest/specification/
last_reconciled: "2026-07-28"
---

# 三大 agent 标准协议:Agent Skills · MCP · A2A

> **为什么有这篇**:OC 的 `resources.yaml` 把 `skill/mcp/cli/cc-plugin/toolset` 压成一个自造的 `kind` 枚举。
> 但业界**真正的标准只有三个,且各管一层、互补不竞争**。本文从官方规范学清这三个协议的**架构 + 字段**,
> 作为 OC 字段对齐的权威依据(对齐判据见 §4/§5)。**它们不是一个枚举的三个值,是三个独立协议。**

## 0. 一页全景:三协议各在 agent 栈的哪一层

| 协议 | 管什么(一句话) | 单元 | 谁 ↔ 谁 | 形态 |
|---|---|---|---|---|
| **Agent Skills** | 给**单个 agent** 注入"专长/操作手册" | 一个 `SKILL.md` 文件包 | 注入进 agent 自身 | **内容**(prompt-ware,文件)|
| **MCP** | agent **连接外部工具/数据** | 一个 MCP **server**(暴露 tools/resources/prompts)| agent(client)↔ 外部服务(server)| **连接协议**(JSON-RPC,client-server)|
| **A2A** | agent **之间互操作** | 一个 **AgentCard**(描述一个 agent)| agent ↔ agent | **互操作协议**(发现 + 任务协作)|

**关键认知**:
- Skill 是**装进**一个 agent 的东西(能力本体,内容件);
- MCP 是一个 agent **往外连**工具的线(服务件,持指针);
- A2A 是**描述一个 agent 本身**对外长什么样(身份/能力面)。
- → 三者是**正交的三层**。OC 把它们和 cli/toolset 一起塞进一个 `kind` 枚举,是把"内容 / 连接 / 身份"三个不同维度强压成一维。

---

## 1. Agent Skills 协议(SKILL.md)

**scope**:一个 skill = 一个目录,核心是 `SKILL.md`(YAML frontmatter + Markdown 正文)。把"领域专长 / 操作手册"以**文件**形式注入 agent。标准托管在 [agentskills.io/specification](https://agentskills.io/specification)(Anthropic 开源,anthropics/skills)。

### 目录结构
```
skill-name/
├── SKILL.md          # 必需:metadata + 指令
├── scripts/          # 可选:可执行代码
├── references/       # 可选:按需加载的详细文档
└── assets/           # 可选:模板/图片/数据
```

### frontmatter 字段(完整)
| 字段 | 必需 | 约束 |
|---|---|---|
| `name` | ✅ | ≤64 字符;仅小写字母/数字/连字符;不可首尾连字符、不可连续 `--`;**须等于父目录名** |
| `description` | ✅ | ≤1024 字符,非空;**说清"做什么 + 何时用"**(含触发关键词)——用于动态加载/触发 |
| `license` | — | 许可名或捆绑的 license 文件引用 |
| `compatibility` | — | ≤500 字符;环境要求(目标产品/系统包/网络访问等)|
| `metadata` | — | **任意 string→string 映射**(author/version 等;spec 外的额外属性放这)|
| `allowed-tools` | — | 空格分隔的预批工具串(如 `Bash(git:*) Read`)。**实验性** |

### 渐进式披露(progressive disclosure)—— 这是 Skill 的设计核心
1. **metadata**(~100 tokens):所有 skill 的 `name`+`description` 启动时全加载(供触发判断)。
2. **instructions**(建议 <5000 tokens):激活某 skill 时才加载整个 `SKILL.md` 正文。
3. **resources**(按需):`scripts/`/`references/`/`assets/` 里的文件,用到才读。

> 对 OC 的直接映射:`resources.yaml` 里 `kind: skill` 的条目 = 一个 Agent Skills 包;OC 的 `description` ↔ skill 的 `description`(触发面)。**这是真对齐的一块。**

---

## 2. MCP 协议(Model Context Protocol)

**scope**:标准化 agent ↔ 外部工具/数据 的连接。Anthropic 开源(2024-11),JSON-RPC 2.0。规范:[modelcontextprotocol.io](https://modelcontextprotocol.io/docs/learn/architecture)。

### 架构:client-host-server + 两层
- **角色**:**Host**(AI 应用,如 Claude Code)→ 为每个 server 建一个 **Client** → 连一个 **Server**(暴露上下文)。一个 host 可连多个 server(各一个 client,专用连接)。
- **两层**:
  - **Data layer**(内层):JSON-RPC 2.0 —— 生命周期管理(initialize/能力协商)+ **三类 primitives** + notifications。
  - **Transport layer**(外层):通信机制 + 鉴权。

### Transport(两种)
| transport | 用途 |
|---|---|
| **stdio** | 本地进程(同机),无网络开销,通常 1 server : 1 client |
| **Streamable HTTP** | 远程 server,HTTP POST + 可选 SSE;支持 bearer/API-key/OAuth(推荐 OAuth)|

### 三类 Server Primitives(MCP 的核心)
| primitive | 是什么 | 发现/调用方法 |
|---|---|---|
| **Tools** | 可执行函数(AI 调用来做动作:文件/API/DB)| `tools/list` 发现 · `tools/call` 执行 |
| **Resources** | 数据源(给 AI 上下文:文件内容/记录)| `resources/list` · `resources/read` |
| **Prompts** | 可复用模板(系统 prompt / few-shot)| `prompts/list` · `prompts/get` |

**Tool 定义字段**(`tools/list` 返回的每个 tool):
| 字段 | 说明 |
|---|---|
| `name` | server 命名空间内唯一标识(执行主键)|
| `title` | 人类可读显示名 |
| `description` | 做什么/何时用 |
| `inputSchema` | JSON Schema,定义入参(类型校验)|
| `outputSchema` | (可选)结构化输出 schema |
| `annotations` | (可选)行为提示(如 readOnly/destructive)|

**Resource 定义字段**:`uri`(必需,标识)· `name` · `title` · `description` · `mimeType` · `annotations` · `size`。
**Prompt 定义字段**:`name` · `title` · `description` · `arguments[]`。

### Client Primitives(server 反向请求 client)
- **Sampling**(`sampling/createMessage`):server 借 client 的 LLM 推理(保持模型无关)。
- **Elicitation**(`elicitation/create`):server 向用户要补充输入/确认。
- **Logging**:server 发日志给 client。

> 对 OC 的直接映射:`resources.yaml` 里 `kind: mcp` = 一个 MCP server;OC 的 `transport`(http/stdio)↔ MCP transport;`endpoint` ↔ server URL。**这块也真对齐**。但 OC 在 server 级收窄之外,工具级收窄要用 `tools/list` 过滤(见 gateway mcpAuthorization)。

---

## 3. A2A 协议(Agent2Agent)

**scope**:不透明 Agent 之间的互操作(发现 + 有状态任务协作)。开放协议(a2aproject/A2A),
本文对齐 **A2A 1.0**;规范真相是官方 `a2a.proto`,文档/schema/SDK 均为派生物。
规范:[a2a-protocol.org](https://a2a-protocol.org/latest/specification/)。

### 架构
- **发现**:每个 agent 发布一张 **AgentCard**(JSON 文档:身份 + 能力 + 端点 + 鉴权),client 据此发现并配置交互。
- **协作 nouns**:`AgentCard`、`AgentSkill`、`Task`、`Message`、`Part`、`Artifact`、`Extension`。
- **任务生命周期**:Message(请求)→ **Task 或直接 Message**;Task 有状态并产 Artifact,支持 polling/
   streaming/push notification。
- **三层规范**:canonical data model → abstract operations → JSON-RPC/gRPC/HTTP+JSON bindings。

### AgentCard 1.0 字段(描述“一个 Agent 对外长什么样”)
| 字段 | 类型 | 必需 | 说明 |
|---|---|---|---|
| `name` | string | ✅ | agent 标识/显示名 |
| `description` | string | ✅ | 人类可读描述 |
| `supportedInterfaces` | AgentInterface[] | ✅ | 按偏好排序的 URL + binding + protocolVersion + tenant? |
| `provider` | AgentProvider | — | 运营方信息 |
| `version` | string | ✅ | agent 实现版本 |
| `documentationUrl` | string | — | 文档链接 |
| `capabilities` | AgentCapabilities | ✅ | 支持的可选特性 |
| `securitySchemes` | map | — | 支持的鉴权方案 |
| `securityRequirements` | object[] | — | 默认鉴权要求 |
| `defaultInputModes` | string[] | ✅ | 可接收 MIME types |
| `defaultOutputModes` | string[] | ✅ | 可产出 MIME types |
| `skills` | AgentSkill[] | ✅ | agent 的能力发现面 |
| `signatures` | AgentCardSignature[] | — | JWS 签名 |
| `iconUrl` | string | — | 显示图标 |

### AgentSkill 字段(AgentCard 里的能力项)
| 字段 | 类型 | 必需 | 说明 |
|---|---|---|---|
| `id` | string | ✅ | 唯一 skill 标识 |
| `name` | string | ✅ | 人类可读名 |
| `description` | string | ✅ | 完成什么 |
| `tags` | string[] | ✅ | 发现用分类标签 |
| `examples` | string[] | — | 用法示例 |
| `inputModes` | string[] | — | 接收内容类型(覆盖默认)|
| `outputModes` | string[] | — | 产出内容类型 |
| `securityRequirements` | object[] | — | skill 级鉴权 |

### AgentCapabilities 字段
`streaming`(bool)· `pushNotifications`(bool)· `extendedAgentCard`(bool)·
`extensions`(AgentExtension[])。

### 辅助对象
- **AgentProvider**:`organization`(✅)· `url`(✅)。
- **AgentInterface**:`url`(✅)· `protocolBinding`(✅)· `protocolVersion`(✅)·
   `tenant`(可选不透明路由标识)。
- **securitySchemes**(继承体系):`APIKey`(in/name)· `HTTP`(scheme: basic/bearer)· `OAuth2`(flows/scopes)· `OpenIdConnect`(openIdConnectUrl)· `MutualTLS`。

### Task(有状态工作对象)

| 字段 | 必需 | 语义 |
|---|---|---|
| `id` | ✅ | 服务端生成的唯一 Task ID;client 不得拿自造 ID 创建 Task |
| `contextId` | — | 关联多个 Task/Message 的上下文 |
| `status` | ✅ | `TaskStatus{state,message?,timestamp?}` |
| `artifacts` | — | 正式输出;结果不应塞普通 Message |
| `history` | — | 可裁剪 Message 历史,不能当可靠事件总线 |
| `metadata` | — | 扩展槽 |

TaskState 1.0:

```text
TASK_STATE_UNSPECIFIED · TASK_STATE_SUBMITTED · TASK_STATE_WORKING
TASK_STATE_INPUT_REQUIRED · TASK_STATE_AUTH_REQUIRED · TASK_STATE_COMPLETED
TASK_STATE_FAILED · TASK_STATE_CANCELED · TASK_STATE_REJECTED
```

协议说明中的 `SUBMITTED/WORKING/...` 是去掉 `TASK_STATE_` 的可读简称;ProtoJSON 不接受简称。

**终态不可重启。** 修订、重试、follow-up 新建同 `contextId` 的 Task,并通过
`referenceTaskIds` 引用旧 Task。并行 Task 可共享 context。

### Message / Part / Artifact

- `Message`:messageId(创建方生成)+contextId?/taskId?/role+parts+metadata?+referenceTaskIds?。
- `Part`:恰好一种 `text|raw|url|data`,可附 filename/mediaType/metadata。
- `Artifact`:artifactId+parts,可带 name/description/metadata/extensions;是 Task 输出而非聊天状态。

### Core operations

| 抽象操作 | HTTP+JSON 绑定 |
|---|---|
| Send Message | `POST /message:send` |
| Send Streaming Message | `POST /message:stream` |
| Get Task | `GET /tasks/{id}` |
| List Tasks | `GET /tasks`(cursor pagination) |
| Cancel Task | `POST /tasks/{id}:cancel` |
| Subscribe to Task | `POST /tasks/{id}:subscribe`(SSE) |

Task 更新可以 polling/streaming/push;事件顺序不得重排。所有 Get/List/Cancel/Subscribe 都必须
先按认证 caller scope 裁剪,无权访问与不存在不得泄漏差异。

### Message 还是 Task

- 简单、当场、无状态交互 → 直接 Message;
- 长时、可中断、需输入/授权、需跟踪产物 → Task;
- Hybrid Agent 可先用 Message 协商 scope,接受后再生成 Task。

这与 OC “单人当场不付协调税,跨时间/跨 Agent 才建 Task”完全同构。

### Extension(OC 定制只能走这里)

A2A Extension 用版本化 URI 标识,在 AgentCard capabilities 声明,请求通过 `A2A-Extensions`
协商。硬约束:

1. 不修改 core data structure;
2. 不给 enum 增值;
3. 自定义属性放 core object 的 `metadata[extension-uri]`;
4. 新 substate 应用 core state + metadata 表达;
5. breaking change 必须换 URI 版本。

> 对 OC 的直接映射有**两半**:Team roster 可投影 AgentCard(谁能做)；只有真实远端独立 Task authority
> 出现时，agentgateway worker lane 才映射 Task/Message/Artifact(如何跨 authority 协作)。本地工作仍由
> OC App 的 WorkItem/WorkPlan/Run authority 持有。MCP 负责 Agent 调用 OC App/工具，不是 A2A 的替代 binding。

---

## 4. 三者关系(对齐判据)

| 维度 | Agent Skills | MCP | A2A |
|---|---|---|---|
| 层 | agent **内**(注入专长)| agent **往外连工具** | agent **对外身份/互操作** |
| 单元 | SKILL.md 文件包 | MCP server | AgentCard + Message/Task/Artifact |
| 本质 | 内容(prompt-ware)| Agent 使用工具/资源 | Agent 对等发现与有状态协作 |
| OC 对应 | Contexture Role/Skill 资源 | OC App MCP facade 与外部 MCP 资源 | Team AgentCard + 按需远端 A2A lane |
| 共同字段 | name, description | name, description, inputSchema | Agent/Skill 描述 + Task 协议 |

**三协议的共性**:都有 `name` + `description`(自然语言触发/发现面)。差异在**单元和方向**:skill=内容包、mcp=连接端点、a2a=agent 名片。

---

## 5. 对 OC 的启示(为什么 `kind` 枚举是自造的)

1. **`kind: [skill, mcp, cli, cc-plugin, toolset]` 是 OC 自造的判别联合**,不是任何协议的字段。它把三个正交协议(+ cli/toolset 两个非标准项)压成一维枚举。值里**引用**了标准(skill/mcp),但**枚举本身不是标准**。
2. **真正对齐的部分**:
   - `kind:skill` 条目 ↔ **Agent Skills**(SKILL.md);OC `description` ↔ skill `description` ✅
   - `kind:mcp` 条目 ↔ **MCP server**;OC `transport`/`endpoint` ↔ MCP transport/URL ✅
   - roster `descriptor` ↔ **A2A AgentCard**(角色面)✅
   - 真实远端 authority ↔ **A2A Task/Message/Artifact**；本地 Hermes Card 不套 A2A wire ✅
3. **不对齐 / 自造的部分**:
   - `cli` / `toolset`:**不在任何协议里**——是 OC/Hermes 本地概念(命令行二进制 / Hermes toolset)。它们是"执行底座提供的本地能力",不是 skill/mcp/a2a。
   - `cc-plugin`:Claude Code 的 plugin bundle(CC 专属打包),也不是这三协议——是**一只手(CC)的分发格式**。
   - 把这五个并列成 `kind` 枚举 = 混了"标准协议资源(skill/mcp)" + "本地底座能力(cli/toolset)" + "单手分发格式(cc-plugin)"三类不同东西。
4. **仍待实施的对齐**:
   - 是否把 `kind` 拆成"它属于哪个标准协议"(skill→Agent Skills / mcp→MCP)+ 单独标"本地底座(cli/toolset)"和"手分发格式(cc-plugin)"?
    - 接入真实远端 A2A authority 时，adapter pin 官方 proto/SDK release、生成类型并过 conformance；
       在此之前不为“对齐标准”预建本地 Task Store；
   - 工具级收窄(MCP)已按 `tools/list` 过滤对齐(gateway mcpAuthorization)。

## 关联
- 落地映射 / 字段去留:`docs/design/50-delivery/delivery.md`(资源模型)。
- 本文是**学习/权威参考**,不是 OC 设计决策;OC 怎么对齐这三协议的决策另见 resource-model + ADR。
