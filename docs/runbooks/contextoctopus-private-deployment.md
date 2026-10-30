# ContextOctopus 私有部署三路径 Runbook

状态：生命周期骨架已实现；Personal runtime release 尚未发布

日期：2026-10-29

## 用户只做一个选择

用户选择实例放在哪里，不选择不同版本：

| 入口 | 最适合谁 | 用户承担 | ContextOctopus 提供 |
| --- | --- | --- | --- |
| Run on this computer | 先体验、Agent 也在本机 | 保持电脑和 Docker 运行 | loopback 安装、状态、备份、更新、同机 Agent handoff |
| Create a cloud instance | 没有长期在线机器 | 在推荐云商注册、选规格并直接付主机费 | Marketplace/无密钥 cloud-init 入口、同一安装器、HTTPS first-run |
| Use an existing server | 已为 Agent/工具购买 Linux 主机 | SSH、域名与现有 HTTPS edge | 共存 doctor、专属实例根、review-only 反代片段、不触碰其他 workload |

三个入口最终都是同一个 Personal profile、同一种 release、同一份数据格式和 lifecycle。免费/付费不改变
安装、自动更新、诊断、备份、恢复或迁移支持；收费只增加多人、多机、企业身份、审计、fleet、HA 与高级编排。

## 所有入口共用的主流程

```text
Choose placement
  → read-only doctor
  → acquire signed release (HTTPS or offline archive)
  → review install plan
  → explicit apply
  → ready probes
  → private owner first-run
  → non-secret handoff
  → Distribution device authorization
  → Agent MCP verification
  → use Project / Work / Experts
```

Deployment 的成功标准是“私有实例 ready”；Distribution 的成功标准是“某个 Agent 的独立 credential 已签发，
并完成 MCP initialize/tools/list/只读调用”。两者各写自己的收据。服务端安装成功不会冒充 Agent 已接通，Agent
接入失败也不会回滚或重装服务端。

官方 WorkOS 身份只证明“是谁”；私有实例 Account 始终是成员关系、权限与工作数据 authority。未来官方控制面
只保存 release、许可证、支持和用户主动配对的实例元数据，不托管 Project、Work、Experts 或私有凭据。

## 路径 A：本机

1. 官网显示 Docker Desktop/Engine 前置条件。Linux 与 macOS 原生支持；Windows 走 WSL2 内的 Linux 安装器，
   不宣称当前 POSIX ownership/lock 实现支持 Windows 原生 Python。
2. 安装器运行 `plan --target local` 和 `doctor --target local`。只读展示 CPU、内存、磁盘、Docker/Compose、
   loopback 端口和实例目录；不自动安装 Docker，不修改防火墙。取得 release 后再以 `--release-dir` 运行同一
   doctor，明确区分 not-supplied、release-invalid、signature-invalid 与 trusted，而不是把所有失败都写成“未发布”。
3. `acquire-release` 先 dry-run，再从无凭据 HTTPS URL 或离线包进入同一签名 gate；校验固定 CI 身份后才原子
   落到私有 cache。用户 review 后 `install ... --apply`。所有端口只绑定 loopback，所有持久数据只进入显式实例根。
4. 实例 ready 后先 dry-run `owner-identity --endpoint http://127.0.0.1:8787 --owner-id <id>
   --owner-email <email>`，再显式 `--apply`。Deployment 在私有 Account 中预授权邮箱并返回统一登录地址，
   不创建本地密码。浏览器完成 WorkOS 验证后建立私有 Owner，Account 永久关闭空库入口。
5. ready 后生成不含 token 的 handoff argv；Distribution 在本机完成 `oc connect --server <origin>` 和目标 Agent
   配置。用户从此在 Cockpit System 页面维护实例，不需要理解 Compose project 或内部端口。

## 路径 B：推荐云

第一版使用 DigitalOcean provider-hosted Marketplace checkout：用户离开官网进入云商登录/下单页，直接向云商
付费，ContextOctopus 不接收云 API token。镜像只预装 Docker、固定版本 installer 和 first-boot service，绝不
预埋 instance ID、owner、模型 key、Agent token 或工作数据。

Marketplace 审核前，短小 cloud-init bridge 只负责准备可信输入：下载 HTTPS installer、校验固定 SHA-256，
再通过已发布的 installer acquisition interface 执行真实的 `acquire-release`。它不使用 `get.docker.com`，不携带
产品配置或 secret，也不会在 first-run service 尚不存在时虚构 install 参数或宣称实例已经安装。当前
`cloud-plan` 保持 blocked，直到签名 installer、Personal release、first-run service 和 edge 真实可用。

创建后用户进入私有实例 first-run URL，而不是进入一个 ContextOctopus 托管工作区。远程实例只从 443 或批准的
私网/tunnel 暴露统一 edge；OC App/MCP 内部端口不直接公网监听。Agent 仍由 Distribution 做设备授权。

## 路径 C：已有服务器

1. 用户提供 SSH 主机并选择专属绝对目录，默认 `/opt/contextoctopus`。
2. doctor 读取主机容量、Docker/Compose、端口和 Compose project 列表，只返回数量与产品名冲突，不泄露其他
   workload 名称。已有 80/443 是允许的 warning，不是要求停掉现有 ingress。
3. 安装 release 只能认领 ContextOctopus project、网络和实例根；Compose policy 禁止 `container_name`、build、
   privileged、host namespace、device、external network、未固定镜像、非 owned bind 和全局 prune。
4. `ingress-plan --target existing-server --hostname ...` 只生成 loopback upstream 的 Nginx/Caddy 片段。用户 review、
   用 edge 原生命令校验并显式 reload；安装器不编辑 edge、不开放防火墙。
5. HTTPS ready 后，用公网 origin dry-run/apply 同一 `owner-identity`；只有 HTTPS 可通过远程校验。随后再走
   Distribution handoff。

## 基础运维闭环

- `status`：区分 installed、live、ready；只返回 service/state/health 和声明探针。
- `diagnostics`：汇总 release 指针、运行状态、磁盘余量和收据 allow-list；不读取日志、配置值或任意扩展字段，
  不自动上传。
- `backup`：可信 writer adapter 真实暂停并 drain，固定调用现有 recovery owner，逐 owner 取回、解密并校验，
  恢复 writer 后才生成绑定 instance/release/operation 的绿色证据。Personal writer adapter 已实现并做过
  真实 Compose stop/状态观察/恢复演练；不接受人工勾选替代。
- `update`：签名 + doctor + 当前实例备份证据 + pull 完成后才停旧服务。相同 data format 失败会重新启动并探测
  旧 release；旧探针未通过就标 `rollback-failed`。
- `rollback`：只允许回到同 data format 的 `previous`；重新验签、验配置和 Compose，上一版本探针通过后才换
  指针。失败时恢复当前版本且不改指针；它不恢复数据。
- `restore`：每个 owner 恢复到全新隔离目录。CLI 默认只计划；显式 `--apply` 调用固定 recovery argv，
  并仅对完整 Personal release 启动零端口候选，执行 Account/Project/Work/Experts/OpenViking 业务探针。
  探针全绿只产生 `cutover_allowed=true`，不会自动切流。
- `restore-cutover`：先展示计划；只有 `--confirm-operation` 与恢复 operation ID 完全一致并显式 `--apply`
  才停写、保留原三类数据根、换入候选并重跑业务探针。任一步失败都会放回原数据与旧 OpenViking client，
  重启并探测原栈；原栈探针不绿时只报告人工恢复，不伪称已回滚。

## 当前可以验收与不能声称的内容

现在可以在签名 fixture/release 上验收：三种 plan、read-only doctor、release/签名/Compose policy、实例锁和目录、
dry-first 安装/更新、同格式失败回退、备份证据、隔离恢复、脱敏诊断、existing ingress plan、云入口计划和
Distribution handoff。

现在仍不能声称“普通用户已可从官网一键安装”：本地五服务、首次启动、writer maintenance、非空恢复业务探针、
显式 cutover 与自动回滚已经完成；但首次正式多架构签名 release 尚未产出，远程 HTTPS profile 也未批准发布。
完整 blocker 以 `deployment/personal-runtime.json` 为准，任何文案、官网按钮或 Marketplace 提交都不能绕过
这个机器 gate。

设计依据：[实例部署设计](../design/50-delivery/instance-deployment.md)、
[实施计划](../briefs/contextoctopus-private-deployment-execution-plan.md)、
[Personal runtime 选择](../briefs/contextoctopus-personal-runtime-selection.md)。
