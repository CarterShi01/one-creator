# One-Creator

One-Creator（OC）是面向超级个体的人机协作操作系统：把人的意图编译成可执行的业务对象与上下文，再把
多只 Agent/Hand 的结果压缩成人可决策的信息。它坚持 glue-only：优先组合成熟工具，OC 自己只拥有
不可外包的业务语义、边界协议、控制与数据托管。

当前架构真相见 [`docs/design/`](docs/design/README.md)。

## 四层架构

```text
接入与体验
Cockpit · CLI · Hermes · Claude Code · Codex · Runner
                         │
                         ▼
控制与编排
OC App（Contexture）：认证 · 策略 · 定序 · 跨域用例 · 补偿
                         │
                         ▼
领域能力
Project · Goal · WorkItem · Context · Team · Memory · Backlog · …
                         │
                         ▼
数据托管
Storage：address · medium · isolation · atomicity · backup · restore
```

- Cockpit 给人全局分辨率；CLI 与各只 Hand 给执行者局部分辨率。
- OC App 是基于 [Contexture](https://github.com/CarterShi01/Contexture) 构建的能力型模块化单体。Contexture 编译 Agent 使用的 MCP 能力树；Human HTTP 与 Runner Machine API 是共享 Module API 对象图上的并列协议适配器。
- owner Module 拥有字段、状态机、visibility、授权与业务校验；Capability、HTTP 和 Machine API 不复制这些规则。
- `storage/` 是一级基础模块，统一物理寻址和恢复，不吞并领域语义。

Hermes 是**常驻 Provider/Hand**：负责外部交互、cron 触发和自身原生 Agent 能力。Kanboard 保存
Card/DAG，Prefect 保存 flow 状态，WorkItem/Execution Module 保存业务完成与领取控制；Hermes 不解释
这些 OC 业务事实。

## 三条使用主线路

1. **交互式 Hand**：其他机器上的 Hermes、Claude Code 或 Codex 连接 OC App MCP，作为用户当前的
   外部认知与操作界面，按授权使用 OC App 维护的逻辑工作空间。
2. **Runner 自动执行**：执行节点上的 Runner 领取并消化任务，在隔离 workspace 中驱动选定 Hand，
   通过 Machine API 向 OC App 回报；Runner 本地状态不是第二套业务真相。
3. **常驻 Hermes**：Resident Provider 持续处理定时任务、外部事件以及手机 Cockpit Action Chat，
   需要读取或改变业务事实时仍调用 OC App capability。

这是终态运行模型：Hermes 在第一、第二条是可选 Hand，在第三条承担不可替代的常驻职责。三条线路共享
同一 OC App 业务门面和逻辑工作空间；物理 authority 仍可联邦分布在 Storage、Kanboard、Prefect、
Notebook 与 Hermes Provider Home，不能把“中心化信息”误解成所有数据必须落进同一个目录或数据库。

## 上下文编译器

OC 同时服务两个带宽有限的接收者：

- 给人：exception-first，只上浮当前必须决定的内容。
- 给 Agent：decision-first，只带会改变本次决策的上下文。

核心入口：

| 方向 | 编译 | 收敛 |
|---|---|---|
| 人 → Agent | `/ask` 明确问题、视角与非目标 | `/do` 落为 WorkItem + Card DAG |
| Agent → 人 | `/result` 对齐验收与边界 | `/next` 压成当前可行动项 |

`/learn` 负责把稳定结论回流。Architecture/Brain 全景入口在架构抽象稳定前暂时停用；当前命令面详见
[`command-surface.md`](docs/design/30-interfaces/cockpit.md)。

## Storage Custody

生产只选择一个绝对根：`OC_STORAGE_ROOT`。

```text
$OC_STORAGE_ROOT/
├── durable/
│   ├── git/                         # Memory、Work Unit、Project runtime、ledger、exports
│   └── desks/<principal>/           # Project 外 Central Desk
├── state/tenants/<principal>/oc.db  # WorkItem/Record/Lease/Session/Run Event
├── providers/hermes/home/           # Hermes 原生 HERMES_HOME
├── recovery/legacy/providers/hermes/# 观察期 rollback quarantine
├── cache/
└── derived/indexes/
```

公共地址只从 `storage` / `storage.api` 获取；业务代码不得读取 `OC_STORAGE_ROOT` 后自行拼路径。

Central Desk 是 principal-owned、独立于 Project 的中心普通文件空间：

```text
desk://<principal>/<path>
```

Hermes Agent/WebUI 只挂 `providers/hermes/home` 子树，不获得 OC Storage 全根。外部 Hand 通过 OC App
工具和 Context Resource 访问 Memory、Work Unit 与 Desk。

完整设计见 [`storage-plane.md`](docs/design/60-data/storage.md)，实现/命令见
[`storage/README.md`](storage/README.md)。

## Authority 与恢复

| Authority | 在线介质 | 恢复通道 |
|---|---|---|
| 产品代码/声明 | `one-creator` Git | 主仓远端 |
| 中心文件 authority | Storage durable Git | 单向 remote push + verified receipt |
| principal 运行态 | SQLite WAL | WorkItem/Record recovery export → durable Git |
| Central Desk | 普通 filesystem | 全量校验 snapshot |
| Hermes Provider Home | provider-native filesystem | 停写后的白名单 snapshot；secret 独立恢复 |
| Notebook | 独立 Markdown Git 仓 | 自身双向同步 |

Backup 只出不进，正常业务禁止读取 recovery export。Snapshot 必须位于 `OC_STORAGE_ROOT` 外；本机第二个
目录不等于离机备份。完成证据是空根 restore drill，不是“脚本 exit 0”。

## 生产切换状态

Storage Catalog、Desk、snapshot、Git backup、Doctor 与 OC App 接缝均由 owner Module 和 Adapter 实现。
生产数据切换仍须按 Storage runbook 独立完成，不因代码部署自动获得授权。

当前未满足的外部门：

- durable Git 的离机 remote 与凭证；
- 位于独立故障域的 `OC_STORAGE_SNAPSHOT_ROOT`；
- 停止所有 writer 的维护窗口；
- final-copy/adoption 后的空根恢复与 Provider 删除演练。

不要因为代码已合入就直接给现网设置 `OC_STORAGE_ROOT`。迁移要求三个 scope 都有校验证据：
`memory-work`、`oc-core`、`provider-hermes`。完整顺序和真实 preflight 见
[`storage-custody-convergence-spec-and-plan.md`](docs/briefs/storage-custody-convergence-spec-and-plan.md)。

最终部署门：

```bash
python3 storage/storage-ops/doctor.py \
  --storage-root "$OC_STORAGE_ROOT" \
  --snapshot-root "$OC_STORAGE_SNAPSHOT_ROOT" \
  --require-activation --require-backups
```

## 配置与启动

前置：Docker 与 Docker Compose。复制根配置模板：

```bash
cp .env.example .env
```

至少明确填写：

- `UID` / `GID`：宿主文件归属；
- `OC_STORAGE_ROOT`：宿主绝对路径；
- `OC_STORAGE_SNAPSHOT_ROOT`：Storage 根外、最好离盘/离机；
- `HANDS_WORKSPACE`：项目工作区；
- 对外开放时的 WebUI/Notebook 认证。

Router 的真实 provider key 只放 gitignored 配置：

```bash
cp substrate/inference/router/config.example.yaml \
   substrate/inference/router/config.yaml
```

现有部署必须先完成 Storage runbook 和 Doctor gate，再执行：

```bash
./ops/deploy/up.sh
./hermes/operations/ensure_api_server.sh
```

`docker compose` 的仓内 `./oc-storage` 只用于开发 fallback，不是生产默认，也不能拿一个自动创建的空目录
冒充已迁移数据。

主要本地入口：

- Hermes 原生交互面：<http://127.0.0.1:8787>
- Notebook（SilverBullet）：<http://127.0.0.1:3000>
- Claude Code 接入：[`docs/claude-code.md`](docs/claude-code.md)
- 公网/跨机暴露：[`docs/remote-access.md`](docs/remote-access.md)

## 验证

Storage：

```bash
bash storage/storage-ops/run-selftests.sh
```

OC App、Contexture 与完整离线门禁：

```bash
uv run contexture check
uv run python -m oc_app.tests.check_single_facade_host
uv run python tools/verification/agent_interface_gate.py offline
```

架构、Context、Infra 与文档：

```bash
uv run python tools/infra/validate.py
python3 docs/adr/scripts/validate-adr.py
python3 docs/adr/scripts/gen-design-index.py
python3 docs/adr/scripts/gen-design-index.py --ops
```

以仓内脚本的 `--help`/README 为准；不要绕过 validator 直接编辑生成文件。

## 顶层目录

| 目录 | 职责 |
|---|---|
| `oc_app/` | Contexture 应用：Capability Role/Tool、Module API、认证与协议 adapter；同时提供 MCP、Human HTTP 与 Runner machine API |
| `hands/` | Hands Plane：Host/Harness/Session 控制、Omnigent Provider、自动 Runner 与远程现场能力 |
| `hermes/` | 唯一 Resident Hermes：Home、持续时间线、cron、IM、surfaces 与专属运维合同 |
| `substrate/` | Machine catalog 与跨产品 inference、tool access、connectivity、observability 底座 |
| `ops/` | 从 owner-local fragments 生成环境装配并执行部署、观测与恢复；不拥有产品服务 |
| `storage/` | 数据托管：Catalog、Desk、迁移、备份、恢复与 Doctor |
| `oc_app/modules/goal` · `oc_app/modules/project` · `oc_app/modules/workitem` | 注意力链与业务契约 |
| `oc_app/modules/project_intent` | Project 引用的 Constraint、Decision、Assumption 与 Intent 规范图 |
| `oc_app/capabilities/team` + `oc_app/modules/team` | Profile/Skill/Tool 声明与 Squad/Placement/DraftDecision 治理 |
| `distribution/` | 从 capability manifest 生成单一 OC App MCP 引导、target adapter、安装 ledger 与事务包 |
| `cockpit/` | 人的全局工作面源码 |
| `vendor/` | 需从源码 build 的钉版本上游（gitignored） |
| `docs/design/` | 当前设计 Canon |
| `docs/adr/` | append-only 决策史 |
| `docs/briefs/` | 可执行规格、迁移计划与证据 |

运行数据不属于源码目录：生产在 `OC_STORAGE_ROOT`，Hand 项目 checkout 在仓外
`oc-hands-workspace/`，Notebook 是独立仓。

## 关键设计入口

- [系统总览](docs/design/00-system/system.md)
- [OC App 与 Contexture 应用架构](docs/design/10-application/application.md)
- [二十个业务模块](docs/design/20-modules/modules.md)
- [MCP、HTTP、Runner API 与 Cockpit](docs/design/30-interfaces/interfaces.md)
- [运行时与自动执行](docs/design/40-runtime/runtime.md)
- [Storage、Object DB 与外部 Authority](docs/design/60-data/data.md)
- [验证与文档治理](docs/design/80-verification/verification.md)

升级钉版本见 [`docs/upgrading.md`](docs/upgrading.md)，完整 runbook/reference 索引见
[`docs/README.md`](docs/README.md)。
