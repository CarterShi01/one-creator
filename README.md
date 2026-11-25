# One Creator

**超级个体的上下文操作系统。**

OC 在人、Agent 与机器之间保有连续、可授权、可复用的项目和工作上下文。以 Project 组织目标、决策与长期材料，
以 Work 追踪 Task、依赖、租约与完成证据；面向人呈现需要判断的事实，面向 Agent 按需披露当前工作需要的材料。
个人成长、日常、知识和业务项目都使用同一套边界，一人公司只是其中一个场景。

```text
人 ── Web / 桌面界面 ── HTTP /v1 ─────┐
                                     ├─ OC：项目、工作、权限、材料、消息与业务证据
Agent ── Runtime MCP /mcp ───────────┘
  └─ 自己的模型、推理、会话、工作目录、MCP/Connector 与工具凭据
```

OC 的业务核心不是另一个 Agent Runtime，也不是模型网关或通用 MCP 托管平台。Agent 主动连接、领取 Task、
汇报并带证据提交；OC App 服务端不接管它的会话、工具或本机定时任务。托管（`hosting/`）是桌面客户端里的本机
组件，由用户在自己的电脑上开启，不由服务端运行。停止意图不等于已强杀外部进程，能力声明不等于实时可用。
完整能力与限制见 [Product](docs/product/P-0001-current-system.md)。

## 获得与开始

- **本机使用**：从[开始使用](docs/handbook/00-start-here.md)进入桌面安装与本机实例旅程。
- **私有 Linux 服务器**：从[连接与机器](docs/handbook/02-connect-machine.md)进入私有实例安装与连接旅程。
- **已有实例**：按[账号与访问](docs/handbook/01-account.md)取得授权，再连接自己的 Agent。

当前官网入口受私有预览准入限制，安装需要相应授权；页面或安装脚本可读不等于安装物已公开可下载。

本机与私有云使用同一业务运行时。可下载平台、发行门和所需前提以入门旅程为准，源码存在不表示所有平台
均已发布。官方身份与发行服务不等于用户业务数据托管；用户保管自己的实例数据，外部 Agent 保管自己的执行现场。

## 逐层阅读同一个系统

| 层 | 入口 | 读完知道什么 |
|---|---|---|
| 全景 | 本页 | 系统是什么、边界和安装入口 |
| 产品 | [Product](docs/product/README.md) | 为谁服务、当前能力与价值、不支持什么、成功标准 |
| 使用 | [Handbook](docs/handbook/README.md) | 现在怎样完成旅程、怎样判断完成与恢复 |
| 实现 | [Design](docs/design/README.md) | 模块、HTTP/MCP、数据、运行和交付怎样组成 |

产品能力到旅程、实现的映射只在 [Product](docs/product/P-0001-current-system.md)详细维护。
系统变化时，按[四层文档维护合同](docs/design/80-verification/documentation.md)同步对应层；当前说明不记录
决策历史或未来计划。
