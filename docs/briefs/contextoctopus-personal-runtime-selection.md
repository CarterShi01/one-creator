# ContextOctopus Personal 最小 Runtime 选择

> **2026-11-09（ADR 0150）：本文描述的 Docker Compose 交付已退役。** 现在只有一个原生运行时和两种部署形态
> （本地 / 私有云），见 [部署总览](../../deployment/README.md) 与 [终态设计](oc-commercial-end-state-design.md)。以下内容仅作历史记录。

> **2026-11-08 terminal amendment:** this historical minimum selection is
> superseded by the [local-first Personal product design](../design/50-delivery/local-first-personal-product.md).
> The base release now uses the owned local content provider, excludes base
> OpenViking and Hermes, and includes the internal Omnigent, Prefect, and
> automation services behind one OC lifecycle. The analysis below is retained
> as decision history and is not the current release contract.

状态：reviewed selection，release blocked

日期：2026-10-29

## 首次使用只保留一个闭环

```text
浏览器 → Cockpit → OC App → Project / Work / Experts
                       ├── Kanboard（Work）
                       └── OpenViking（Project、Task Context、Expert 内容）

用户选择的一个外部 Agent ← Distribution / OC Client ← OC App MCP
```

Personal 首次启动不内置 Agent，也不要求 Prefect、Omnigent 或常驻 Hermes。用户先得到 Project、Work、
Experts 和 MCP 的完整单人闭环，再按需连接外部 Agent runtime、增加自动化、多机器和企业协作。这与收费无关：安装、更新、
诊断、备份和恢复始终是基础能力；可选组件只增加使用深度。

机器可读选择位于 `deployment/personal-runtime.json`，由 `deployment/personal_runtime.py` 校验。只要 blocker
非空，release gate 就是 blocked，CI 和安装器都不能把现有 core stack 标成 Personal。

## 首发必须包含什么

| 组成 | 必须保留的职责 | 当前可复用材料 | 发布前必须改变 |
| --- | --- | --- | --- |
| OC App | 私有账号、Project、Work、Experts、MCP、lifecycle API 的 authority | `oc_app/`、OC App Dockerfile | 源码和 Contexture 打入不可变镜像；去掉源码 bind mount；高级 provider 不再是启动依赖 |
| Cockpit | first-run、日常 UI、System 运维页 | Panel、Web Next、Gateway | 合为同实例单 edge；去掉两机 Tailscale、宿主 nginx 和固定公网域名假设 |
| Kanboard | 第一版 Work task authority | 当前 operator Compose | 镜像固定 digest；data root 归入实例；由 writer-maintenance adapter 管理 |
| OpenViking | Project、Task Context、Expert 内容 | 已固定 digest 的 provider Compose | 安装器生成私有配置；同一实例私网访问；备份、重定位恢复和业务探针产品化 |
| Distribution handoff | 连接用户选择的一个 Agent | 现有 OC Client/Distribution | 只消费 ready endpoint 和设备授权，不进入服务端安装收据 |

## 首发明确不包含什么

- Omnigent Server/PostgreSQL：后续常驻 Agent、多机器和企业运行深度；不是第一次使用 Project/Work/Experts 的
  前置条件。
- Prefect Server/PostgreSQL、Work Automation：后续自动化深度；基础手动 Work 流程必须不依赖它们。
- resident Hermes 不是 deferred optional Deployment 组件，也不能进入 Personal release；Hermes 若仍使用，只能与
  Provider Studio、其他环境专属 Agent 一样，由用户通过 Distribution 作为外部 Agent 连接，并可被后续实现替代。
- 企业 OIDC/SCIM/RBAC、fleet、HA：Enterprise 插件能力，不分叉 Personal 的 release 或数据格式。

“默认不启动”和“镜像里仍硬依赖”不是一回事。OC App 只有在启动、ready probe、Project/Work/Experts 的最小
业务探针都不访问上述可选服务时，才能说它们真正被解耦。

## 真实 blocker 与消除顺序

1. 构建 repo-less OC App 镜像：复制运行源码、固定全部依赖和 Contexture 版本，禁止生产 bind mount。
2. 为高级 provider 增加显式 unavailable adapter；基础路由不得在 bootstrap 时创建 Prefect/Omnigent client。
   **组合根已完成**：`OC_RUNTIME_PROFILE=personal` 不导入 Hermes/Prefect SDK，Hands、Schedule、Resident、
   Assistant、Team collaborator 和自动化探针都返回 provider-neutral unavailable；公开镜像仍须用独立依赖锁
   构建并证明制品中不存在这些可选 SDK，故 release gate 继续保持 blocked。
3. 构建同实例 Cockpit edge：本机只监听 loopback；远程只暴露 443；内部 OC App/MCP 端口不公开。
4. **已完成**：把 Account owner identity bootstrap 串入首次启动。交互式安装会打开 Home 认领、等待接受、刷新
   activation、预授权首个私有 Owner 并进入统一 WorkOS 登录；中断或无浏览器服务器用同一 `finish-setup` 恢复，
   不创建本地密码。
5. 固定 Kanboard 镜像摘要并收拢所有持久目录到实例 `data/`。
   **本地 provider onboarding 已完成**：交互式本机安装使用一次性 loopback 表单；无浏览器自动回退隐藏终端输入，
   unattended 继续使用 mode-0600 文件，三者调用同一验证算法且模型 key 不进入 Home。
6. 实现 Personal writer-maintenance adapter，真实停止并 drain 四个 release owner 的 writer。
7. **已完成**：隔离恢复会运行 Project/Work/Experts/账号/OpenViking 最小业务探针；显式 cutover 保留旧根，
   新栈探针失败会自动换回并重新探测原栈，而不是只检查文件或容器存活。
8. CI 构建 amd64/arm64 镜像，生成 SBOM/provenance，发布 release manifest 和固定 workflow 身份的 Sigstore bundle。
9. 三条部署路径用同一 release 做端到端 install → connect → backup → restore drill → update 验收。

前三项决定用户能否安装，6–7 决定用户是否敢长期保存数据，8–9 决定能否公开发布。推荐云 Marketplace 镜像
只是同一 release 的交付加速器，不能早于这些 gate 成为另一套 runtime。
