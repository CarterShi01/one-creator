---
doc: design
title: "ContextOctopus 实例部署"
status: current
summary: "三种入口共用同一套私有实例生命周期；Deployment 安装服务端，Distribution 只连接 Agent，版本与付费不改变基础运维能力。"
canon_ref: delivery
last_reconciled: "2026-11-08"
owns: [instance-deployment]
acceptance_questions:
  - "本机、推荐云与已有服务器三条路径为什么不会形成三套产品？"
  - "Deployment、Distribution 与仓库内部 Operations 各自负责什么？"
  - "免费与付费为什么不改变安装、更新、备份和诊断能力？"
  - "更新失败如何停住，何时能够回滚，何时必须从备份恢复？"
  - "官方账号与私有实例账号怎样解耦？"
---

# ContextOctopus 实例部署

> **2026-11-09（ADR 0150）：** 交付物已从 Docker Compose 改为一个原生运行时，部署形态只有本地与私有云两种；
> 安装、更新、备份、访问地址的现行合同见 [`deployment/README.md`](../../../deployment/README.md) 与
> [终态设计](../../briefs/oc-commercial-end-state-design.md)。本页中涉及容器、镜像、Compose、外部 HTTPS 边缘和
> Marketplace 镜像的内容不再有效，待按新合同重写。

术语索引：[Host](../glossary.md#host)。

## 先抓住一个关键

用户不是在选择三种 ContextOctopus，而是在选择同一个私有实例放在哪里：

| 入口 | 用户已有条件 | 默认访问方式 | 安装完成后的产品 |
| --- | --- | --- | --- |
| 本机 | 一台日常电脑和 Docker | 主 OC 在本机运行；桌面显示它，Agent 另按指引主动接入 | 同一个 Personal 实例 |
| 推荐云 | 还没有长期在线主机 | 在推荐云商创建主机后自动安装，以 HTTPS/私网进入 | 同一个 Personal 实例 |
| 已有服务器 | 已为 Agent 或其他工具购买 Linux 云主机 | 先做共存检查，再以 HTTPS/私网进入 | 同一个 Personal 实例 |

三条路在 `doctor → install → first-run → Agent 主动接入 → use` 中汇合。目标位置只影响主机检查、
网络入口和引导文案，不改变数据模型、功能版型、更新协议或备份格式。用户以后可以通过备份与恢复迁移，
不需要换产品或换账号。

## 只保留三个现有职责

```text
Deployment  安装和维护一套 ContextOctopus 服务端实例
     │ ready endpoint + connection bootstrap
     ▼
Distribution  把 Claude Code / Codex 等通用 Agent Client 接到该实例

Operations  是仓库维护者管理具体环境的内部执行层，可被 Deployment 复用，
            但不是最终用户需要理解的产品概念。
```

- `deployment/` 认领主机检查、实例目录、Docker Compose release、安装收据、健康检查、更新、回滚、
  备份/恢复入口和云商适配。它不安装 Agent 配置，不管理业务 Project/Work/Expert 数据。
- `distribution/` 保持现有边界：实例已经可用后，安装 OC Client/MCP bridge 和具体
  [Hand](../glossary.md#hand) adapter。
  它不创建服务端容器，也不接管实例数据。
- 供应商专用 Agent 由各自软件包连接，不属于 Distribution target 或 Deployment runtime。Personal release
  若声明外部 Agent service 或 image 必须直接拒绝，避免基础服务依赖任一可替换 Agent 实现。
- `ops/` 继续管理本仓库当前的开发/生产环境投影、source checkout 和复杂主机拓扑。现有
  `ops/deploy/oc.py` 是内部环境部署器，不直接暴露为个人用户的一键安装器。

桌面只调用 Deployment 建立本机主 OC，或保存已有 OC 的浏览器连接。它不发现或安装本机 Agent，
也不启用机器执行。Agent 在自己的机器执行接入指引，调用 Distribution；两边仍各写收据，
任一步失败都不会冒充另一部分成功。

两者之间只传一份无密钥 handoff：已 ready 实例的 ID、当前 release、规范化 endpoint，以及
`oc connect --server <endpoint>` 的 argv。它不包含 device code、token 或宿主配置；本机实例只允许
loopback HTTP，远程实例只允许 HTTPS。真正的设备授权、workload credential 签发和 Agent 原生配置仍完全由
Distribution 认领。

## 唯一用户流程

Linux 的获取命令、首次认领与 Windows/Mac 连接旅程见
[Linux 中心获取与远程客户端旅程](linux-center-acquisition.md)。
官网提供薄 bootstrap，固定版本文件继续由现有官方 release host 托管；
`connection` 从实例配置读取无密钥的 OC 地址。推荐云的外部验收不阻塞自有 Linux 主机。

1. 用户从官网下载 OC，打开后选择启动自己的主 OC，或连接已有 OC。连接态只探测 HTTP 可达性并打开
   低权限 Workspace；不安装主脑、不要求 Docker/WSL、不申请 Agent workload credential。
2. 只有本机主 OC 安装才执行 `doctor`，显示 Docker、端口、存储、架构与可信发行条件。Linux 服务器的
   无界面主 OC 复用同一 Deployment 生命周期，不要求图形桌面。
3. 用户确认安装位置和数据目录。安装器生成随机实例密钥，拉取固定摘要的镜像，启动 Compose，并等待
   ready probe。任何密钥都不回传官网。
4. ready 后，Deployment 用实例 Ed25519 公钥向官方服务申请一次性 claim。浏览器只打开
   `/account#claim=…`，短码不会出现在 HTTP request；Account 校验持钥证明，用户核对 Cockpit 名称、
   placement、版本和指纹后只点一次 **Claim as Owner**。
5. 首次打开 Cockpit 前，在私有实例内预授权首个 Owner 的官方登录邮箱；WorkOS 只证明身份，私有实例仍
   独立裁决成员关系、权限和工作数据。
6. 所有位置都显示同一 OC 的 Agent 接入指引。用户把一句话交给目标机器已有的 Agent；它检测自身
   环境、执行受控安装器，再主动连接 MCP。需受管执行时，在同一接入流程明确确认范围，
   再由已有 Provider Host 生命周期安装/复用机器组件，而不是要求安装另一款助手。
7. 连接/启动/状态入口位于桌面右上角，账户位于左下角。客户端界面全部随安装包从 `oc-app://workspace`
   加载，服务端只回答主进程代发的 `/v1` 数据请求，不再嵌入远程页面。业务维护继续使用其现有领域公开面。

实例 ready 后，首次建 Owner 复用 Account 的空库身份 bootstrap。Deployment 的 `owner-identity`
只负责校验实例身份、placement 对应的浏览器 origin，并在受信任 `oc-app` 镜像内预授权 Owner 邮箱；
它不创建或保存密码。用户从返回的 `/v1/auth/start?return_to=%2Fcockpit` 经官网身份交接进入 WorkOS，验证后的 issuer/subject
与私有 Owner 绑定。成功建立首个 Owner 后 Account 永久关闭该入口。这个步骤发生在服务器安装之后、
Distribution 连接 Agent 之前。

## 基础能力与付费正交

所有版本都必须具备安装、健康检查、日志诊断、签名更新、失败回滚、手动/定时备份、恢复验证和迁移导出。
这些能力决定用户是否敢把数据放进产品，不是收费开关。

付费只增加使用深度，例如多用户/多机器、企业 OIDC/SCIM、精细权限、审计与保留策略、集中实例管理、
高级 Prefect/Omnigent 编排、HA 和支持 SLA。许可证不可禁用本地导出、恢复或安全更新，也不可让私有实例
因官方账号服务不可用而停止已有工作。

## 实例与账号边界

- 私有实例账号是数据和授权的 [authority](../glossary.md#authority)；Personal 初始只有一个 owner，
  Enterprise 才启用多人策略。
- 官方账号只保存最少的产品关系：账号、许可证、用户主动配对的实例 ID、公有版本状态和支持事件。
- 配对使用可撤销的一次性 code。官方服务不持有实例 owner 密码、Agent token、模型密钥或工作正文。
- 短码、注册 nonce 和 exchange secret 在官方状态中只保存 keyed hash/digest；原始 exchange secret 只短暂
  存在于实例的 0600 config；成功后先持久化无密钥 binding，再删除 claim secret。每次轮询都要用新 nonce
  和实例私钥签名。
- 实例在未配对或离线时仍能登录、运行、备份、恢复和安装离线更新包。
- “ContextOctopus 不托管工作数据”只描述本产品边界；用户选择的模型或集成服务仍可能收到其主动发送的内容。

## Docker 实例合同

面向用户的 release 是不可变对象，至少包含版本 manifest、按 digest 固定的镜像集合、Compose 定义、
配置 schema、数据格式版本、健康探针与恢复兼容范围。安装目录只保留：

```text
instance/
  config/       # owner-only，用户配置和 secret reference
  data/         # 所有持久化数据的明确根
  releases/     # 不可变 release；current/previous 只做原子切换
  backups/      # 可改为用户指定的独立磁盘或对象存储
  state/        # 安装、更新、诊断和备份收据，不含 secret value
```

默认只有一个用户可达的产品 edge：本机绑定 `127.0.0.1:8787`；远程实例由 443 ingress 或批准的私网/tunnel
进入。推荐云 release 还保留同一份签名 release ready probe 使用的 loopback `8787`，它不对远程用户开放，也
不能扩展成第二个公网入口。OC App/MCP 的 `8932` 只在实例网络内可达，不占用或发布主机端口。复用已有服务器时，
安装器不得修改已有反向代理、防火墙或其他 Compose project，除非计划中逐项展示并
得到确认。Compose project、网络、volume/bind root 和容器名都使用 ContextOctopus 专属命名，避免碰撞。

安装器将用户输入的规范私有配置保存为 `config/instance.json`（0600），再派生 Compose
`runtime.env`；后者不是配置 authority。每次更新都必须在 pull 和停机之前，用目标 release 的 config schema
重新校验规范配置并重建同一份 runtime 环境。新增必填配置尚未提供时更新直接阻断，不能等容器启动失败。

## 安全更新、回滚与恢复

更新顺序固定为：验证 release 签名/摘要 → doctor → 创建并验证更新前备份 → 拉取新镜像 → 维护窗口 →
迁移 → 启动 → ready 与业务 probe → 提交收据。备份失败即中止，不能“尽量继续”。

应用镜像未改变数据格式时，可以把 `current` 原子切回 `previous` 并重启旧 Compose。已经执行不可逆数据迁移
时，“回滚代码”不是数据回滚；系统必须停止并提示从更新前备份恢复到隔离目标，经验证后再切换。恢复永不
覆盖当前 live root，先恢复到新目录并运行 owner verification 与最小业务探针。

用户主动执行 `rollback` 时也遵守同一边界：默认只输出计划；显式 apply 会重新验证 `previous` 签名、配置和
Compose，确认 data format 相同后才停当前版本。上一版本启动和探针通过后才交换指针；失败则重新启动并探测
当前版本、保持指针不变。这个动作明确记录 `restores_data=false`，不能替代恢复。

升级入口不接受调用方传入的 `backup_ok=true`。它只接受与当前不可变 release 绑定的产品收据：同一捕获批次
必须覆盖 release 声明的全部 recovery owner，并且每个 owner 都要有独立的
`decrypted-owner-verify` 成功回执。更新执行由实例维护锁串行化；目标 release 的 Compose、镜像摘要、签名和
配置边界全部验证并拉取完成后才停止旧服务，健康探针通过后才移动 `current` 指针。release 不能携带脚本或
迁移 hook；数据格式迁移只能由安装器内置、可测试的可信 adapter 执行。

现有 `storage/owned_backup.py` 和 `ops/recovery/` 提供严格的 owner backup/verify/isolated restore 基础，
产品部署层负责生成受控配置、协调停写窗口和把收据呈现给用户，不另写一个宽松的 tar 备份器。
产品层必须由随 Personal runtime 发布并测试的 writer adapter 真实暂停、drain、再恢复所有声明 owner；它只
调用固定 recovery argv，不接收 release 中的命令文本。只有捕获、逐 owner 解密校验以及 writer 恢复全部成功，
才写入绑定 `instance_id + release_id + operation_id` 的绿色备份证据。Personal writer adapter 已实现，
公开发行仍须验证其完整服务集合及停写/恢复证据；不能把人工勾选“已经停写”当实现完成。

恢复协调器只把每个 owner 恢复到 `backups/restores/<operation>/<owner>` 的全新隔离目标，并校验现有 recovery
引擎的 `isolated-owner-restore` 回执。部分恢复会保留证据但整体失败。完整 Personal release 会在零发布端口的
候选网络启动 OpenViking、Kanboard 与 OC App，执行 Account/Project/Work/Experts/内容业务探针；仅探针全绿才记录
`cutover_allowed=true`。恢复本身仍不覆盖 live root。用户随后以同一个 operation ID 明确确认 cutover；旧三类
数据根始终保留，换根、内容重绑定、五服务启动或复探任一步失败都会自动恢复旧根和旧凭据，并以原栈业务探针
作为“已回滚”的必要条件。

## 当前实现边界

仓库现有 Compose 是 source-built 的 operator 环境，其中包括 Tailscale、Windows bridge、
OpenViking、Prefect/Omnigent 和特定容量策略。它可作为能力来源和验证环境，但不是 Personal release。
产品安装正式开放前必须完成独立的 Personal runtime selection、可发布镜像、release 签名、配置生成和
端到端恢复演练；在这些 gate 完成前，CLI 必须明确报告 `release-not-available`，不得用当前 core 环境伪装
一键安装成功。

已公开的候选文件不能单独证明安装可用；官网开放仍要求全部固定 digest 镜像可匿名取得、
签名发行通过验收和真实远程身份链路可用。源码中的 placement plan 只报告发行输入是否提供，
不再把静态计划当成“没有已发布版本”的实时判断。

代码锚点：`deployment/README.md:1`、`deployment/contextoctopus.py:1`、
`deployment/release.py:1`、`deployment/lifecycle.py:1`、`deployment/update.py:1`、
`deployment/acquire.py:1`、`deployment/backup.py:1`、`deployment/restore.py:1`、
`deployment/owner.py:1`、`deployment/handoff.py:1`、
`distribution/README.md:1`、`ops/deploy/oc.py:1`、`storage/owned_backup.py:1`、
`ops/recovery/cli.py:1`。
