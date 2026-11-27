---
doc: design
title: "运行拓扑与部署单元"
status: current
summary: "Web 和桌面界面连接同一个 OC App；业务运行时与外部 Agent 分离，私有云增加 HTTPS edge，Architecture 披露服务独立。"
canon_ref: system
last_reconciled: "2026-11-12"
owns: [runtime-topology]
---

# 运行拓扑与部署单元

术语索引：[Project](../glossary.md#project)。

术语索引：[Host](../glossary.md#host)、[Hand](../glossary.md#hand)、
[Object DB](../glossary.md#object-db)、[Task Lease](../glossary.md#task-lease)、
[authority](../glossary.md#authority)。

## 同一应用的本机与服务器入口

```text
桌面客户端 ─ 本机服务管理 ─ 本机 OC App
                         或连接已有 OC App

浏览器 / 外部 Agent ─ HTTPS edge ─ 私有云 OC App
                                    │
                                    └─ 模块数据 / 文件 / 受授权的外部来源

外部 Agent 自有运行环境 ─ Runtime MCP ─ OC App
独立结构客户端 ─ Architecture MCP ─ 结构披露进程
```

| 单元 | 拥有什么 | 不拥有什么 |
|---|---|---|
| OC App | 模块服务对象图、HTTP/MCP、业务 Worker 生命周期 | 外部 Agent 进程与推理 loop |
| Web / Client 共享 Workspace | 用户导航、查询投影、交互和错误呈现 | 私有业务 authority 或独立 BFF |
| Desktop 主进程 | 客户端壳、本机实例安装/启动/诊断等本地管理入口 | 跨资源通用业务命令解释器 |
| HTTPS edge | 私有云 TLS 和转发 | 身份与业务授权 |
| Architecture 服务 | 源码支持的结构披露 | 当前业务对象、健康监控、业务写 |
| External Agent | 模型、会话、实际工作目录、MCP/Connector 和凭据 | OC Project、Task、租约的完成权威 |
| 可选 Autopilot | Agent 机器上的会话驱动与本机 schedules | 服务端 Task 完成裁决、默认原生服务身份 |
| Storage | OC 数据物理路径、存储政策及备份恢复 | 外部 Agent 私有状态的完整托管 |
| 官方服务 | 官方身份、账户与发行入口 | 用户私有实例业务数据的托管承诺 |

原生运行时的业务服务单元是 `oc-app`，并由监督器运行不对外监听的 `storage-health` 派生收据生产者；
私有云再增加 `edge`。Architecture MCP 有独立 Host，不能因为
OC App `/mcp` 可达就认为结构服务也已经部署或获授权；原生包没有交付完整可运行的 Architecture 服务。
原生默认监听为 `127.0.0.1:8787`，私有云经 edge 的 443 访问；开发 Compose 的 8932/8933 是另一套显式配置，
不是原生实例的内外端口映射。精确产物与平台条件见
[实例部署](../50-delivery/instance-deployment.md)，结构入口见[MCP 合同](../30-interfaces/mcp.md)。

## 本地目录与机器身份

本机安装 OC Runtime 与在机器上托管 Agent 是两件事。Agent 是否安装、怎样启动、使用什么模型由用户及
Agent 自身决定。OC 不登记 Agent 的本地执行目录，也不把连接一台机器写成自动获得执行能力。

OC 数据写入 Storage 解析的根，Object DB 保存 owner 模块的结构化事实；共享 SQLite 文件不允许模块越过
公开 API 读取别人的私有表。Task 不通过保存一条机器绝对路径来获得执行资格。

## 运行条件与失败

本地 runtime、服务器网络、身份、Project 授权与外部 Agent 在线情况分别诊断。前端可以展示人的租约控制，
实际执行者需要在后续 OC 调用中读取它；断线不能靠修改数据库伪造外部进程已经结束。
开发用 Compose 声明不等于桌面或私有云的原生产物，二者的构建输入见交付分区。

代码锚点：`oc_app/runtime/compose.yaml:1`、`deployment/native/build_bundle.py:1`、
`oc_app/hosts/service/dispatch_sweeper.py:1`、`oc_app/bootstrap/runtime.py:1`、
`ops/environments/core.yaml:1`。
