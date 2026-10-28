> ⚠️ **历史调研档：** 本文记录 2026-10-28 对 Muse Personal Agent、Muse Connector
> Platform、MCP 接入、申请主体与审核要求的阶段性核实。它不是现行设计或实施授权；Meta 的产品、地区、
> 申请和审核政策可能继续变化。当前不提交 Connector、不修改 OC 运行面，也不依据本文承诺 Meta 会批准。

# Muse 作为 OC 日常入口：Connector、MCP 与审批准备度调研

- **记录日期：** 2026-10-28
- **状态：** 已调研，明确延后
- **本轮决定：** 产品、主体与安全材料成熟前不申请、不实施
- **目标形态：** `用户 → Muse Personal Agent → OC Connector → OC MCP → OC`
- **相关方向备忘：** [常驻 Agent 优先的 OC 产品方向](resident-agent-first-product-direction-2026-10-27.md)

## 1. 结论摘要

1. **Muse Personal Agent 支持以 MCP 作为 Connector 的后端协议。** Meta 官方资料明确说明，
   Connector 可以通过 API 或 MCP server 把第三方服务带入 Muse 对话。
2. **支持 MCP 不等于个人用户可以像 Codex 一样粘贴任意 MCP URL。** 截至记录日，公开资料只描述
   `提交 Connector → Meta 审核 → 在 Settings > Connectors 中发现和启用`；没有找到面向普通个人账号的
   任意私有 MCP 自助添加入口，也没有找到公开的 unlisted/private Connector 分发保证。
3. **Connector 与 MCP 不是同一层。** MCP 是 Muse 与 OC 通信的协议；Connector 是包含产品身份、认证、
   工具权限、用户授权、文档、隐私、安全审核和目录分发的完整应用包装。一个 Connector 可以使用 MCP，
   也可以使用普通 API。
4. **获批意味着“Meta 审核通过的第三方 Connector”，不等于 Meta 官方开发、投资、合作或背书。**
   Meta 条款明确不提供排他权，并禁止开发者虚构官方关联或背书；Meta 可以批准竞品、重新审核、暂停或
   移除 Connector。Featured 还是独立的编辑决策。
5. **公开规则没有写死必须是有限公司，但申请明显要求可验证的业务/组织主体。** 入口要求 work email，
   指南要求组织及申请权限验证、产品网站、品牌、隐私与产品条款、支持和安全联系人。纯私人项目能否以
   个人/个体经营者身份通过，官方公开资料没有给出确定答案。
6. **审核是实质性的。** 官方流程包括综合风险评估、逐工具审核和端到端 QA；还要求最小权限、传输与
   静态加密、用户数据隔离、凭据保护、撤权与删除、安全事件响应、测试账号和可复现的失败处理。
7. **OC 的协议基础已经存在，但当前完整能力面不适合原样送审。** 公网 MCP 可达且无凭据时正确返回
   `401`；但完整 Runtime MCP 是面向受信 Hand 的渐进式通用能力入口，写能力和间接执行范围较广。
   未来应做审核友好的窄投影、独立 principal、最小权限和清晰工具分类，而不是把整个 OC 工具树交给 Muse。
8. **现在不做是正确选择。** 当前收益主要是战略入口和先发经验，代价却包含主体认证、公开政策材料、
   安全工程、审核维护和供应商依赖。等 One Creator 产品边界、主体、用户价值和生产安全面成熟后再启动。

## 2. 研究问题与证据边界

本轮只回答以下问题：

1. Muse Personal Agent 是否支持 MCP？
2. 普通个人是否可以直接添加私有 MCP？
3. Connector 与 MCP 的关系是什么？
4. Connector 获批代表什么，能否形成“占坑”？
5. 是否必须有公司或组织背书？
6. Meta 会进行什么审核，尤其是安全审核？
7. OC 距离可提交 Connector 还缺什么？
8. 什么条件满足后才值得重启这项工作？

证据分三类：

- **Meta 官方资料：** Muse Connector Platform 首页、指南、条款、Meta 开发者公告与 Muse 产品公告。
- **OC 当前仓库：** Runtime MCP、安全边界、Resident Provider 设计与既有 Muse 方向备忘。
- **一次性运行探测：** 2026-10-28 从当前工作环境对 OC 公网 MCP 做无凭据只读探测。探测只证明当时
  的可达与 HTTP 行为，不等于生产 SLA 或 Meta 已能完成端到端连接。

不使用电商卖家的售后说明作为产品或合规证据；购买账号的地区、恢复权和封禁风险也不能替代 Meta 官方
申请资格。

## 3. 四个容易混淆的对象

| 对象 | 是什么 | 谁控制 | 与 OC 的关系 |
|---|---|---|---|
| Muse Personal Agent | Meta 托管的日常个人 Agent、对话入口和 Secure VM | Meta | 未来日常入口 |
| Muse Connector | Muse 内可发现、授权和调用的第三方应用集成 | Meta 审核；开发者运营 | 包装 OC 的用户级接入 |
| MCP | Agent 与工具服务交换能力描述和调用的协议 | 协议双方 | Muse Connector 到 OC 的一种传输/工具协议 |
| Muse Code / Meta Model API | 编码 Agent 与模型推理产品 | Meta；本地或 API 客户端使用 | 可作为 Code Agent/模型后端，但不是 Muse Personal Agent 主聊天 |

目标不是在 Windows VPS 上“部署 Muse”，也不是把 Muse 模型塞进 OC inference router。目标是让 Meta 云端
的 Muse Personal Agent 以已批准 Connector 的身份调用 OC：

```text
用户
  │ 日常对话、提醒、长期目标
  ▼
Muse Personal Agent（Meta 云端）
  │ Connector 的身份、权限、审批与发现层
  ▼
One Creator Connector
  │ MCP（或 API；目标方案优先复用 MCP）
  ▼
OC Runtime MCP
  ├─ Project / Goal / Task
  ├─ Document / Context / Artifact
  ├─ Permission / Approval / Audit
  └─ 后续经 OC 委托 Code Agent
```

## 4. Muse 是否支持 MCP，个人能否直接添加

### 4.1 已确认：Muse Connector 支持 MCP

Meta 的开发者公告明确写明，Meta AI/Muse Connector 可以把服务通过 API 或 MCP server 接入对话；Connector
指南也要求提交 API 或 MCP 文档、端点、认证、输入输出、权限、副作用、错误与限流说明。因此“ Muse 不支持
MCP”是错误结论。

### 4.2 未发现：普通账号任意粘贴私有 MCP

截至记录日，官方公开流程是：

```text
描述产品 → 提交审核 → 功能/安全/法律与 E2E 审核
→ 审核通过 → 出现在 Muse Connector 目录和 Settings > Connectors
```

公开资料没有说明普通 Muse 用户可以像 Codex、Claude Code 等本地客户端一样修改配置并直接添加任意远程
MCP；也没有承诺个人开发者能创建只对自己可见、免审的 private/unlisted Connector。

这一区别来自产品边界，而不是 MCP 技术限制：本地 Code Agent 的 MCP 配置由用户控制；Muse Personal Agent
运行在 Meta 托管环境，第三方工具会处理用户数据并代表用户行动，Meta 因而把接入放进 Connector 审核与
权限体系。

### 4.3 当前可用的临时替代

产品尚未申请 Connector 时，可以让 Muse 通过自身浏览器使用 OC Cockpit，验证“以 Muse 为日常入口”的交互
价值。它不需要 Connector 审批，但有明显限制：

- 网页选择器、登录态和页面改版比 typed MCP 脆弱；
- 权限与副作用不如工具合同清晰；
- 很难提供可靠的幂等、状态确认和结构化错误；
- 不应发展成长期生产集成，也不应使用 Computer Use 绕过 Connector 审核。

因此网页路径只可作为低频体验验证，不是正式接入方案。

## 5. Connector 与 MCP 的准确关系

可以把两者理解为“应用”与“通信协议”：

| 层 | Connector 负责 | MCP 负责 |
|---|---|---|
| 产品 | 名称、品牌、用途、目录发现、用户说明 | 不负责 |
| 身份 | 用户连接、OAuth/API key、scope、撤权 | 承载认证后的协议调用，不决定申请资格 |
| 权限 | Read/Write/Sensitive Write 分类、Muse HITL | 发布工具 schema 和执行调用 |
| 安全 | 数据处理声明、隐私、审计、事件响应 | 结构化能力发现与调用，不替代运营合规 |
| 分发 | 提交、审核、上线、发现、下架 | 不负责 |
| 运行 | 选择何时允许 Muse 调用哪些能力 | 在 Muse 与 OC 之间传输请求和结果 |

所以最终形态不是“Connector 或 MCP 二选一”，而是：

```text
OC Connector = 产品与治理包装 + 认证/授权 + 经过审核的工具范围 + MCP 后端
```

## 6. 获批是否等于“官方认可”和“占坑”

### 6.1 能获得的真实价值

获批后，One Creator 可以成为 Muse 目录中的第三方 Connector，用户可以在 Muse 内连接并在自然对话中使用
OC。它带来的战略价值包括：

- 在 Muse 日常入口中获得原生发现和授权位置；
- 比浏览器自动化更稳定地读写 OC；
- 积累早期用户、工具调用和真实工作流经验；
- 形成“常驻 Agent + 共享工作大脑”的产品样板；
- 使用价值、可靠性与维护质量足够时，可能获得更高发现度或 Featured 机会。

### 6.2 不能声称或依赖的事情

Meta Connector 条款明确：

- **无排他性：** Meta 可以集成或批准竞争服务；
- **非官方背书：** 不得虚构 Meta 的关联、认可或背书；
- **非永久牌照：** Meta 可以重新审核、要求修改、暂停或移除；
- **批准范围有限：** 只覆盖通过审核的 Connector 与工具，不自动覆盖未来新增能力；
- **Featured 分离：** 上架目录不等于精选或流量保证。

因此“占坑”只能理解为**获得一个真实目录席位、品牌先发和集成经验**，不能理解为占有类别、排除竞品或拿到
Meta 官方合作身份。长期壁垒仍是 OC 的产品价值、可靠性、数据权威与用户使用，而不是一次审批。

## 7. 申请主体：是否必须有公司

### 7.1 官方已明确的要求

申请入口要求使用 work email。Connector 指南进一步要求：

- 提供 business information；
- 提供验证组织和申请权限的支持证据；
- 组织法定/公开名称与产品网站保持一致；
- 提供授权品牌资产；
- 提供隐私政策和产品条款；
- 提供支持与安全联系人；
- 指定负责维护的开发者；
- 接受适用的开发者条款。

### 7.2 官方没有明确回答的部分

公开资料没有列出被接受的主体类型清单，也没有明确说明以下身份是否足够：

- 未注册的个人开发者；
- 个体经营者/个体工商户；
- 尚未注册公司的产品团队；
- 只给创始人本人使用的内部工具；
- 没有公开客户的早期产品。

所以不能把“work email”误读为“只要有域名邮箱就一定能申请”，也不能断言必须先成立某一种公司。真正开始
前应先用合法、自己控制的工作邮箱进入申请表，核对当时接受的实体类型、国家/地区和所需证明，再决定是否
需要补主体。**不要仅为了可能的 Connector 审批提前注册公司。**

### 7.3 对 One Creator 的建议

未来提交主体应是与 One Creator 真实一致、可验证且由创始人控制的业务身份，至少具备：

- 自有域名与同域名工作邮箱；
- 对外一致的产品名、主体名和联系信息；
- 稳定产品网站与可演示产品；
- 隐私政策、服务条款、支持和安全页面；
- 对 Connector、域名、代码和数据处理有明确权利。

购买的 Muse 消费者账号不应充当开发者主体。卖家可能保留邮箱恢复权，账号地区与真实控制人也可能不一致；
它既不能证明组织身份，也不能提高 Connector 审核概率。

## 8. 审核与安全要求

### 8.1 三阶段审核

官方指南公开三阶段：

1. **Risk assessment：** 综合评估安全、隐私和 integrity 风险，并可能要求补充材料。
2. **Tool review：** 逐个审核工具；Connector 获批不代表未提交工具获批。
3. **End-to-end QA：** 使用测试账号检查完整工作流、权限、结果、失败恢复和人工确认。

工具需要分类为：

- **Read：** 不改变数据、账号或权限；
- **Write：** 创建、修改、删除数据或代表用户行动；
- **Sensitive write：** 产生不可逆或重大后果的动作。

Read 和普通 Write 默认首次询问后可以由用户选择 Always allow；Sensitive write 每次都必须单次确认，不能永久
允许。OC 自己的权限和审批仍须存在，Muse 的批准界面不能替代 OC owner Module 的授权或业务状态机。

### 8.2 公开安全义务

未来送审至少要证明：

- 传输加密，敏感数据静态加密；
- 最小权限和用户数据隔离；
- 凭据、支付数据和秘密不出现在 prompt、tool description、response、URL、分析或日志中；
- 只在用户请求和授权范围内处理数据；
- 撤权、删除请求或用途结束后停止访问并删除/使数据不可访问；
- 有安全事件响应能力，并在涉及用户数据的事件后 48 小时内通知 Meta；
- 工具结果真实表达 pending/confirmed/failed 等状态，不把未知结果伪装为成功；
- 写操作具备幂等、防重复和失败后的状态核对；
- 敏感动作不绕过 Muse 的 HITL，也不靠 prompt 诱导用户关闭安全控制。

Meta 可以要求额外认证、评估或合规措施，并可以重新审核或因安全、法律和政策风险暂停 Connector。获批不是
一次性工程，而是持续运营责任。

## 9. OC 当前准备度

### 9.1 已有基础

OC 已具备适合长期方向的底座：

- Runtime MCP 是 Agent 操作 Project、Goal、Task、Document 等业务 Authority 的统一合同；
- Host 认证 Bearer credential，并将请求绑定到 principal；
- owner Module 按实时 membership、role、capability 和资源 scope 授权；
- 写操作已有 CAS、幂等、审批收据与审计边界；
- Resident Module 已能把无控制 API 的外部常驻 Agent 登记为 agent-reported Provider；
- 现行产品方向已经把 Muse/Grok Bot 等定位为未来日常入口，而不是 OC 内部 Runtime。

相关现行资料：

- [Contexture MCP 接口](../design/30-interfaces/mcp.md)
- [身份、授权与安全边界](../design/10-application/security.md)
- [Host、Worker 与 Provider 集成](../design/40-runtime/integrations.md)
- [常驻 Agent Provider 接入 runbook](../runbooks/resident-provider-onboarding.md)

### 9.2 2026-10-28 一次性公网探测

对 `https://mcp.enjoyapier.cloud/mcp` 做无凭据 GET 探测时返回：

```text
HTTP 401
Content-Type: application/json
{"error":"unauthorized"}
```

这证明当时公网 HTTPS 可达且匿名访问 fail closed。对同一 host 根路径测试以下标准发现端点均返回 404：

```text
/.well-known/oauth-protected-resource
/.well-known/oauth-authorization-server
/.well-known/openid-configuration
```

这不代表 OC 无法作为 Connector 后端：Meta 指南接受 OAuth client credential 或 API key；OC 当前也有独立
Bearer credential。它只说明在正式多用户 OAuth 方案设计前，不能声称 OC 已具备公开标准 OAuth discovery。
未来应结合 Meta 当时的认证合同决定是复用 OC Account/OAuth、增加 Connector 专用 OAuth 投影，还是在审核
环境使用专用 API key。

### 9.3 不能原样送审的部分

当前 Runtime MCP 面向受信 Hand，以少量 Contexture 网关操作逐步打开较大的业务能力树。它对 Codex/Hermes
很合适，但对第三方目录审核存在问题：

- 动态 `invoke` 的真实动作范围不如固定工具清单直观；
- 完整树同时包含读、普通写和可能引发后续执行的能力；
- 审核方需要逐工具输入、输出、副作用、错误、限流和敏感级别说明；
- Muse 用户批准与 OC principal 的业务授权需要明确映射；
- 测试账号不能看到真实创始人数据；
- Code Agent 委托、外部消息、浏览器与删除等动作会显著扩大首审风险。

未来不应复制一套 Muse 专属业务 API，也不应改变 OC Authority。更合理的方向是基于同一 OC Module/MCP 合同
生成或适配一份**审核边界窄、工具固定、文档完整的 Connector 投影**；是否需要独立 `/mcp/muse` endpoint，
留待启动阶段设计，不在本调研中预先定案。

## 10. 推荐的 Connector V1 范围

第一版目标不是展示 OC 的全部能力，而是证明 Muse 能安全完成高频工作闭环。

### 10.1 建议首审能力

| 能力 | 建议分类 | 首版理由 |
|---|---|---|
| 列出用户可访问的项目 | Read | 建立日常入口和作用域 |
| 查看项目目标、任务与阻塞 | Read | “今天该做什么”的核心价值 |
| 查看任务详情、依赖和状态 | Read | 支撑计划、复盘和提醒 |
| 搜索、读取已授权文档 | Read | 比浏览器更可靠的知识读取 |
| 创建普通任务 | Write | 把对话意图落成 OC 事实 |
| 添加任务评论/结果 | Write | 闭合人和 Agent 的协作记录 |
| 更新非终局任务状态 | Write | 支撑轻量日常推进；保留 OC CAS/授权 |

官方明确说明，只读 Connector 也可以在“信息本身就是结果”时满足价值要求。因此如果首轮风险或主体能力仍
不足，可以先只提交 Read 能力，再以真实使用证据申请普通 Write。

### 10.2 首版明确排除

- 删除或不可逆覆盖；
- 用户、角色、权限与 credential 管理；
- Shell、文件系统、浏览器或 Computer Use；
- 对外发送、发布、购买、支付或金融动作；
- 通用动态调用任意隐藏工具；
- 自动启动或控制 Code Agent Session；
- 读取其他 principal 的 Desk、Message、Schedule 或私人正文；
- 上传 transcript、Cookie、token、浏览器 profile 或屏幕原文到 Resident ledger。

Code Agent 委托是 OC 的重要差异化能力，但应在基础 Connector 通过、身份与审批映射稳定、真实用户证明需求
之后单独送审，而不是与首版捆绑。

## 11. 未来申请包应包含什么

### 11.1 主体与产品材料

- 可验证主体与代表权限；
- 自有域名工作邮箱；
- One Creator 产品网站、真实功能说明和适用地区；
- 品牌资产及使用权；
- 隐私政策、服务条款、支持页面和安全联系地址；
- 明确说明这是第三方产品，不暗示 Meta 官方背书。

### 11.2 技术与安全材料

- Connector/MCP 架构图与数据流图；
- 每个工具的稳定 schema、Read/Write/Sensitive 分类和最小 scope；
- 认证、token 生命周期、撤权和账号删除流程；
- 数据类别、用途、保存位置、保留期、共享方和删除方法；
- 加密、日志脱敏、租户隔离、限流、幂等和审计说明；
- 失败、重试、unknown outcome 和人工确认策略；
- 安全事件响应流程与 48 小时通知负责人。

### 11.3 审核环境

- 独立 `muse-review` 测试 tenant/project；
- 只含合成数据的测试账号；
- 独立、可撤销、最小权限 principal/credential；
- 可重复的完整 demo 场景；
- 正常、拒绝、过期、越权、重复调用和 provider unavailable 测试；
- 审核结束后的凭据撤销与测试数据清理方案。

## 12. 何时重启这项工作

只有以下条件大体满足，才进入 Connector 设计/申请：

### 产品成熟度

- One Creator 的核心 Project/Goal/Task/Document 日常闭环已经稳定使用；
- Muse 作为日常入口解决的是已验证需求，而不是仅因平台新颖而接入；
- OC Web 仍能作为控制室、审批与异常 fallback；
- 不依赖 Connector 才能维持 OC 产品成立。

### 主体与公开面

- 已有 Meta 当时接受的真实、可验证申请主体；
- 自有域名、工作邮箱、产品网站、隐私政策、条款、支持和安全联系人齐备；
- 申请主体、网站、品牌和 Connector 描述一致；
- 不使用购买账号、代理地区或不真实材料绕过资格验证。

### 技术与安全

- Muse V1 工具范围固定且足够窄；
- 独立 principal、scope、撤权、测试 tenant 和审计链已验证；
- 认证方式满足 Meta 当时合同；
- 数据流、保留和删除可证明；
- 敏感能力默认不进首版；
- 真实回归覆盖读、写、拒绝、重试、未知结果和越权。

### 平台条件

- 重新核实 Meta 最新地区、主体、Connector、MCP 和审核政策；
- 申请表明确接受当前主体类型和所在地；
- 平台允许产品合理测试，而不是要求在未成熟状态直接公开目录；
- 审核排队和持续维护成本与当时产品阶段相匹配。

## 13. 建议的未来执行顺序

```text
阶段 0：重新核实 Meta 最新政策和申请表
  ↓
阶段 1：确认主体资格、品牌和公开政策材料
  ↓
阶段 2：设计窄 Connector V1 与权限/数据流
  ↓
阶段 3：实现独立 principal、认证、测试 tenant 和固定工具投影
  ↓
阶段 4：安全自审 + E2E + 申请材料冻结
  ↓
阶段 5：提交审核，按反馈修改，不提前迁移日常入口
  ↓
阶段 6：获批后小范围真实使用，验证稳定性、权限和价值
  ↓
阶段 7：满足既有迁移门后，才逐步把 Muse 提升为主日常入口
```

即便 Connector 获批，也不能立即删除或退休 Hermes/OC 聊天、Schedule、Information 等实现。后续迁移仍须
遵循 [常驻 Agent 优先方向备忘](resident-agent-first-product-direction-2026-10-27.md) 中的真实闭环、稳定使用、
回滚与 Authority 边界要求。

## 14. 当前明确不做

- 不修改 OC MCP、认证、路由或前端；
- 不创建 Muse 专属业务 Authority；
- 不向 Meta 提交 Connector；
- 不以购买的 Muse 账号作为开发者/组织主体；
- 不通过代理、地区伪装或 Computer Use 绕过平台准入与审核；
- 不为了可能的申请结果仓促注册某种公司；
- 不把完整 OC Runtime MCP 或真实创始人数据交给审核环境；
- 不宣称 One Creator 已获 Meta 认可、合作、背书或保留目录席位。

## 15. 风险登记

| 风险 | 当前判断 | 未来控制 |
|---|---|---|
| 主体类型不被接受 | 官方公开资料未说明个人/个体类型 | 先检查最新申请表，再决定主体建设 |
| 完整 MCP 能力面过宽 | 首审风险高 | 固定窄工具投影、独立 scope、分阶段送审 |
| 动态工具难以分类 | 审核与权限解释困难 | 每个公开动作有稳定 schema 和单一副作用 |
| Muse/OC 双重审批语义冲突 | 可能重复或漏门 | Muse HITL 不替代 OC owner authorization/receipt |
| 用户数据进入第三方 Agent | 隐私和商业数据风险 | 最小数据、清晰授权、隔离、删除与审计 |
| 供应商政策变化 | 高概率 | 启动时重查，不把本文当现行规范 |
| 审核通过后被下架 | 条款允许 | 保留 Web/其他 Agent 入口，不让 OC 依赖单一供应商 |
| “占坑”被误当排他壁垒 | 战略误判 | 以真实产品价值和用户使用建立壁垒 |
| 购买账号被收回或封禁 | 高且不可控 | 使用自己控制的合法账号与工作身份 |

## 16. 决策记录

本轮不把 Muse Connector 提升为 roadmap 执行项。它保留为 One Creator 产品成熟后的战略分发与日常入口候选。

未来启动时，首先回答两个门槛问题：

1. **资格门：** One Creator 当时是否具备 Meta 接受的真实主体与完整公开政策材料？
2. **价值门：** 已验证的用户是否确实需要在 Muse 中读写 OC，而不是仅因可以接入而接入？

两门均通过后，才按“窄 V1 → 安全自审 → Meta 审核 → 小范围验证 → 渐进迁移”推进。任何审批结果都只代表
当时、当版本、当工具范围的第三方 Connector 准入，不改变 OC 自己的 Authority，也不构成 Meta 背书。

## 17. 官方与本仓参考

### Meta 官方

- [Muse Connector Platform](https://platform.muse.ai/)
- [Muse Connector guidelines](https://platform.muse.ai/docs)
- [Muse Connector Terms](https://platform.muse.ai/terms)
- [Connector 提交入口](https://platform.muse.ai/login?return_to=/submission)
- [Meta Connect 2026 开发者回顾：Connector 可通过 API 或 MCP 接入](https://developers.meta.com/blog/meta-connect-recap/)
- [Introducing Muse：Muse Personal Agent 与 Secure VM](https://about.fb.com/news/2026/09/introducing-muse-personal-ai-agent/)

### OC 本仓

- [常驻 Agent 优先的 OC 产品方向](resident-agent-first-product-direction-2026-10-27.md)
- [Contexture MCP 接口](../design/30-interfaces/mcp.md)
- [身份、授权与安全边界](../design/10-application/security.md)
- [Host、Worker 与 Provider 集成](../design/40-runtime/integrations.md)
- [常驻 Agent Provider 接入与日级对账](../runbooks/resident-provider-onboarding.md)
