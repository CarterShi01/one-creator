---
doc: plan
title: "Distribution 经 OC App REST 引导：单一外部门面规格与后续迁移计划"
status: approved
owner: architect
summary: "Distribution 保持内部薄引导安装器；首次安装、修复和卸载通过 OC App 的永久 REST bootstrap 面完成，安装成功后的 Agent 业务能力才走 MCP。"
last_reconciled: "2026-08-24"
---

# Distribution 经 OC App REST 引导：单一外部门面规格与后续迁移计划

> **状态：已纳入获批的统一迁移计划，按总计划顺序实施。** Distribution 优化 session 已结束，最新
> 基线为 `d8de94a1`；此前“等待另一 session”的前置条件已经解除。后续实施顺序、统一 Host、Runner、
> Hermes、`core_edge` 与 External 的联动，以
> [`oc-app-single-facade-internal-runtimes-implementation-plan.md`](oc-app-single-facade-internal-runtimes-implementation-plan.md)
> 为准。本文件继续承担 Distribution bootstrap 的专项协议规格。
>
> **与既有方案的关系：**
> [`distribution-final-shape-spec-and-plan.md`](distribution-final-shape-spec-and-plan.md) 已把 Distribution
> 收敛为薄引导安装器。本文件不重做那次内部优化，只补上它尚未解决的外部边界：Distribution 不再
> 独立暴露应用 API，所有外部驱动统一先进入 `oc_app`。

---

## 0. 最终裁定

1. **`oc_app` 是 OC 唯一的外部应用门面。** Cockpit、Installer、Runner Node、Infra Agent 和 Hand
   不直接访问 Distribution、Runner、Infra 或 Provider 的私有地址。
2. **Distribution 是内部组件，不是第二个公网控制面。** 它继续拥有 target adapter、release、
   owned-file 事务、rollback、doctor 与对称 uninstall；`oc_app` 只提供认证后的 REST 门面，不重写
   安装算法。
3. **REST bootstrap 是永久能力，不是临时兼容层。** 首次安装时尚无 MCP；修复时 MCP 可能正是坏掉
   的部分；卸载也不能依赖即将被摘除的 MCP。因此 join/sync/repair/leave 永远可只靠 HTTPS REST 完成。
4. **MCP 是安装后的 Agent 能力面，不是 bootstrap 协议。** Distribution 的任务是把宿主接到
   `oc_app /mcp`；接通以后，业务 tools/prompts/resources 才走 MCP。
5. **身份与准入归 `oc_app` Account。** 邀请、enrollment、principal、凭证签发/撤销和审计不归
   Distribution；Distribution 只消费一个已认证、已授权、scope 足够的调用上下文。
6. **制品生成与外部授权分离。** Distribution 预先生成确定性、content-addressed artifact；`oc_app`
   鉴权、选 release 并流式返回或内部委托读取，绝不在请求路径临时拼业务包。

一句话：

> **安装前和修复时走 `oc_app` REST，安装后 Agent 业务走 `oc_app` MCP；Distribution 永远在门后。**

## 1. 为什么 Distribution 特殊

这是一个 bootstrap dependency，不是外部门面的例外。

```text
普通业务调用：Hand 已有 MCP 注册 → oc_app /mcp → Domain

首次安装：    机器尚无 MCP       → oc_app REST → Distribution → 写入 MCP 注册
修复：        MCP 可能已损坏      → oc_app REST → Distribution → 修复并原生验证
卸载：        MCP 即将被摘除      → 本地 ledger + 必要的 oc_app REST → 对称卸载
```

若要求首次安装也经 MCP，会形成循环依赖：必须先装 MCP 才能调用安装 MCP 的能力。REST bootstrap
就是打破这个循环的最小入口。

## 2. 目标拓扑

### 2.1 安装前

```text
用户机器上的最小 oc launcher
        │ HTTPS REST
        ▼
oc_app Bootstrap / Distribution Facade
        │ authenticated application call
        ▼
内部 Distribution
        │
        ├── target manifest / artifact
        └── 本机 installer 执行 owned-file transaction
                │
                └── 写入 oc_app MCP 注册 + 原生连通性验证
```

### 2.2 安装后

```text
Claude Code / Codex / Hermes
        │ MCP
        ▼
oc_app /mcp
        ▼
Domain tools · prompts · resources
```

### 2.3 修复与卸载

```text
oc sync / repair / doctor / leave
        ├── 本地安装 ledger 仍是 owned-file authority
        └── MCP 不可用时仍可通过 oc_app REST 取 manifest/artifact
```

客户端只配置一个平台地址，例如 `OC_APP_BASE_URL`；不再知道 `distribution:8950`、内部容器名或
第二套 token。

## 3. 职责与真相边界

| 对象 | 唯一 owner | 说明 |
|---|---|---|
| Account、principal、邀请、credential、revocation | `oc_app/domains/account` | 外部门禁与审计事实 |
| Target capability 与安装计划 | `distribution/` | CC/Codex/Hermes 的静态引导差异 |
| Artifact bytes、manifest、digest | `distribution/` | 确定性、可缓存、可校验的发布物 |
| 本机安装文件 ownership | `~/.oc/installations/...` | installer 写下的本地账本；卸载读同一本账 |
| 业务 tools/prompts/resources | `oc_app` Domain/Workflow | 只 live 提供，不进 Distribution 包 |
| 业务与账户持久化 | Storage Catalog 指向的介质 | `oc_app` 拥有语义，Storage 托管字节 |

禁止事项：

- `oc_app` facade 不复制 planner/renderer/applier；只调用 Distribution 的稳定内部 seam。
- Distribution 不签发用户身份、不判断 founder/member、不维护第二份 admission authority。
- artifact 不携带业务 Profile/Prompt/Tool 正文。
- installer 不绕过 `oc_app` 去访问内部 Distribution 服务。
- repair 不依赖一个健康的 MCP 连接。

## 4. REST 契约草案

路径名称在实施前可微调，但能力边界固定。建议统一在 `oc_app` 下：

| Method / Path | 用途 | 鉴权 |
|---|---|---|
| `GET /v1/bootstrap/oc` | 下载最小、稳定 launcher | 可公开，但必须固定来源并校验发布签名/摘要 |
| `POST /v1/bootstrap/sessions` | 邀请码、设备授权或既有账户换短期 bootstrap session | 一次性凭证或已登录账户 |
| `GET /v1/distribution/targets/{target}/manifest` | 选择 channel/release，返回 digest 与兼容信息 | `distribution:read` |
| `GET /v1/distribution/artifacts/{digest}` | 按 digest 取得不可变 artifact | `distribution:read` |
| `POST /v1/distribution/receipts` | 回传 prepared/applied/verified/rolled_back 结果 | `distribution:write-receipt` |

约束：

- bootstrap session 短期、可撤销、最小 scope；不能复用内部服务 token。
- token 不放 URL、不写日志、不烙进 artifact；正式 MCP 凭证由 Account/部署 verifier 管理。
- artifact 必须以 digest 寻址；客户端下载后先验 digest/signature，再解包。
- receipt 只记录安装事实和错误码，不上传用户私有文件正文。
- `doctor`、apply、rollback、uninstall 在客户端执行；REST 不远程操作用户文件系统。

若未来 artifact 体量需要对象存储/CDN，外部请求仍先到 `oc_app` 做身份和 release 选择；它可以返回
短期 signed URL。这个优化不改变“唯一应用门面与 authority 在 `oc_app`”的边界。

## 5. 客户端状态机

```text
unjoined
  → bootstrap_authenticated
  → manifest_resolved
  → artifact_verified
  → prepared
  → target_native_validated
  → committed
  → mcp_verified
  → joined

任一步失败
  → rollback_pending
  → rolled_back
```

关键纪律沿用现有 Distribution：

- 未知文件默认不动。
- prepare 后先做目标原生验证，成功才 commit。
- pending receipt 足以精确回滚。
- `oc leave` 只读安装时写下的 ownership ledger，不猜文件名和正文。
- 相同 manifest/digest 的 sync 是 no-op。

## 6. 与 Runner、Infra 的协议分工

MCP 只面向 Agent 能力，不强行成为所有机器协议：

| 调用者 | 对外协议 | 原因 |
|---|---|---|
| Installer / `oc` CLI | REST | pre-MCP、repair、uninstall 必须独立于 MCP |
| Runner Node | REST 主动 pull/heartbeat/result | 节点不开放入站端口 |
| Infra Agent | REST 主动 pull/status/receipt | 特权操作在目标机执行，不暴露 Docker/socket/shell |
| Cockpit | REST/SSE | 人面会话、查询与控制 |
| 已接入的 Hand | MCP | tools/prompts/resources 的 Agent 原生能力面 |

这些协议都由 `oc_app` 认证、授权、审计；背后的内部组件不独立暴露业务 API。

## 7. 分阶段实施计划

### 前置门：确认 Distribution 优化基线（已满足）

截至 `d8de94a1`，前置 session 已结束；正式实施 P0 时仍要复核：

1. 当前优化 session 已合并到目标分支；
2. `distribution/README.md` 与实现一致；
3. Distribution 自测全绿并记录命令/结果；
4. 新的内部模块结构冻结，本计划重新做一次 seam audit；
5. 不存在另一个 session 同时修改相同文件。

### P0 — 冻结契约与基线

- 为 join/sync/repair/leave 抓取当前黄金行为。
- 冻结 manifest、artifact、InstalledState、pending receipt 的 wire/file shape。
- 找出 Distribution 最小内部 seam：resolve release、open artifact、record receipt；不从 HTTP handler
  反向 import 私有实现细节。

**Gate：**现有安装/升级/tamper/rollback/uninstall 测试全绿；本阶段只加测试和文档。

### P1 — 在 `oc_app` 增加 REST facade（加法）

- 由 Account principal 和 policy 守 bootstrap/distribution REST。
- facade 调用 P0 的 Distribution seam；先与现有 `:8950` 服务并存。
- 加路径、scope、越权、撤销、digest、日志脱敏测试。

**Gate：**同一 manifest/artifact 经旧端点与 `oc_app` facade 得到相同有效载荷；身份隔离全绿。

### P2 — CLI 切换到 `oc_app` REST

- `oc join/sync/runner install/activity install` 只读取 `OC_APP_BASE_URL`。
- 删除客户端对 Distribution host/port 的认知。
- 保留本地 repo fast-path 仅用于开发；生产与外部机器一律走 facade。

**Gate：**在一台无仓库、无 MCP 注册的干净机器上完成 join；随后 MCP 原生验证成功。

### P3 — Repair/leave 与 receipt 收口

- 断开/破坏 MCP 注册后，证明 `oc doctor` 能诊断、`oc sync/repair` 能恢复。
- 证明完全无 MCP 时 `oc leave` 仍能从本地 ledger 对称卸载。
- 安装状态回执经 `oc_app` 落审计面；不上传本机私有正文。

**Gate：**fresh install、broken-MCP repair、offline/local leave 三条真实链路全绿。

### P4 — 身份 authority 迁回 Account

- 将 `distribution/admission.py` 的签发/撤销/owner 语义迁入或映射到 Account authority。
- Distribution 只接收已认证调用上下文；删除第二份身份账本和第二套外部 token。
- 灰度期双读对账，确认所有活凭证均可解释后再切换。

**Gate：**签发、吊销、owner 隔离、一次性明文与审计契约全绿；无孤儿 credential。

### P5 — 关闭独立外部端点

- 客户端和 Cockpit 已无 `:8950` / `OC_DISTRIBUTION_URL` 依赖后，取消 Distribution 的宿主端口映射。
- 删除 `core_edge` 对 `/oc`、`/bundle/*`、`/admission`、`/v1/hands*` 的分流。
- Distribution 可保留内部进程，也可在 seam 足够薄时成为 `oc_app` 进程内模块；这是部署选择，外部契约不变。

**Gate：**仓库搜索无外部 Distribution URL；从外部只能经 `oc_app` 完成全部生命周期。

### P6 — 文档、声明与漂移门

- 更新 `distribution/README.md`、根 README、当前 design canon 和部署 runbook。
- Infra 声明把 Distribution 标成 internal-only；Doctor 检查内部健康而不是公开端口。
- 加 CI gate：客户端不得出现内部 service name/port；Distribution 不得重新拥有 Account/业务语义。

**Gate：**架构、Distribution、OC App、安装 E2E 与文档校验全绿。

## 8. 回滚策略

- P1/P2 期间保留 facade feature flag：客户端可临时切回旧端点，但不改变 artifact/ledger 格式。
- 切换只改传输入口，不在同一阶段重写 planner/renderer/applier。
- P4 身份迁移必须先双读对账，不能一次删除旧账本。
- P5 关闭端口前保留最近一版部署配置；回滚只恢复入口，不恢复第二份 authority。

## 9. 验收标准

- 一台从未接入 OC 的机器只知道 `oc_app` 地址即可安装。
- 安装开始前没有 MCP；安装结束后 MCP 可用，证明不存在循环依赖。
- MCP 配置损坏时仍可 repair；无 MCP 时仍可 leave。
- 外部网络看不到 Distribution、Runner、Infra 的业务端口。
- `oc_app` 是唯一认证、授权、审计门面。
- Distribution 保持 target-neutral、业务无关、事务可回滚。
- 客户端未知文件零触碰；artifact digest/signature 校验不可绕过。

## 10. 本轮明确不做

- 不在当前 Distribution 优化 session 尚未结束时修改其代码。
- 不重写现有安装事务、target adapter 或 release builder。
- 不把 MCP 改造成 bootstrap 协议。
- 不在 `oc_app` 请求线程里执行用户机器上的文件操作。
- 不把 Infra 任意 shell、Docker socket 或 Provider 原始凭证暴露成 REST。

## 11. Review 时需要确认的四个问题

1. 最小 launcher 是否允许匿名下载，还是必须先走设备码页面；无论哪种，artifact 都必须认证并校验。
2. `OC_APP_BASE_URL` 是否作为唯一平台地址，MCP URL 从 bootstrap manifest 派生。
3. artifact 初期由 `oc_app` 直接流式返回，还是第一版就使用短期 signed URL。
4. P4 是否直接复用 Account credential，还是定义独立但由 Account 托管的 `bootstrap_session` credential kind。
