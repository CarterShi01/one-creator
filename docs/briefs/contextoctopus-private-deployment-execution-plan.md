# ContextOctopus 私有部署实施计划

> **2026-11-08 terminal amendment:** the active implementation sequence is now
> the [local-first Personal delivery execution plan](contextoctopus-local-first-personal-delivery-execution-plan.md),
> governed by the [terminal product design](../design/50-delivery/local-first-personal-product.md).
> This earlier plan remains useful implementation history but no longer owns
> the base runtime selection where it conflicts with that authority.

状态：in progress

日期：2026-10-29

Owner：Delivery / Deployment

## 目标与非目标

目标是让同一 Personal 实例通过本机、推荐云、已有服务器三种入口安装，并提供同样的检查、更新、
回滚、备份、恢复和 Agent 连接体验。部署基础能力不按许可证裁剪。

第一阶段不做多实例 SaaS 控制面，不把工作数据上传官网，不把当前创始人 core 主机声明成通用镜像，也不重写
已有 Distribution、owned backup 或 recovery 引擎。

## 产品验收路径

每条路径都必须通过以下同一张验收表：

1. 空白主机运行 `doctor`，失败项给出可执行的修复说明且不修改主机。
2. 安装固定 release，所有持久数据落在一个显式 data root，生成无 secret 的安装收据。
3. 浏览器完成实例 owner 首次设置；官方账号不可用时仍能继续。
4. 一个 Agent 通过 Distribution 连接并完成 MCP discover/open/invoke。
5. 重启主机后实例自动恢复，`status` 能区分 live、ready 与业务 probe。
6. 执行备份并做隔离恢复验证；源实例丢失场景仍能凭保留材料恢复。
7. 正常更新成功；镜像启动失败会自动切回；迁移后失败会停住并要求恢复，不伪装回滚。
8. 从本机迁移到云主机后，Project/Work/Expert 与 Agent credential policy 符合合同。

## 分期实施

### P0：边界、契约与只读检查（本轮）

- 建立 `deployment/` 产品入口，与 `distribution/`、`ops/` 明确分工。
- 定义三种 target 的稳定 plan schema；三种 plan 必须解析到同一 Personal profile。
- 实现无第三方依赖的 `plan` 与 `doctor`，支持人类输出和 JSON，检查 OS/架构、Docker Engine、
  Compose、CPU、内存、磁盘、实例目录与目标特有条件。
- 所有检查均只读；不读取或打印 secret；云 target 只检查主机，不静默调用云 API。
- 为本机 Linux、Docker Desktop、云 Linux、已有服务器共存和失败路径增加离线 selftest。
- 当前没有可发布 Personal release 时，安装状态必须明确为 blocked，而不是转调 core 部署器。

退出条件：计划和 doctor 有稳定 schema、测试通过、设计文档可回答职责与商业版边界。

### P1：Personal runtime 与可重复安装

- 从 owner Compose fragments 选择 Personal 最小闭环：OC App、Cockpit、Project/Work/Expert 必需存储，以及
  实例 ready 后交给 Distribution 的无密钥 handoff；Personal runtime 不包含 Agent/Hand。Prefect/Omnigent
  的高级运行模式保持可选，不能成为首次看到 UI 的前置条件。
- 删除当前 core 环境特有的 Tailscale、Windows bridge、多 resident、固定域名与主机路径假设。
- 在 CI 构建多架构 OCI 镜像；基础镜像和外部镜像全部固定 digest，生成 SBOM、provenance 和签名。
- 发布 `contextoctopus.release/1` manifest，包含 config schema、data format、探针与恢复兼容范围。
- CI 使用 Sigstore keyless `sign-blob --bundle` 签名 manifest；安装器用固定 GitHub Actions workflow
  identity 与 OIDC issuer 执行 `verify-blob`，不接受任意 identity regexp。官方
  [blob signing](https://docs.sigstore.dev/cosign/signing/signing_with_blobs/) 文档建议 bundle，因为其中同时携带
  signature、certificate 与透明日志证明。
- `install` 只消费 release，不要求 Git checkout；随机生成本地 secret，配置文件 0600，Compose project 隔离。
- 本机离线包、已有服务器下载器和云 first-boot 共用同一 archive acquisition：受限手工解包，拒绝路径穿越、
  link/device、重复/额外成员和体积膨胀；manifest 摘要及固定 Sigstore 身份全绿后才原子提交 release 目录。
- local 只监听 loopback；remote 默认引导私网或 443 edge，不公开 MCP 内部端口。

退出条件：三种入口在干净 fixture 主机安装相同 release；重跑幂等；卸载默认保留 data/backups。

当前选择已冻结为 OC App + Cockpit + Kanboard + OpenViking，并由 Distribution 在 ready 后连接一个外部
Agent；Omnigent、Prefect 和企业组件延期为可选深度。resident Hermes 不属于延期组件，而是明确排除在
Deployment release 之外：它只能作为外部 Agent 经 Distribution 连接，避免基础服务依赖将被替代的 Agent
实现。机器 gate 位于
`deployment/personal-runtime.json`。Personal 组合根现在通过 `OC_RUNTIME_PROFILE=personal` 在 import 和对象图
两层排除 Hermes、Prefect 与 Omnigent Server，并用 provider-neutral unavailable adapter 保持基础 API 可解释；
当前仍 blocked：OC App 依赖源码挂载，Personal 专用依赖锁及无可选 SDK 镜像证据尚未发布，Cockpit 是两机
Tailscale 拓扑，Kanboard 未固定 digest，Personal 空库初始化/ingress/writer drain/恢复业务探针/release CI
尚未完成。Account 已有空库限定的首个 Owner identity bootstrap；Deployment 已用固定容器命令编排成 dry-first
`owner-identity`，只预授权 WorkOS 邮箱，不新建身份系统或本地密码。剩余 first-run 阻塞是发布镜像必须完成
owned storage 的初始化与激活，而不是重做账号协议。
详细取舍见 [Personal 最小 Runtime 选择](contextoctopus-personal-runtime-selection.md)。

### P2：统一生命周期

- `status/doctor/logs` 输出相同结构化诊断包，并默认脱敏。
- `update` 强制 preflight + verified backup；release 与数据格式兼容决定 restart、code rollback 或 restore。
- 复用 `storage/owned_backup.py` 与 `ops/recovery/`，增加 Deployment 管理的 owner selection 和维护窗口，
  不执行 manifest 中任意命令。
- 支持本地目录、用户自有对象存储两种 backup target；加密 key 只在实例侧。
- Cockpit System 页面消费同一 lifecycle API，不另外实现一套 shell 运维。

退出条件：断电/磁盘满/备份失败/新镜像不健康/不可逆迁移失败均有自动化证据和真实恢复演练。

当前已落地的 P2 基础：实例维护锁、与当前 release 及全部 recovery owner 绑定的备份证据、同格式失败自动
重启旧 release、迁移尝试后失败强制 `restore-required`、无密钥 Agent handoff，以及只输出 allow-list 字段的
脱敏 diagnostics。尚未具备的 P2 退出条件是跨 data format 的真实数据迁移 adapter。Personal writer
maintenance、多 owner 隔离恢复后的业务探针、显式 cutover 与自动回滚已由非空 Project/Work
真实容器演练覆盖，不再是发布 blocker；不能用布尔开关或模拟收据替代这组证据。

### P3：推荐云一键部署

- 第一家推荐云只做很薄的 provider adapter：选择规格、生成 cloud-init/user-data、等待实例 ready、返回 URL。
- 用户直接向云商付费；官网不代理主机账单。云 API token 使用短期浏览器/云商授权，不进入实例日志。
- Marketplace image 预装 Docker；cloud-init 只下载并校验固定 installer，再调用其真实
  `acquire-release` 接口准备已验签 release。安装与 first-run 必须由已发布并实机验收的 first-login wrapper 继续，不能在
  user-data 中虚构 CLI 参数或复制 lifecycle 逻辑。
- 提供成本、地区、最低/推荐规格、备份盘和删除责任的明确确认页。
- Marketplace image 可以优化速度，但必须与通用 installer 共享 release 和升级合同。

退出条件：API 创建和云商控制台部署都能落到同一收据，用户可在无官网控制面的情况下继续运维。

首个适配器按 DigitalOcean 的公开合同设计：Droplet 创建时可从控制台、API 或 `doctl` 提供
[user data](https://docs.digitalocean.com/products/droplets/how-to/provide-user-data/)，由 cloud-init 在首次启动
以 root 应用；API 的 `user_data` 上限为 64 KiB，且创建后不能修改。因此 user data 只能是短小、固定版本的
bootstrap，不能塞入产品配置或长期 secret。cloud-init `runcmd` 使用 argv list 而不是 shell string，并使用
`/run` 而非 `/tmp`。Docker 采用
[官方 apt repository 安装流程](https://docs.docker.com/engine/install/ubuntu/)；官方明确不建议在生产中使用
`get.docker.com` convenience script，所以一键部署也不能用便利脚本绕过版本和升级政策。

面向普通用户优先采用 DigitalOcean Marketplace 的 provider-hosted checkout，而不是让官网代持云 API
token。Marketplace 的 [Droplet 1-Click App](https://docs.digitalocean.com/products/marketplace/droplet-1-click-apps/)
本来就支持用户在控制台登录、选择规格并直接创建主机。后续若为了官网内向导引入 OAuth，也只能使用
authorization code + PKCE、最小 `droplet:create/read` scope、短期 token 和显式 revoke；它不是第一版依赖，
不能让“一键部署”反向变成 ContextOctopus 托管用户云账号。

### P4：已有服务器与迁移

- 增加端口、反代、磁盘、容器名、网络、cgroup、SELinux/AppArmor、已有 Docker workload 共存检查。
- 默认不接管系统 Nginx；生成可复制的 Caddy/Nginx snippet 或使用独立 tunnel。
- 提供 `export → transfer → isolated restore → verify → switch endpoint → reconnect` 迁移流程。
- Agent credential 不随数据包裸复制；迁移后按保留 policy 轮换或重新签发。

退出条件：在有其他 Compose project 的主机上安装/更新/卸载不会重启、删除或 prune 非本产品资源。

### P5：企业能力（不阻塞基础部署）

- Enterprise 仍消费同一 release/lifecycle；增加多人、OIDC/SCIM、权限、审计、集中 fleet 状态和 HA profile。
- 官方控制面只接收用户授权的实例元数据和诊断摘要；远程动作使用短期、可审计授权。
- Personal 与 Enterprise 不分叉成两套安装器或两套数据格式。

## 当前代码结构

```text
deployment/
  README.md                 # 用户/维护者边界和当前 gate
  contextoctopus.py         # acquire/install/update/rollback/recovery/connection 入口
  model.py, doctor.py       # 三种 placement 与只读主机检查
  release.py, signature.py  # 不可变 release 与固定 CI 身份
  instance.py, compose.py   # 私有实例、维护锁与 Compose project
  acquire.py                # 在线/离线 release 的同一签名获取边界
  executor.py, update.py    # 安装、更新、同格式失败回退
  rollback.py               # 用户主动的同格式 previous 回滚
  backup.py, restore.py     # 复用 owner recovery 的备份与隔离恢复
  diagnostics.py            # 可分享但默认不上传的脱敏诊断包
  personal-runtime.json     # Personal 最小服务选择与真实 blockers
  providers/                # 薄云商入口；不持有用户云 token
  schemas/                  # 语言中立 release 结构合同
  tests/selftest_deployment.py
```

## 当前实施进度

| 阶段 | 当前结果 | 尚未放行的门 |
| --- | --- | --- |
| P0 placement / doctor | 三条 placement、只读 doctor、稳定 JSON 与失败说明已实现 | 真实 Personal release 未发布时 install-ready 仍为 false |
| P1 获取 / 安装 | HTTPS 与离线 archive 共用受限解包、manifest digest、固定 Sigstore 身份；安装 dry-first，Compose 与实例边界已执行；Personal 组合根不导入/构造 Hermes、Prefect 或 Omnigent Server | repo-less images、Personal 独立依赖锁/制品证明、同实例 Cockpit、release CI |
| P2 生命周期 | status、脱敏 diagnostics、证据绑定 update、自动失败回退、显式同格式 rollback、writer maintenance、备份、隔离 restore、业务探针、显式 cutover 与自动原栈回滚已实现 | data migration adapter |
| P3 推荐云 | DigitalOcean Marketplace 无 token 决策、prepare-only cloud-init、签名 installer、IP-TLS ingress contract、fresh receipt binding、可恢复 first-login，以及固定 Packer image/systemd/清理/官方校验候选均已实现并离线测试 | 真实 snapshot 与 Droplet 首登、续期、重启、恢复、Vendor Portal 审核未完成，入口保持 blocked |
| P4 已有服务器 | workload/端口/Compose 冲突 doctor 与 review-only Nginx/Caddy 片段已实现 | 干净/有负载真实主机的完整演练 |

所有 placement 的便携 Compose 只允许一个 loopback `8787`；recommended-cloud 的 Marketplace 主机层
用公网 `80` 完成独立证书验证，由 Caddy 独占公网 `443` 并只反代该 loopback edge。doctor 与 executor
绑定同一份新鲜 ingress receipt，不能用端口占用冒充受管入口。OC App/MCP `8932` 保留在实例网络。首次 Owner 复用 Account 的短期单次空库协议，Agent 连接仍由
Distribution 在 ready 后认领，没有增加新的身份或 Agent 安装概念。

## 风险与决策门

- **最小 runtime 尚未切出**：这是当前最大产品阻塞，不以文档或 doctor 通过替代真实安装验收。
- **Cockpit 仍是公网边缘形态**：Personal 需要同实例部署和 first-run，不能沿用当前两机 Tailscale 拓扑。
- **数据不只一个 SQLite**：OpenViking、Kanboard、Prefect、Omnigent 与 Agent home 各有 owner；完整恢复
  必须由 owner 合同证明，不能把目录压缩成功当业务恢复成功。
- **Docker 不等于无运维**：镜像发布、磁盘预留、日志轮转、备份目标、证书和架构兼容仍须产品化。
- **推荐云不是专有后端**：provider adapter 随时可替换；核心 installer、release 和收据不得出现云商语义。

## 本轮证据清单

- 设计文档解释三条路径、三层职责、账号、商业版和生命周期边界。
- deployment selftest 覆盖三路径、恶意 archive、签名、配置、Compose、实例锁、first Owner、更新/回退、
  手动 rollback、备份证据、隔离恢复、diagnostics、ingress、cloud plan 与 Distribution handoff。
- Recovery 原引擎 37 项和 final review 10 项通过；Distribution managed lifecycle、uninstall、MCP bridge 通过。
- Account hash-only recovery 通过；Panel 42 项通过；Web `/app#bootstrap` UI contract 4 项 Chromium 通过。
- design index 重新投影无差异。ADR validator 只剩 5 个既有无关问题和 2 个既有 research warning；未由本任务
  新增错误，也未修改这些无关文件。
- OC App Account HTTP 全进程回归被既有 Contexture 依赖错配阻断：vendored package 不导出
  `ExplicitSchemaTool`。该问题归入 repo-less immutable image/依赖锁定 release gate，不降级或跳过测试。
- 详细命令与结论见 [交付证据](../evidence/contextoctopus-private-deployment-2026-10-29.md)。
- 分切片提交并推送 `origin/master`；不纳入工作树中与本任务无关的现有修改。
