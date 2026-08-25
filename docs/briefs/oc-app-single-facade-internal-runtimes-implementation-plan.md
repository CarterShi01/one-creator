---
doc: plan
title: "OC App 单一门面、内部运行时收口与 External 整理实施计划"
status: approved
owner: architect
baseline_commit: "d8de94a1"
last_reconciled: "2026-08-24"
summary: "将 WorkItem/Kanboard、Execution/Runner/Prefect、Hermes 和 Distribution 统一收口到 OC App 的领域与集成边界；OC App 在 :8932 同时提供 MCP 与 REST，删除 core_edge 和独立业务端口，并将 external/ 整理为真实外部运行依赖目录。"
---

> **历史计划：** 单一进程门面的迁移证据仍有效；其中 `RestSurface -> Tool` 和顶层
> `read_models` 方案已被
> [`oc-app-two-surfaces-one-application-api-plan.md`](oc-app-two-surfaces-one-application-api-plan.md)
> 替代。

# OC App 单一门面、内部运行时收口与 External 整理实施计划

## 0. 计划状态与实施边界

本计划基于 `origin/master` 的 `d8de94a1 feat: migrate runner execution to Prefect and Kanboard`
重新核实。它吸收并扩展
[`distribution-oc-app-rest-bootstrap-facade-spec-and-plan.md`](distribution-oc-app-rest-bootstrap-facade-spec-and-plan.md)，
是本轮统一迁移的总计划。

计划已由用户批准并进入实施。实施过程中遵守以下边界：

1. `oc_app` 是 OC 唯一的应用门面、身份边界、授权边界、审计入口和领域事实 owner。
2. Kanboard、Prefect、Hermes 等可以继续作为独立私有进程运行；“归入 `oc_app`”不等于把所有进程
   合并到一个 Python 进程，而是把业务模型、业务命令、授权和外部 API 归入 `oc_app`。
3. 外部调用者不能知道 Kanboard、Prefect、Runner Relay、Distribution、Account adapter 或 Cockpit
   Backend 的内部地址和凭证。
4. MCP 面向 Agent 的 tools/prompts/resources；REST 面向人类客户端、Installer 和内部 Worker。机器协议
   不为了形式统一而强行使用 MCP。
5. Distribution 的 pre-MCP bootstrap 是永久 REST 能力，不是绕过 `oc_app` 的例外。
6. 本轮不重新设计 `infra/`。仅允许为统一门面、删除端口和更新声明而做必要的机械适配。
7. 本轮不改变刚落地的 Prefect/Kanboard 执行语义，不在协议迁移同时进行数据迁移或版本升级。

实施进度（证据在 `docs/work/wi_oc-app-single-facade/`）：

| 阶段 | 状态 | Receipt |
|---|---|---|
| P0 决策锚与基线 | completed | `p0-baseline-receipt.md` |
| P1 统一 MCP + REST Host | completed | `p1-unified-host-receipt.md` |
| P2 Cockpit REST/read model 迁移 | completed | `p2-p3-cockpit-account-receipt.md` |
| P3 Account pre-auth/session 迁移 | completed | `p2-p3-cockpit-account-receipt.md` |
| P4 Hermes Agent Run 迁移 | completed | `p4-hermes-agent-runs-receipt.md` |
| P5–P13 | completed | `final-acceptance-receipt.md` |

## 1. 最终架构裁定

### 1.1 “属于 OC App”到底是什么意思

一个能力属于 `oc_app`，必须同时满足：

- 它的业务名称、状态机和不变量由 `oc_app/domains/*` 定义；
- 它的公开命令与查询由 `oc_app` 发布；
- 调用先经过 `oc_app` 的 principal、policy、scope 和 audit；
- 外部产品只接收 OC 的稳定 ID 和错误语义，不接收底层产品的协议与内部凭证；
- 底层实现可以替换，而不改变客户端契约；
- 底层运行时只保存完成职责所需的技术状态，不能自行长出第二套 OC 业务 authority。

因此，目标关系是：

| OC 能力 | OC App owner | 私有实现/运行时 | 外部是否可直连 |
|---|---|---|---|
| WorkItem、Board、Card | `workitem` / `work_execution` | Kanboard JSON-RPC | 否 |
| 自动化执行、claim、run、HITL | `work_execution` | Runner Worker + Prefect | 否 |
| 交互式 Agent Run | `work_execution` 或明确的 Agent Run application service | Hermes Gateway/ACP | 否 |
| 身份、邀请、session epoch、bootstrap credential | `account` | Account repository/verifier | 否 |
| 安装目标、release 选择、artifact、receipt | `distribution` | 顶层 `distribution/` 的 installer engine | 否 |
| 人类读模型 | 对应 Domain + `oc_app/read_models` | Snapshot assembler | 否 |
| MCP 与 REST | `oc_app` HTTP Host | Contexture MCP/REST surfaces | 是，唯一入口 |

### 1.2 业务事实与运行时状态

“所有源数据都在 OC App”解释为**语义 ownership**，而不是所有字节必须存在 OC App 进程内：

- WorkItem 的 OC 语义由 WorkItem 域定义；Kanboard 可以保存其物理 Task 投影。
- Run 的业务归属、card/run fencing 和允许的状态变更由 WorkExecution 定义；Prefect 保存 flow、checkpoint、
  suspend/resume 等执行状态。
- Hermes 保存 provider-native session、模型上下文和 provider home；OC App 保存谁请求了什么 Agent Run、
  权限、业务关联和审计结果。
- 安装目标、release 选择和 receipt 是 OC App Distribution 的事实；用户机器的 owned-file ledger 是该机器上
  的卸载 authority，不能搬到服务端假装拥有用户文件。

禁止形成下列反向依赖：

- OC App 的业务 API 暴露 Kanboard Task/Column JSON-RPC；
- 客户端用 Prefect flow API 代替 OC 的 run API；
- Panel 直接访问 Hermes Relay；
- Installer 直接访问 Distribution 内部服务；
- Distribution 自己签发一套与 Account 平行的用户身份；
- `external/` 里的脚本直接决定 OC 的信任、审批或 WorkItem 状态。

### 1.3 目标拓扑

```text
                         public/tailnet boundary
┌──────────────────────────────────────────────────────────────────────────┐
│ Cockpit Panel · Agent Clients · oc CLI · Runner Worker                  │
└───────────────────────────────┬──────────────────────────────────────────┘
                                │ HTTPS
                                ▼
┌──────────────────────────────────────────────────────────────────────────┐
│ OC App :8932 — 唯一应用 Host                                             │
│                                                                          │
│ /mcp                       Agent tools/prompts/resources                  │
│ /v1/account/*              login/bootstrap 前后账户能力                  │
│ /v1/workitems/*            WorkItem/Board                                │
│ /v1/execution/*            Runner claim/result/HITL                      │
│ /v1/agent-runs/*           Hermes 交互式运行                             │
│ /v1/distribution/*         manifest/artifact/receipt                     │
│ /v1/bootstrap/*            pre-MCP join/repair/leave                     │
│ /v1/snapshot, card detail  人类专用读模型                                │
│ /oc, /bundle/*             有期限的旧 Installer 兼容路由                 │
│                                                                          │
│ ApplicationRuntime · Principal · Policy · Audit · Domain/Application     │
└───────────┬────────────────┬────────────────┬────────────────────────────┘
            │ private        │ private        │ private
            ▼                ▼                ▼
     Kanboard/Prefect   Hermes Gateway   artifact/storage adapters
            ▲
            │ private Prefect work polling / REST callback
      Runner Workers
```

端口终态：

| 端口 | 当前用途 | 终态 |
|---|---|---|
| `8932` | `core_edge` | OC App 唯一 Host，保留 |
| `8940` | OC App MCP | 取消宿主暴露；必要时仅迁移期内部兼容 |
| `8941` | Account API | 删除独立 Host 与端口 |
| `8948` | Cockpit Backend | 删除独立 Host 与端口 |
| `8950` | Distribution | 删除宿主端口；最终不需要独立 Host |
| `8970` | Runner/Hermes Relay | 删除独立 Host 与端口 |
| `4200` | Prefect | 保持容器网络内部 |
| `80/jsonrpc.php` | Kanboard | 保持容器网络内部 |

采用 `8932` 而不是把外界迁到 `8940`，是为了保留现有 Tailnet ACL 和部署入口；变化的是 `8932` 后面的
owner 从无业务语义的 path router 变成真正的 OC App Host。

## 2. 当前实现核实

### 2.1 已经正确或接近正确的部分

- `oc_app/domains/workitem` 与 `oc_app/domains/work_execution` 已经存在，业务入口已经在 Contexture Role 中。
- `oc-prefect` 和 `oc-kanboard` 没有发布宿主端口，符合私有运行时方向。
- Runner 自动化执行服务本身没有公开监听业务端口，符合 outbound-only Worker 方向。
- Cockpit REST 使用 Contexture `ApplicationRuntime` 和显式 `Route`，没有重新实现 Role/Tool 业务命令。
- Contexture 已提供 mountable MCP ASGI app 与 `RestSurface`，统一 Host 不需要新增框架能力。
- Distribution 已收敛为薄 installer：resolve/plan/render/package/apply/rollback/leave，未再携带业务
  Profile/Prompt/Tool 正文。

### 2.2 本轮必须修正的现状

| 现状 | 问题 | 目标 |
|---|---|---|
| `core_edge` 按路径转发五个应用 Host | 暴露出多个平行业务入口，edge 在掩盖 ownership 分裂 | OC App 自己拥有全部路由 |
| `oc_app/runtime.py` 只启动 MCP `:8940` | OC App 不是完整应用 Host | 同一编译结果挂 MCP、REST 和 Host projections |
| Cockpit Backend 自己编译 `oc_app.app` | 多进程重复编译、单独认证、单独端口 | 路由和 read model 迁入 OC App Host |
| Account `http.server` 单独运行 | pre-auth 能力正确，但被误实现成第二个服务 | 作为 OC App Host 的特殊匿名/半匿名路由 |
| Distribution `bundle_server.py` 公开 `:8950` | Installer 知道第二个服务，身份 ledger 重复 | OC App Distribution REST facade |
| Runner 调 `work-execution/*` MCP tools | Worker 使用 Agent 协议，边界不清 | 机器专用 REST，业务调用仍落到同一 Runtime/用例 |
| `runner/agent_relay.py` 与 `relay_server.py` | 交互式 Hermes 能力错误归在自动化 Runner | 迁到 OC App Hermes integration/application service |
| 顶层 `oc_adapter/` 同时被 OC App 和 Runner import | 新迁移留下共享 compatibility authority | 按 owner 拆回 WorkItem/WorkExecution 与 Runner runtime |
| Panel 配四个内部 URL/token | 浏览器侧知道内部拓扑 | 一个 `OC_APP_BASE_URL`，一个受管身份链 |
| `external/` 混合 active、planned、第一方逻辑、脚本和复盘 | 目录名无法表达真实承重 | 只保留真实外部运行依赖和配置 |

### 2.3 当前外部路由兼容表

迁移不能凭感觉改路径；下表是现有 `core_edge` 的实际行为：

| 路径 | 当前 upstream | 迁移后 owner |
|---|---|---|
| `/mcp` | `oc-app:8940` | OC App MCP surface |
| `/v1/*` | `oc-cockpit-backend:8948` | OC App REST surface/read models |
| `/v1/account/*` | `oc-account-api:8941` | Account 路由 |
| `/v1/agent-runs/*` | `oc-runner-relay:8970` | Hermes integration |
| `/oc`, `/bundle/*` | `distribution:8950` | Distribution compatibility facade |
| `/admission`, `/v1/hands*` | `distribution:8950` | Account credential/admission |

## 3. 目标代码边界

以下是方向性目录，不要求为追求目录美观而一次机械搬完；每次移动都必须同时完成 owner、import 和测试闭环。

```text
oc_app/
├── app.py                         Contexture application declaration
├── runtime.py                     统一启动入口，最终监听 :8932
├── http/
│   ├── application.py             ASGI composer；只组装 surface/route/lifespan
│   ├── auth.py                    bearer/session → Principal；无业务身份账本
│   ├── routes.py                  显式 REST Route 闭集
│   ├── health.py                  OC App 与私有依赖健康投影
│   └── compatibility.py           /oc、/bundle 等有退出日期的兼容路由
├── read_models/
│   ├── human.py
│   └── cockpit_snapshot.py        从 cockpit/backend 迁入
├── domains/
│   ├── account/                   用户、邀请、session、bootstrap credential
│   ├── workitem/                  Board/Card/WorkItem 语义
│   │   └── infrastructure/
│   │       └── kanboard.py        Kanboard 私有 adapter
│   ├── work_execution/            claim/run/fencing/HITL/complete/block
│   │   └── infrastructure/
│   │       ├── prefect.py         OC App 侧 verify/resume/read
│   │       ├── events.py
│   │       └── lease.py
│   ├── distribution/              release 选择、artifact policy、receipt
│   │   ├── service.py
│   │   ├── policy.py
│   │   └── http.py
│   └── infra/                     本轮不重构
└── integrations/
    └── hermes/
        ├── gateway.py             provider client
        ├── runs.py                Agent Run application adapter
        └── events.py              SSE/event translation

runner/
├── oc_runner/                     私有 Worker 与 ACP driver
│   ├── oc_app_client.py           只调用 OC App machine REST
│   └── prefect_state.py           Worker 自身 checkpoint/runtime 机制
└── package/                       opaque Runner 安装制品

distribution/
├── resolve/ plan/ render/ package/ apply/ targets/
│                                  target-neutral installer engine
├── cli/                            pre-MCP 客户端
└── bundle/                         迁移后不再拥有公开 HTTP server
```

关键约束：

- `oc_app/http` 只负责协议和身份转换，不复制业务用例。
- `oc_app/domains/distribution` 可以 import Distribution 的稳定 application seam；不能 import
  `bundle_server.Handler` 或模拟 HTTP 调自己。
- `distribution/` 的 planner/renderer/applier 保持纯粹，不 import OC App domain。
- `runner/` 不 import `oc_app/domains/*` 或 Kanboard adapter；它只依赖版本化 REST contract。
- `oc_app` 不 import Runner 的 Worker、ACP driver 或 systemd 安装实现。
- 顶层 `oc_adapter/` 在兼容迁移完成后删除，不保留成模糊的共享业务层。

## 4. 协议与身份设计

### 4.1 单一 base URL

终态客户端只配置：

```text
OC_APP_BASE_URL=https://<oc-app-host>
```

派生规则：

- MCP endpoint：`${OC_APP_BASE_URL}/mcp`；
- REST endpoint：`${OC_APP_BASE_URL}/v1/...`；
- bootstrap launcher：`${OC_APP_BASE_URL}/oc` 或稳定 `/v1/bootstrap/oc`；
- 不再分别配置 Distribution、Account、Cockpit Backend 和 Runner Relay URL。

迁移期可以读取旧环境变量并输出明确 deprecation warning，但生成的新配置和文档只能写
`OC_APP_BASE_URL`。旧变量退出前必须有仓库级负向检查。

### 4.2 同一 Host，不同暴露策略

统一 Host 不意味着所有路由使用同一种认证：

| 路由类型 | 认证来源 | Principal/权限 |
|---|---|---|
| `/mcp` | Account 托管 bearer/verifier | Agent/Hand scopes |
| Cockpit `/v1/*` | Panel session 或 bearer | founder/partner/project scopes |
| Runner machine REST | Runner credential | runner ID、project、execution scopes |
| Distribution manifest/artifact | bootstrap session 或 account session | target/channel/read scopes |
| Account authenticate/activate | pre-auth credential、密码或邀请码 | 成功后才创建 principal/session |
| `/health/live` | 无敏感信息，可匿名 | 只表达进程存活 |
| `/health/ready` | 私有或受限 | 可表达依赖 readiness，不泄露凭证/拓扑 |

统一点是：所有认证策略都由 OC App Host 选择，成功后统一转换成 Contexture `Principal`/Account caller，
不再让每个 sidecar 定义各自的 token 语义。

### 4.3 Runner machine REST 草案

Runner 当前五个 MCP 调用必须一一建立 golden parity，第一版不顺便重命名业务字段：

| REST 草案 | 对应当前能力 | 说明 |
|---|---|---|
| `POST /v1/execution/claims` | `next-work` | runner/project/capability 请求，返回 0 或 1 个 claim |
| `POST /v1/execution/card-context` | `card-context` | 取执行上下文；不直接查询 Kanboard |
| `POST /v1/execution/runs/{run_id}/block` | `block-card` | HITL 或失败阻塞，保留 fencing |
| `POST /v1/execution/runs/{run_id}/complete` | `complete-card` | 结果与摘要，保留幂等和 fencing |
| `POST /v1/execution/runs/{run_id}/heartbeat` | 后续显式化 | 只有真实需要时开放；不得先造空协议 |

实现要求：

- REST route 调用同一 ApplicationRuntime/WorkExecution application service，不复制控制器逻辑；
- 返回稳定 error code，如 `claim_conflict`、`run_superseded`、`project_forbidden`；
- retry-safe 命令带 idempotency key；
- runner credential 只能操作自身已领取且被授权项目的 run；
- Runner 仍主动出站，不增加监听端口；
- ACP driver 若需要 Agent MCP 工具能力，可以在执行上下文中得到受限 MCP endpoint/token；这不等于 Runner
  控制协议继续使用 MCP。

### 4.4 Hermes Agent Run REST 草案

保留现有 `/v1/agent-runs` 客户端契约，替换实现 owner：

- `POST /v1/agent-runs`：创建交互式 Agent Run；
- `GET /v1/agent-runs/{id}`：读取状态；
- `GET /v1/agent-runs/{id}/events`：SSE/事件流；
- `POST .../cancel|approval|clarify|message`：交互控制。

迁移时把 `runner/oc_runner/agent_relay.py` 和 `relay_server.py` 中的 provider 交互提炼为
`oc_app/integrations/hermes`，但不把自动化 Runner 的 Prefect flow 搬过去。OC App 检查 principal、project、
run ownership 后才调用 Hermes；Panel 不再持有 relay token。

### 4.5 Distribution bootstrap REST 草案

永久支持 MCP 之前、MCP 损坏和 MCP 卸载中的状态：

| Method / Path | 用途 |
|---|---|
| `GET /v1/bootstrap/oc` | 最小 launcher；若保留 `/oc`，它只是兼容 alias |
| `POST /v1/bootstrap/sessions` | 邀请/设备授权/account session 换短期 bootstrap session |
| `GET /v1/distribution/targets/{target}/manifest` | target + channel → immutable digest |
| `GET /v1/distribution/artifacts/{digest}` | 下载并校验 content-addressed artifact |
| `POST /v1/distribution/receipts` | prepared/applied/verified/rolled_back 回执 |

必须满足：

- `oc join` 在机器没有 MCP 配置时成功；
- `oc repair/sync` 在 MCP 完全损坏时成功；
- `oc leave` 主要依赖本地 owned-file ledger，不能要求即将删除的 MCP；
- token 不放 URL、不写日志、不烙入 artifact；
- artifact 在客户端先校验 digest/signature 再解包；
- 服务器不远程修改用户文件系统；
- `/bundle/<target>` 兼容路由有 telemetry、deprecation header 和明确删除 gate。

### 4.6 Account 与 admission 收口

`distribution/admission.py` 当前持有 hash-only hand ledger、签发、吊销和 owner 信息。这些语义属于
Account，不属于 artifact server。

迁移策略：

1. 冻结现有 ledger shape 与在线 principal 导出行为；
2. 在 Account 增加受测试覆盖的 credential/bootstrap session 能力；
3. 为现有 ledger 写一次只读解析与对账工具；
4. 灰度期双读，写只进入 Account；
5. 所有活 credential 均能映射 Account owner 后，停止读取 Distribution ledger；
6. 删除 Distribution 的 issue/revoke/list authority；
7. Gateway admission 校验改向 OC App，而不是 Distribution。

不允许在同一个提交里“修改 credential shape + 改入口 + 删除旧 ledger”。

## 5. 分阶段实施

每个阶段必须可独立 review、验证和回滚。除最终删除阶段外，迁移以加法为主。

### P0 — 决策锚、基线与契约测试

**目的：**在改入口前冻结真实行为，确认 Distribution 优化和 Runner 迁移后的新基线。

工作项：

1. 将本计划标记为 accepted，并更新关联 Distribution 计划的状态。
2. 记录当前服务、端口、环境变量、路由和 principal 转换矩阵。
3. 为下列调用抓取规范化 golden response，不比较时间戳等非确定字段：
   - MCP initialize、tools/list 与一个只读 Tool；
   - Cockpit snapshot、card detail 和一条显式 REST mutation；
   - Account authenticate、activate、projects、session epoch；
   - Agent Run create/events/control；
   - `/oc`、manifest、artifact、admission、hand lifecycle；
   - Runner 的 next/context/block/complete。
4. 运行 Distribution、Runner Prefect/Kanboard、OC App、Cockpit 现有自测并保存命令与结果。
5. 定义 `OC_APP_BASE_URL`，但本阶段不改变生产默认值。
6. 为内部端口建立仓库 inventory，区分 runtime-private 与 temporary-public。

**主要文件：**

- `docs/briefs/*`、当前架构 canon；
- 新增 facade parity tests；
- 不修改核心实现。

**Gate：**

- 现有测试基线可重复；
- 没有另一个 session 同时修改同一批入口文件；
- Distribution final-shape 的实现与 README 一致；
- Runner Prefect/Kanboard integration tests 全绿；
- 所有下一阶段要迁移的路径均有 golden 或明确的“未实现”记录。

**回滚：**只删除新增测试/文档，无运行时影响。

### P1 — 新建统一 OC App ASGI Host（纯加法）

**目的：**让 OC App 在一个编译结果上同时提供 MCP 与 REST，但不立即切端口。

工作项：

1. `compile_application(oc_app.app)` 只执行一次。
2. 从 compiled server 取得 mountable streamable HTTP MCP app，挂到 `/mcp`。
3. 从同一 compiled runtime 构造 `RestSurface`，挂显式 `/v1` routes。
4. 将 ASGI lifespan 正确分发给 MCP、REST 和 Host resources，验证启动/停止只发生一次。
5. 建立统一 body limit、request ID、problem+json、access log 脱敏和 health 路由。
6. 先把 Host 运行在迁移端口或测试进程，不替换现有 `8932/8940`。
7. 加 ASGI in-process 测试：同一 principal 经 MCP 和 REST 到达同一 runtime/policy。

**主要文件：**

- `oc_app/runtime.py`；
- 新增 `oc_app/http/*`；
- `oc_app/tests/check_runtime_http.py` 及新的 Host tests。

**Gate：**

- application 只编译一次；
- `/mcp` 的 initialize/session/streaming 行为与 `8940` 一致；
- 显式 REST Route 没有自动暴露全部 Tool；
- 未认证默认 fail closed；
- lifespan、断流、body limit 和错误映射测试全绿。

**回滚：**停止新 Host；旧 MCP/Cockpit 服务不受影响。

### P2 — Cockpit REST 与人类读模型迁入 OC App

**目的：**删除 Cockpit Backend 作为业务 Host 的必要性，Cockpit 仍保留 UI 产品层。

工作项：

1. 将 `cockpit/backend/http_api.py` 的显式 Contexture `ROUTES` 迁入 `oc_app/http/routes.py`。
2. 将 snapshot/card detail 的组装逻辑迁入 `oc_app/read_models`；保留 caller/project filtering。
3. 把 Panel 身份转换接入统一 OC App auth，停止信任由独立 shared token 单独背书的任意 principal header。
4. Panel 增加 `OC_APP_BASE_URL` client；迁移期可保留旧 Backend client feature flag。
5. 对 snapshot/card detail 做 normalized old/new differential。
6. 更新 Panel 和 Gateway smoke，使 `/v1/*` 指向 OC App。

**不做：**不重做 Panel 页面、交互或 snapshot JSON 产品契约。

**Gate：**

- 现有 44 条显式 REST 路由数量与 target 映射无意外漂移；
- founder/partner/project 隔离与旧实现一致；
- Panel build、snapshot selftest 和 gateway smoke 全绿；
- 新路径无法通过伪造 `X-OC-Principal` 越权。

**回滚：**Panel feature flag 切回 `oc-cockpit-backend:8948`。

### P3 — Account pre-auth 路由迁入 OC App

**目的：**保留“登录发生在 principal 之前”这一真实例外，但不再用第二个应用 Host 表达它。

工作项：

1. 把 Account HTTP handler 改成可挂载 ASGI route/application service。
2. 保持 authenticate、activate、projects、session-epoch 当前状态码和响应契约。
3. 匿名只允许进入明确的 activate/authenticate route；其余 Account route 仍需认证。
4. Account 成为 OC App bearer/session/bootstrap credential 的唯一 owner。
5. 先并行运行新旧 Account 路由并做 differential。

**Gate：**

- 密码、invite、session epoch、revocation 和 project scope 测试全绿；
- 匿名调用不能到达任何普通 Contexture Tool；
- 日志不含密码、token 或邀请码明文；
- 旧 Account API 可以关闭而 Panel 登录仍正常。

**回滚：**恢复 Panel Account client 指向 `8941`，Account 数据格式不回滚。

### P4 — Hermes Agent Run 从 Runner Relay 迁入 OC App

**目的：**把交互式 Hermes provider 能力从自动化 Runner 中剥离，归入 OC App integration。

工作项：

1. 冻结 `/v1/agent-runs` 全部 route、event 和 control contract。
2. 把 provider client、run registry、event translation 迁到 `oc_app/integrations/hermes`。
3. 把 principal/project/run ownership 校验放在 OC App application service。
4. Panel 的 runner-relay client 改为普通 OC App Agent Run client。
5. Hermes Gateway 地址和 provider token 只存在于 OC App 私有配置。
6. 保留 Runner 的 Prefect/ACP 自动化代码不动。

**Gate：**

- create/read/events/cancel/approval/clarify/message old/new parity；
- 一个 principal 不能读取或控制另一个 principal/project 的 run；
- Panel 配置不再需要 `OC_RUNNER_RELAY_URL/TOKEN`；
- 自动化 Runner tests 不因 relay 搬迁而退化。

**回滚：**Panel 暂时切回 `8970`；provider run 数据/ID 不迁移格式。

### P5 — Distribution 稳定 seam 与 OC App facade

**目的：**Distribution 归为 OC App domain，同时保持 installer engine 的纯粹和可测试性。

工作项：

1. 从 `bundle_server.py` 提炼纯 application seam：
   - resolve target/channel/release；
   - read manifest by target/release；
   - open artifact by digest；
   - render/stamp launcher 的受控配置；
   - record receipt。
2. 新建 `oc_app/domains/distribution`，负责 principal、policy、release selection 和 receipt 语义。
3. OC App Host 发布 `/v1/bootstrap/*`、`/v1/distribution/*`。
4. `/oc`、`/bundle/*` 暂作为 compatibility adapter 调同一 seam，禁止复制读取逻辑。
5. 增加路径穿越、未知 target、digest mismatch、超大 artifact、被撤销 bootstrap session 测试。
6. 初期 artifact 可由 OC App 流式返回；对象存储/signed URL 留作以后优化。

**Gate：**

- 同一个 artifact 经旧服务和新 facade 的 bytes/digest 完全一致；
- OC App 请求路径不临时重新 build release；
- Distribution planner/renderer/applier 测试无变化；
- 新 facade 未认证 fail closed，launcher 的公开策略经过明确 review。

**回滚：**Installer 仍可暂时访问 `8950`；artifact 与 ledger shape 不变。

### P6 — Distribution CLI 切换到唯一 Base URL

**目的：**证明 pre-MCP 特殊性由 OC App REST 正确承担。

工作项：

1. `distribution/cli/oc` 只要求 `OC_APP_BASE_URL`。
2. 从 base URL 派生 REST 和 MCP endpoint，不再分别要求 `OC_DISTRIBUTION_URL`、`OC_APP_MCP_URL`。
3. 新生成的 MCP 注册写 `${OC_APP_BASE_URL}/mcp`。
4. 旧变量仅作为一版迁移输入，打印 deprecation warning；冲突时 fail closed，不静默选择。
5. 覆盖真实状态机：fresh join、sync no-op、upgrade、tamper、rollback、repair、leave。
6. 增加无仓库、无 MCP、MCP 损坏、OC App REST 暂时不可用的测试夹具。

**Gate：**

- 干净机器只给 OC App 地址即可完成 join 并验证 MCP；
- MCP 损坏时 repair 成功；
- 完全无 MCP 时 leave 按本地 ledger 对称卸载；
- 未知用户文件零触碰；
- CLI 和生成物中没有内部 service name/port。

**回滚：**保留旧变量解析一个迁移窗口；不回滚本地 InstallationState 格式。

### P7 — Admission/credential authority 迁到 Account

**目的：**消灭 Distribution 与 Account 的双身份 authority。

工作项：

1. 实现 Account 托管的 hand/bootstrap credential kind 和 scope。
2. 建只读对账工具，输出 live、revoked、orphan、owner mismatch，不输出 plaintext。
3. 双读期：Account 优先，旧 Distribution ledger 只作 fallback；新写只进入 Account。
4. Gateway admission 调 OC App Account endpoint。
5. 完成所有 credential 对账后删除 `distribution/admission.py` 的写 authority。
6. 明确本地安装 ledger 与 Account credential ledger 是两种不同事实，不能一起删除。

**Gate：**

- issue/revoke/session epoch/owner isolation 全绿；
- 所有活凭证有 Account owner，零 orphan；
- 日志、迁移报告和 artifact 无明文 token；
- Distribution 独立运行时无法再签发身份。

**回滚：**切回双读但不恢复旧写；防止产生分叉的新 credential。

### P8 — Runner MCP 控制协议迁到 OC App REST

**目的：**Runner 成为纯私有 Worker，WorkExecution 业务权威完全留在 OC App。

工作项：

1. 在 OC App 增加 claims/context/block/complete 的机器 REST routes。
2. 用同一 WorkExecution controller/application service 执行，不复制 MCP Tool 逻辑。
3. 新建 `runner/oc_runner/oc_app_client.py`，实现 timeout、retry、idempotency、problem error decode。
4. `prefect_flow.py` 的五个 MCP 调用切到 REST；Runner 配置改为 `OC_APP_BASE_URL`。
5. Runner token 换成 Account 托管的 runner credential，不复用 Panel、Distribution 或 Kanboard token。
6. 保留旧 `McpClient` feature flag 一个迁移窗口，只用于回滚；新安装默认 REST。
7. 更新 Runner release artifact、systemd example 和 integration fixtures。

**Gate：**

- next/context/block/complete normalized parity；
- duplicate complete/block 不破坏 fencing；
- 被撤销、错误 project、错误 runner ID 均 fail closed；
- Runner 没有监听端口；
- Prefect durable、Kanboard vertical、ACP driver、release tests 全绿。

**回滚：**切回 MCP client；Prefect/Kanboard schema 和 flow state 不回滚。

### P9 — 收回顶层 `oc_adapter/`

**目的：**删除新迁移遗留的模糊共享 authority，不改变 ADR-0119 的运行语义。

工作项：

1. `kanboard.py` 移到 WorkItem/WorkExecution infrastructure owner 下。
2. `events.py`、`lease.py` 移到 WorkExecution infrastructure，删除 wildcard re-export。
3. `execution.py` 拆分：
   - OC App 侧保留 verify/resume/read 所需 Prefect adapter；
   - Runner 侧保留 checkpoint write/read 与 flow runtime helper；
   - 稳定 wire constants 如确需共享，定义最小 contract 模块，不共享业务实现。
4. 消除 `runner -> oc_app domain` 和 `oc_app -> runner` import。
5. 更新测试 import，删除顶层 `oc_adapter/`。

**Gate：**

- 仓库无 `import oc_adapter`；
- WorkItem API 不暴露 Kanboard JSON-RPC shape；
- Runner 不直接访问 Kanboard；
- Prefect/Kanboard 全部既有 integration tests 结果一致；
- 没有改变 run ID、checkpoint、lease 或 event 的持久化 shape。

**回滚：**恢复 import adapter；不涉及数据回滚。

### P10 — 统一入口切换到 `:8932`

**目的：**让真实流量进入 OC App，并保留快速部署回滚能力。

工作项：

1. Compose 中让新 OC App Host 监听容器和宿主 `8932`。
2. 在切换前关闭 `oc-private-edge` 的端口占用；不能两个服务同时 bind。
3. Panel、Gateway、CLI、Runner 配置改为一个 OC App base。
4. 迁移 Tailnet/公网 Gateway upstream，但不扩大 ACL；仍然只进入原 `8932`。
5. 跑 live smoke：MCP、REST、Account、Agent Run、Distribution、Runner callback。
6. 观察错误率、认证失败、SSE/stream 断开、artifact throughput 和 Runner claim。

**Gate：**

- `8932` 上所有目标路径工作；
- 无客户端必须访问 `8940/8941/8948/8950/8970`；
- MCP streaming 与 Agent Run SSE 穿过现有 Gateway 正常；
- rollback 演练可以在约定时间内恢复旧 edge 部署。

**回滚：**停止统一 Host 的 `8932` 映射，恢复 `oc-private-edge`；各旧 sidecar 此时仍保留。

### P11 — 删除 `core_edge` 与独立业务 Hosts

**目的：**在真实流量稳定后移除迁移脚手架，防止架构回弹。

工作项：

1. 删除 `core_edge/` 和 `oc-private-edge` Compose service。
2. 删除 `oc-account-api`、`oc-cockpit-backend`、`oc-runner-relay` 独立 service。
3. Distribution facade 已内嵌后删除独立 bundle server service；installer engine 源码仍保留。
4. 取消 `8940/8941/8948/8950/8970` 宿主 port mappings。
5. 更新 `tools/release-cockpit.sh`、doctor、verification、health、compose dependencies。
6. 删除旧 token env 和旧 URL 配置；Kanboard 使用独立 secret，不再复用 Runner Relay token。
7. 增加 negative gate，禁止重新引入退役 service name、port 和 `core_edge`。

**Gate：**

- `docker compose config --no-interpolate` 全绿；
- 仓库代码和当前文档无退役服务依赖；
- 只有 `8932` 是 OC App 的宿主应用端口；
- Prefect/Kanboard 仍无宿主端口；
- release/doctor/smoke 使用统一 Host。

**回滚：**通过上一稳定部署版本恢复容器定义；不恢复第二份业务 authority。完成 P11 后不再支持源码级
长期双拓扑。

### P12 — `external/` 真实承重整理

**目的：**让 `external/` 只表达 OC 实际使用的外部运行依赖，而不是“以后可能接入的东西”。

#### P12.1 先建立准入规则

每个目录必须有机器可读 manifest，至少包含：

```yaml
schema_version: 1
id: agentgateway
status: required        # required | optional；不允许 planned
kind: gateway
upstream: <project/image/repository>
version: <pinned version or digest>
deploy: <compose/service/runbook anchor>
health: <real check>
state: <storage declaration or stateless>
secrets: <secret names, never values>
consumers: [oc-app]
owner: <OC integration/domain>
```

准入条件：当前存在可运行实现、版本/来源可核实、有真实 consumer、有健康检查。只写 README 的未来计划迁到
`docs/roadmap/integrations/`。

#### P12.2 目标分类

```text
external/
├── gateway/agentgateway/
├── inference/cli-proxy-api/
├── execution/
│   ├── prefect/
│   └── kanboard/
├── tools/
│   ├── lark/
│   └── playwright/
├── notebook/silverbullet/
└── connectors/<only verified runnable connectors>/
```

这里的 Prefect/Kanboard 目录只记录外部软件来源、版本、配置与运行声明；OC 业务 adapter 仍在
`oc_app/domains/*/infrastructure`，不能放回 `external/`。

#### P12.3 已知迁移动作

| 当前路径 | 目标动作 |
|---|---|
| `external/gateway/agentgateway` | 保留，补 manifest 和 consumer/health/state |
| `external/router/cli-proxy-api` | 迁 `external/inference/cli-proxy-api` |
| `external/mcp/lark` | 核实后迁 `external/tools/lark` |
| `external/mcp/playwright` | 核实后迁 `external/tools/playwright` |
| Prefect/Kanboard 根 Compose 声明 | 在 `external/execution/*` 建来源/版本/运行条目；本轮不强搬 Compose owner |
| `external/notebook/silverbullet` | 保留，补 manifest |
| `external/mcp/inbound/router.py` 等 | 第一方信任/路由/HITL 语义迁 OC App；退役代码删除 |
| `external/mcp/inbound/extract.py` | 迁入 OC App 内容集成或明确的第一方工具位置 |
| notebook backup/import/fold scripts | 迁 Notebook domain 或 Storage ops；保持既有路径边界测试 |
| `external/router/oauth-haiku-shim` | 复盘迁 `docs/research`/archive，不保留为运行组件 |
| `external/cli/*` | 有效参考迁 docs；删除空壳分类 |
| README-only planned MCP dirs | 迁 `docs/roadmap/integrations` |

#### P12.4 必须先审计、不能猜的条目

- LangBot：是否仍有真实进程、插件和 consumer；若有，归 `connectors/langbot`。
- RSSHub：是否仍承担真实 feed/poller；若有，归 `connectors/rsshub`。
- DMZ Proxy：它是第一方安全边界还是可替换外部 dependency；根据部署与 owner 决定迁 OC App integration
  还是保留独立 runtime 声明。
- n8n：根 Compose 是否实际启用；若只是 optional runtime，必须有明确 consumer 和 health 后才能保留。
- SilverBullet：当前是否真实运行；若仅规划，不因名字好看而保留 active 状态。

审计证据顺序：运行声明 → 部署脚本/receipt → consumer import/config → healthcheck → 文档。单独 README 不能证明 live。

#### P12.5 External Gate

- `external/` 下无 `planned` 或纯占位目录；
- 每项均通过 manifest schema 和路径存在性验证；
- 每个 active component 有 pin、deploy、health、state、secret、consumer；
- 第一方 policy、WorkItem mutation、Account/approval 语义不在 `external/`；
- 所有旧路径引用已通过声明、Compose、Profile、runbook 和测试同步迁移；
- 不借目录整理升级任何外部镜像或改生产配置。

**回滚：**路径迁移按组件独立提交，可恢复旧路径；不同时更换版本或数据卷。

### P13 — 文档、漂移门与最终验收

**目的：**让终态可以持续，而不是一次性清理后再次分裂。

工作项：

1. 更新根 README、当前 design canon、Distribution/Runner/External README、部署与远程访问 runbook。
2. 旧历史 ADR 保留历史语境，但加 superseded 指向；不改写历史成“当时就这样”。
3. 增加架构 gate：
   - OC 客户端只能配置 `OC_APP_BASE_URL`；
   - 禁止 current code 使用退役端口和 service name；
   - 禁止 `runner` import OC App domain/adapter；
   - 禁止 `distribution` 拥有 Account credential；
   - 禁止 `external` 保存第一方业务 policy；
   - Prefect/Kanboard 不发布宿主端口。
4. 运行全量验证并保存 final receipt。

**Gate：**满足第 8 节 Definition of Done。

## 6. 建议的提交/Review 单元

不要把全部阶段压进一个无法 review 的巨型提交。建议保持以下依赖顺序，每个单元独立绿：

1. `docs/tests: freeze single-facade contracts and parity baselines`
2. `feat(oc-app): add unified MCP and REST ASGI host`
3. `refactor(cockpit): move REST/read-model host into oc-app`
4. `refactor(account): mount pre-auth routes in oc-app`
5. `refactor(hermes): move interactive agent-run adapter into oc-app`
6. `feat(distribution): add oc-app bootstrap and artifact facade`
7. `refactor(distribution): use one OC_APP_BASE_URL`
8. `refactor(account): absorb distribution admission credentials`
9. `refactor(runner): use oc-app machine REST`
10. `refactor(execution): retire top-level oc_adapter compatibility package`
11. `deploy: bind unified oc-app to 8932`
12. `cleanup: remove core_edge and public sidecar services`
13. `refactor(external): enforce active external runtime catalog`
14. `docs(gates): publish final topology and drift checks`

P1–P9 可以在源码中依次完成并保持旧拓扑；P10 是第一次部署入口切换；P11 只有在 P10 稳定并完成回滚
演练后才能执行。

## 7. 验证矩阵

### 7.1 单元与契约

- OC App application compilation、auth、policy、REST binding、MCP binding；
- WorkItem/Kanboard mapping；
- WorkExecution claim/fencing/HITL/complete/block；
- Account invite/auth/session/revocation/bootstrap credential；
- Distribution manifest/digest/path/receipt；
- Hermes Agent Run ownership/event/control；
- Runner REST client retry/idempotency/problem decode；
- External manifest schema。

### 7.2 集成

- OC App ↔ Kanboard；
- OC App ↔ Prefect verify/resume；
- Runner ↔ Prefect ↔ OC App ↔ Kanboard；
- OC App ↔ Hermes Gateway；
- Panel ↔ OC App snapshot/mutation/Agent Run；
- Installer ↔ OC App bootstrap/artifact ↔ MCP verification。

### 7.3 E2E 场景

1. 未安装 OC 的 Claude Code/Codex/Hermes target 完成 join；
2. 安装后 Agent 只经 `/mcp` 获取 live capabilities；
3. Runner 领取 WorkItem、执行、HITL suspend/resume、完成；
4. 人在 Panel 创建并控制 Agent Run；
5. partner 不能访问未授权 project；
6. MCP 注册损坏后 repair；
7. OC App 暂时不可达时 installer 不损坏本地状态；
8. leave 不依赖 MCP，并保留未知文件；
9. credential revoke 立即阻止 MCP/REST/Runner/bootstrap；
10. 外部扫描只能看到批准的 OC App/Gateway 入口，不能直连内部服务。

### 7.4 建议验证命令基线

命令在实施中按实际新增测试补齐，至少保留：

```bash
uv run contexture check
uv run python -m oc_app.tests.check_runtime
uv run python -m oc_app.tests.check_runtime_http
python3 distribution/tests/selftest_v2.py
python3 distribution/tests/selftest_native_install.py
python3 distribution/tests/selftest_bundle_server.py
python3 runner/tests/selftest_release.py
pytest -q runner/tests/contract runner/tests/integration
uv run python -m cockpit.backend.selftest_snapshot
npm --prefix cockpit/panel run build
npm --prefix cockpit/gateway run build
npm --prefix cockpit/gateway run smoke
docker compose config --no-interpolate
uv run python tools/verification/agent_interface_gate.py offline
uv run python tools/migration/check_final_architecture_readiness.py --strict
```

如果仓库当前存在与本轮无关的历史 gate 失败，P0 必须记录基线；最终不得把“与本轮无关”当作新失败的豁免。

## 8. Definition of Done

本轮只有同时满足以下条件才算完成：

### 架构与入口

- `oc_app:8932` 是唯一 OC 应用 Host，同时提供 `/mcp` 与批准的 REST routes；
- `core_edge/` 和 `oc-private-edge` 已删除；
- `8940/8941/8948/8950/8970` 不再作为宿主业务端口；
- Panel、Gateway、CLI、Runner 只配置一个 OC App base URL；
- 客户端响应、配置和文档不泄露内部 service name/token/port。

### 领域归属

- WorkItem/WorkExecution 定义 Kanboard/Prefect 上的 OC 语义；
- Runner 是 outbound-only Worker，不是第二控制面；
- Hermes Agent Run 由 OC App 授权和驱动；
- Distribution 是 OC App domain + 私有 installer engine，不是公开服务；
- Account 是唯一 identity/admission/bootstrap credential authority；
- 顶层 `oc_adapter/` 已删除或有经 review 的极小纯 contract 替代，不能保留业务实现。

### Distribution 特殊路径

- fresh install 不依赖 MCP；
- broken MCP 可以 repair；
- leave 不依赖 MCP；
- artifact 可验证、content-addressed，安装事务和回滚语义保持不变。

### External

- `external/` 只含经过证据核实的 required/optional 外部运行依赖；
- planned placeholder 已迁 roadmap；
- 第一方业务、安全 policy 和 OC mutation 不在 `external/`；
- Prefect/Kanboard 的外部软件声明与 OC App adapter ownership 明确分离。

### 质量与运维

- 单元、契约、集成、E2E、Compose、架构 gate 全绿；
- 有一次 `8932` 切换与回滚演练 receipt；
- 当前设计文档与真实端口、服务、变量、owner 一致；
- 没有长期 feature flag、双写、双身份 ledger 或无期限兼容入口。

## 9. 明确不做

本轮不做以下事情，除非另开经 review 的计划：

- 不重构 `infra/` 的一级目录、Registry、declaration ownership 或 agent 模型；
- 不设计 Infra Agent 的 pull/control REST；
- 不把所有 Compose、deploy、doctor 脚本集中迁到 `infra/`；
- 不重做 Hermes provider home、记忆、session 或备份 architecture；
- 不修改 Prefect/Kanboard 的产品选择、版本、数据卷或 ADR-0119 状态模型；
- 不重写 Runner ACP driver、workspace isolation 或 tool policy；
- 不重写 Distribution planner/renderer/applier/owned-file transaction；
- 不迁移 Storage Catalog 或业务数据布局；
- 不重做 Cockpit UI 产品设计；
- 不升级 External 镜像、引入新外部服务或启动 planned connector；
- 不顺便清理全部历史文档；历史 ADR 只修 current pointer；
- 不执行生产发布、远端机器写操作或 Tailnet ACL 变更，直到对应 release 步骤单独获准。

## 10. 主要风险与控制

| 风险 | 控制 |
|---|---|
| MCP stream 与普通 REST/SSE 的 ASGI lifespan 冲突 | P1 先做 in-process/断流测试，旧 Host 并行 |
| 身份合并导致越权 | 路由级认证矩阵、principal golden、negative security tests |
| Runner retry 造成重复 claim/complete | idempotency key + 既有 run fencing，不改业务状态机 |
| Account ledger 迁移丢 credential | 只读盘点、双读单写、零 orphan gate |
| Distribution 切换导致机器无法 repair | 永久 REST、旧变量短窗口、本地 ledger 不变 |
| 一次删除多个端口难回滚 | P10 切流、P11 延后删除；先完成回滚演练 |
| `oc_adapter` 拆分破坏新执行模型 | P9 独立实施，只搬 owner/import，不改持久化 shape |
| External 路径搬迁打断部署 | 每组件独立提交，先全仓引用图，不同时升级版本 |
| 统一 Host 变成新的 God gateway | HTTP 层只组装；业务规则必须在 Domain/Application service |
| “私有运行时”再次公开 | Compose/architecture negative gate 禁止宿主端口和客户端变量 |

## 11. Review 后的执行起点

计划通过后，从 P0 开始，不直接删除 `core_edge`。第一批实际改动应只包含：

1. 接受本计划并更新 Distribution 子计划状态；
2. 建立路由、身份、Runner、Distribution golden baselines；
3. 新建统一 OC App Host 的 ASGI in-process 骨架与测试；
4. 旧五个 Host 和全部端口保持不变。

当 P1 的 MCP/REST/lifespan/auth 测试稳定后，才进入 Cockpit、Account、Hermes 和 Distribution 的逐域迁移。
