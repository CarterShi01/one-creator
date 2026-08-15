---
doc: plan
title: "OC Agent 接口编译架构全局实施计划"
status: approved
owner: architect
summary: "按清洁基线、DomainSurface、Brain SurfaceRegistry、Agent Profile、Distribution、双 Hand 切换和兼容层退役八个 Wave 实施顶层重构，并为每一步规定离线、契约、安装、部署、CC/Hermes E2E 与回滚门。"
design_refs: ["top-level-module-architecture", "agent-interface-compilation", "verification-plane", "install-architecture"]
last_reconciled: "2026-08-16"
---

# OC Agent 接口编译架构全局实施计划

## 执行状态（2026-08-16）

Wave 0–7 的代码迁移、兼容层删除、核心机部署、三目标原生安装、事务回滚与无模型 live gate 已执行。
当前唯一未满足的是 §14.4 第 1/7 条中的真实模型调用门，因此本计划尚不能标为 fully closed：

- 最新 deployed/source/master SHA 在每轮部署收据中保持一致；
- `agent-interface-gate live` 21/21 通过，线上 Manifest 为 125 tools / 22 resource templates；
- Claude Code package、Codex local marketplace、Hermes native profile 的 install/no-op/rollback 通过；
- Mode B、Panorama、Runner 的确定性与 Codex 真 Agent 路径已通过；
- Claude 官方 OAuth 已过期且无法 refresh；本机 router 的 Tencent provider 返回 `403004`（欠费且服务隔离），
  Anthropic provider 返回余额不足，OpenAI provider key 无效；严格 CC/Hermes 门保持失败，未降级为 skip/pass。

真实 provider 恢复后只需按 §14.2 重跑 hand/release、Mode B S0、Hermes F3 与 Runner full；在这些 required
case 0 fail、0 skip 之前，不得把外部阻塞写成架构发布完成。

## 0. 结论：现在能开始什么，不能开始什么

现在已经具备**编写实施契约并清理基线**的前提，但还不具备直接搬迁 Team/Brain/Distribution 生产路径的
前提。

架构方向已经足够稳定：

```text
Domain / Team truth
  → Brain MCP machine surface + Agent Profile identity surface
  → Distribution resolve/render/package/apply
  → Claude Code / Hermes / Codex / future Hand
```

但仓库和核心机现场还存在会污染归因的既有红灯。必须先执行 Wave 0，让“改造前全绿”成为可复核收据；
否则后续任何失败都无法判断是新架构引入，还是旧生成物、旧挂载、旧部署残留造成。

本计划是开始实现前的总控文件。各 Wave 可以拆成独立 WorkItem/PR，但不得跳过本计划定义的进入门、退出门、
部署顺序和回滚条件。

## 1. 范围与不变量

### 1.1 本计划覆盖

- `domain/` 与各 concrete Domain 的 v2 公共 Surface；
- `brain-mcp/` 的统一 SurfaceRegistry、真实 MCP wire 与 McpClientManifest；
- 新增一级目录 `agent-profile/`，统一 System/Business Profile Release；
- `distribution/` 的双制品 join、目标 adapter、bundle、事务 apply/reconcile；
- Team 中 System Role、command、hook、materialize/install 职责的迁移；
- Claude Code 与 Hermes 两只真实 Hand 的安装和运行验收；
- Codex 的离线/本机兼容回归；
- 现有 E2E 对外部接口变化的调整和最终全量回归；
- 核心机 Brain 服务的构建、重启、健康检查和回滚。

### 1.2 不覆盖

- 重新设计 `infra up/install` 的服务部署模型；
- 改写 Storage、WorkItem、Runner 的业务模型；
- 改变 Brain 的 request-time auth/scope/approval/audit 语义；
- 为 Cursor 做生产级上线。Cursor adapter 可以保留 schema/fixture，但不是本轮 release blocker；
- 重做 Team Core 的 Role/Skill/Resource/selector/binding/hand 元模型。

### 1.3 两条存量保护线

Team Core 保护线：

```text
长期保留：Role / Skill / Resource / labels / selector / binding / hand
迁移数据：System Role / system skill
移出 kind：command / hook
移出实现：materialize compiler / target adapter / install / bundle / CLI
```

`hand` 继续决定 Business Role/Resource 的 Agent 生态适用范围，并编译为
`AgentProfile.applicability.hands`。Team Hand 是静态类型/适用性；Infra Hand/seat 是真实运行实例；
Distribution 只把匹配的 Profile 安装到目标实例，不能覆盖 Team 的 applicability。

Domain 保护线：

```text
domain/ Python 元协议
  → GoalManager(Manager) / ProjectManager(Manager) / ...
  → model.py + manager.py
  → gen-citizen-manifest.py
  → <domain>/domain.yaml（生成物）
```

`Citizen/Manager/OperationSpec/schema` 的 import 路径、调用语义与 concrete Manager 继承方式保持不变。
DomainDefinition/DomainSurface v2 只能 additive 引入；`domain.yaml` 继续生成，不改成人手写真相。

### 1.4 全局迁移纪律

1. 新链先 shadow，旧链仍服务；验证等价后才切主链。
2. 允许双生成、双读和对比，不允许双写真相。
3. 每个 Wave 只改变一层的 authority；跨层删除留到消费者切换之后。
4. MCP wire、`oc` CLI、HTTP 下载地址和用户可见命令默认兼容；需要改变必须有显式版本和迁移用例。
5. 所有 live 测试使用唯一 run-id、测试 namespace 和可回收目标，不能修改主工作树后靠
   `git checkout`/`git clean` 恢复。
6. 生产部署只接受 clean commit 构建的镜像与 release；工作树脏状态不得进入容器。
7. 每次部署都先取备份/快照和旧 image/release digest，失败按收据回滚，不现场猜命令。

## 2. 2026-08-15 现场基线

### 2.1 版本与 Hand

| 项目 | 当前证据 | 判断 |
|---|---|---|
| Git | `HEAD == origin/master == ae8d8965` | 代码基线最新 |
| OC CLI | `~/.local/bin/oc` 可用，公开动词为 join/sync/doctor/chat/run | 外部契约可冻结 |
| Claude Code | `2.1.228`，支持 `--plugin-dir`、`plugin validate`、`--strict-mcp-config` | 可做无持久安装 canary |
| Codex | `0.147.0`，支持 plugin/MCP/profile 和独立 `CODEX_HOME` | 可做本机隔离安装回归 |
| Hermes | 宿主无 `hermes`，容器内 `/opt/hermes/.venv/bin/hermes` 可用；支持 profile install/update/info | 必须经容器/Provider Home 验收 |
| E2E catalog | `e2e/run.sh audit`：115 runnable = 115 cataloged | 用例索引本身一致 |

### 2.2 已绿基线

- Domain kernel：59/59；
- write kinds：48/48；
- example note：14/14；
- 7 个反射型 concrete `domain.yaml --check`：通过；
- `.gen/domain-capabilities.v1.json --check`：通过；
- Team selector/manifest/projector 基础 selftest：通过；
- Distribution：CC bundle build 通过，repo apply 与 bundle apply 78 个文件逐字节相同；
- Brain 大部分 vendor-free selftest 通过；
- Brain :8932、兼容 :8930、L2 SSH、Playwright 和公网座舱当前可达。

### 2.3 开工前必须清零的红灯

| 编号 | 当前红灯 | 风险 | Wave 0 完成判据 |
|---|---|---|---|
| B01 | Team `.gen` 两处漂移：`architect.skills`、`info-interaction-officer.mcp` | Profile golden 起点错误 | 单独重生、审 diff、roster gate 全绿 |
| B02 | `architecture/.gen/system-model.v1.json` 漂移 | 新 Surface baseline 会混入旧架构产物 | 重新生成并审查，Architecture check 绿 |
| B03 | semantic `dist/inventory.json` 漂移 | Brain 输入闭集测试不可信 | inventory `--check` 绿 |
| B04 | Brain mount gate 4 败：Distribution 未挂载、两 Brain 服务的 required-contract 预期仍含旧 context | 新 Distribution route 无法在容器运行 | 修挂载/修过时预期后 `selftest_mounts` 绿 |
| B05 | `run-domain-validate.py` 从子进程执行 goal/project validator 时找不到 `_repo` | 全 Domain gate 不是可移植绿线 | 不依赖偶然 PYTHONPATH，23 条 ops.validate 全绿 |
| B06 | Core Doctor 53 对象中 7 红，2 个关键红 | 无法判定部署回归 | 所有红清零，或有书面 waiver + 不属于本改造的独立 issue；关键红必须为 0 |
| B07 | Brain 容器时间早于源码 | live E2E 可能测旧代码 | 从指定 clean SHA 重建/重启，deployment receipt 证明代码新鲜度 |
| B08 | E2E README、CC16、S8、P1 等仍描述/依赖已退役 bridge-holder | 最终 E2E 会验证不存在的架构 | 全仓 live 用例迁到现行 pull/lease/signal 路径，旧 bridge 只留 archive |
| B09 | S1/S9/wipe 等 live 脚本会改主仓再用 `git checkout/clean` 恢复 | 可覆盖用户改动，不能作为自动发布闸 | 改用临时 worktree/fixture/release source；主工作树零 destructive cleanup |
| B10 | 当前架构决策没有一份专门 accepted ADR 汇总四模块新 authority | 未来会被旧 ADR 局部结论反向拉回 | 实施代码前接受专门 ADR，并让两份 design canon 回指 |

因此当前状态定义为：

```text
architecture-ready = true
baseline-ready     = false
production-cutover-ready = false
```

## 3. Go/No-Go 与证据目录

### 3.1 五个门

| Gate | 允许开始什么 | 必须满足 |
|---|---|---|
| G0 Architecture | Wave 0 | design canon 已审；本 plan approved；专门 ADR accepted 或与首个代码 PR 同批 accepted |
| G1 Clean Baseline | Wave 1–3 shadow 代码 | B01–B10 清零；offline 全绿；旧 live 部署/安装基线收据完成 |
| G2 Cross-contract | Wave 4 Distribution v2 | Domain/Brain/Profile 三份 release schema 固定；stable ref 可 join；旧 wire/profile golden 等价 |
| G3 Hand Canary | Wave 5 live 安装 | 隔离 apply/rollback 全绿；bundle 无源码/secret；Brain canary 健康 |
| G4 Production Cutover | Wave 6–7 | CC + Hermes canary、全功能 dry、关键 live journey、panorama、doctor 全绿；回滚演练成功 |

任一 Gate 失败即停止推进后续 Wave。失败不通过加 skip/放宽断言处理；只能修复、回滚或记录为明确非目标并由
架构决策接受。

### 3.2 每个 Wave 的标准收据

每个 Wave 在 `docs/work/<workitem>/reports/` 或最终 closeout 下保存：

```text
source.json          git SHA、dirty=false、生成器版本
offline.json         unit/contract/golden 结果
release.json         Domain/Brain/Profile/Distribution digest
deployment.json      image id、container start time、endpoint、旧/新 digest
install-cc.json      plan、owned-file diff、native validate、MCP health、rollback
install-hermes.json  profile info、content digest、MCP health、rollback
e2e.json             suite/case/pass/fail/skip/report path
doctor.json          pre/post doctor diff
```

报告不得包含 token、OAuth 文件、`.env` 正文或用户内容。

## 4. 统一测试模型

### 4.1 六层测试

| 层 | 名称 | 运行环境 | 主要证明 |
|---|---|---|---|
| T0 | static/ownership | CI，离线 | import 方向、目录 owner、禁旧路径、schema 形状 |
| T1 | unit/red-green | CI，临时目录 | parser/model/validator/adapter 的合法与非法输入 |
| T2 | compile/contract | CI，离线 | v1↔v2、registry↔manifest、Profile source↔release、跨制品 join |
| T3 | package/install | CI/核心机，隔离 HOME | 可重复构建、无 secret/source、幂等、owned-file、失败回滚 |
| T4 | live protocol | 核心机真实服务 | MCP initialize/list/read/call、HTTP release、auth/scope、wire 不漂 |
| T5 | real Hand journey | CC/Hermes/Codex | Agent 真加载身份/技能/MCP，按用户入口完成任务和收敛 |

每个 Wave 至少完成 T0–T2；改变 Distribution 的 Wave 必须完成 T3；改变 Brain runtime 或目标机形态的 Wave
必须完成 T4–T5。

### 4.2 新的总入口

Wave 0 新增一个只编排、不复制测试清单的总入口：

```text
tools/verification/agent-interface-gate.sh
  offline     T0–T2；CI 默认
  install     offline + T3；临时 HOME/Provider root
  live        install + T4；核心机，不调模型
  hand        live + 有界 CC/Hermes canary
  release     hand + 最终 E2E 矩阵
```

它只调用各模块公开 gate，不重新手抄测试文件列表。模块自己的 `ops.validate`、`run-selftests.sh` 和
E2E catalog 仍是清单事实源。总入口负责顺序、收据、fail/skip 规则与环境 preflight。

### 4.3 skip 规则

- `offline/install`：不得 skip；
- `live`：核心服务/MCP/HTTP 不得 skip；
- `hand`：CC 与 Hermes 不得 skip；Codex 可以在未进入本轮生产支持时标 non-blocking，但本机已安装时应跑；
- `release`：计划表中 required 的所有 case 不得 skip；浏览器物理交互若仍需 operator，必须有结构化人工收据；
- 模型判断质量不替代确定性断言。LLM judge 只能补充，不能把硬失败判成通过。

## 5. 外部兼容契约

### 5.1 保持不变的用户面

| 外部面 | 迁移期要求 | 验证 |
|---|---|---|
| `curl <origin>/oc \| sh` | URL、退出码、只安装轻客户端的语义不变 | repo-less 空 HOME 安装 |
| `oc join [slug]` | 项目锚、中央 join、Hand 检测、幂等不变 | 初装/重试/中断恢复 |
| `oc sync` | desired==actual 必须 no-op；变更时事务收敛 | 文件 mtime/digest/receipt |
| `oc doctor` | 旧检查保留，新增 release/adapter/owned-file/MCP health | 健康与红例 |
| `oc run ...` | Runner 仍是独立 component，不并入基础 Profile bundle | Runner zone0/online |
| `/mcp` | initialize/list/read/call 行为、现有 tool/resource wire 保持 | normalized wire snapshot |
| `/oc`、`/bundle/<hand>` | 兼容 URL 保留到所有已登记 Hand 升级 | HTTP contract + access log/hand registry |
| `/do`、`/next` 等入口 | 首次迁移只换所有权，不换用户名字/行为 | command journey |

### 5.2 允许新增的内部协议

```text
oc.domain-surface-catalog/2
oc.mcp-client-manifest/1
oc.agent-profile-catalog/1
oc.installation-plan/1
oc.installed-state/1
oc.release/1 envelope
```

内部协议也必须版本化。Reader 遇到未知 major fail closed；同 major 新增 optional 字段可前向兼容；required
字段/语义变化升 major。所有 release 带 source revision、schema version、content digest、reader compatibility。

### 5.3 Golden snapshot 规范

Wave 0 冻结 normalized golden：

- 全部 concrete Domain 的 object/resource/operation 集合与 schema digest；
- Brain `tools/list`、`resources/list`、resource templates 与 tool input schema；
- 44 个现有 Team profile 的 identity、Hand、skill/MCP/plugin 解析结果；
- CC、Codex、Hermes 目标文件树的相对路径、mode、content digest；
- `oc --help`、join/sync/doctor 的结构化关键输出；
- HTTP `/oc` 和 bundle manifest headers/digest。

Golden 去除 timestamp、absolute HOME、随机 machine id、session id 和 secret ref value。任何 intentional diff
必须在对应 Wave 的契约变更表中逐项解释，不能整份 refresh 掩盖差异。

### 5.4 Rollout flags

只允许三个临时开关：

```text
OC_DOMAIN_SURFACE_MODE=v1|shadow|v2
OC_BRAIN_REGISTRY_MODE=legacy|shadow|primary
OC_DISTRIBUTION_ENGINE=v1|v2
```

默认值按 Wave 推进；`shadow` 只生成和比较，不改变 wire/目标机。开关不是长期产品能力，Wave 7 必须删除。

## 6. Wave 0：清洁基线与安全测试地基

### 6.1 代码/文档动作

1. 合入两份 design canon、本 plan 和专门 ADR；
2. B01–B05 每类漂移/测试入口问题单独修复，不能夹带架构代码；
3. 分类并清零 Doctor 的 7 个红项，确认 `.env` 的 `OC_STORAGE_ROOT` 为宿主绝对路径；
4. 从 clean master 重建/重启当前旧架构 Brain 服务，证明 live baseline 测的是当前代码；
5. 冻结 §5.3 golden；
6. 新增总测试入口与结构化 receipt；
7. 把 live E2E 的 mutation target 改到临时 worktree、测试 board/project 和隔离 HOME；
8. 删除活跃 E2E 中 bridge-holder 假设，转成当前 pull/lease/signal 路径；历史说明移 archive；
9. 为 CC/Hermes 目标状态先做只读 inventory，不改变现有安装。

### 6.2 必跑测试

```text
T0/T1
  docs lifecycle/index
  domain kernel/write-kinds/example-note
  run-domain-validate.py（23 条，0 fail）
  all concrete domain.yaml --check
  domain-capabilities --check
  team-roster workflow 全部命令
  brain-mcp/run-selftests.sh（0 fail）
  infra validate + doctor --selftest

T2/T3
  distribution/tests/selftest_bundle.py
  CC/Codex/Hermes normalized installation golden capture
  MCP wire/resource normalized snapshot capture

T4
  当前旧架构部署后 MCP initialize/list/read + doctor
  e2e/run.sh audit
  e2e/run.sh dry（业务写只进入 test namespace）
```

### 6.3 部署与回滚

- 部署前记录 compose config digest、旧 image id、容器 start time、Brain wire snapshot；
- 对 Storage/provider Home 执行现有白名单 snapshot；
- 只重建需要的 Brain 服务，不先跑全栈 `infra up.sh`；
- 若旧架构自身无法恢复全绿，停止新架构实施，先修基线；
- 回滚只恢复旧 image id/compose revision，不回滚业务数据；本 Wave 不做 schema migration。

### 6.4 退出门

- B01–B10 全部 closed；
- core Doctor 关键红为 0，其他红为 0 或有批准 waiver；
- clean master 的 offline/live 旧架构全绿；
- 主工作树运行任何 E2E 后仍保持 byte-clean；
- golden 与 deployment baseline 收据已提交。

## 7. Wave 1：稳定引用与 DomainSurface v2（纯 additive）

### 7.1 实现

- 在 `domain/` 新增 `refs.py`、`definition.py`、`surface.py`、`provider.py`；
- 保留现有 `schema.py`、`core/domain-manifest.schema.json` 和 ops 入口；
- 在 `manager.py` 旁以 typed DomainDefinition 承载不可反射 metadata；迁移期兼容旧 `manifest={}`；
- 从 Definition + Manager + Model + ResourceProvider 编译
  `.gen/domain-surfaces.v2.json`；
- v1 `domain.yaml` 与 `.gen/domain-capabilities.v1.json` 原样继续生成；
- 给 7 个 reflected Manager 和显式 provider 做 adapter，不改 concrete Manager method；
- 增加 Domain 生产代码禁止 import Team/Brain/Agent Profile/Distribution 的静态门。

### 7.2 测试计划

| 测试 | 正例 | 红例 |
|---|---|---|
| stable ref | 同一 source 每次生成相同 ref/digest | 重名、非法 scheme、Hand/endpoint 编进 OperationRef 被拒 |
| Definition | 不可反射 metadata typed 通过 | 未知字段、重复 owner、operator 引用外域 operation 被拒 |
| Surface | 现有 operation/resource 全覆盖 | signature/schema/URI template 不一致被拒 |
| v1↔v2 parity | 现有 domain/operation/resource/profile metadata 有明确映射 | v2 少 operation/resource 或风险/approval 变更即红 |
| derivation | `domain.yaml --check` 保持绿 | 手改生成 YAML 或 concrete Manager 结果漂移即红 |
| import boundary | 现有 Domain kernel 可独立 import | Domain import Brain/Distribution 即红 |

全量跑 Wave 0 offline gate；MCP wire、Team profile、Distribution golden 必须零 diff。此 Wave 不部署生产行为，
只允许把 v2 artifact 随镜像带入但无人消费。

### 7.3 回滚与退出门

回滚是关闭 `OC_DOMAIN_SURFACE_MODE=shadow` 并删除 additive artifact；v1 不受影响。退出时：

- v2 100% 覆盖 v1 可用 surface；
- 反射/调用/落盘字节行为不变；
- concrete Manager 派生关系和现有 import path 不变；
- 连续两次 clean build 产生同一 digest。

## 8. Wave 2：Brain SurfaceRegistry 与 Client Manifest

### 8.1 Wave 2A：影子注册图

- 新建 `brain-mcp/surface/` model/registry/policy/validate/client_manifest；
- Domain、Application/usecase、Team MCP connector 三类 source 统一产 Registry entry；
- compatibility registrar 包装现有 `register(mcp)`，先记录 normalized entry，再继续走旧 FastMCP 注册；
- 从影子 registry 生成 McpClientManifest，但运行 wire 仍由 legacy path 提供；
- `/oc`、bundle route 暂时只定义 Distribution port，不移动运行 handler。

测试：

- Registry logical ref、wire name、owner 唯一性红绿例；
- registry vs live FastMCP `tools/list/resources/list` 全集合/逐 schema diff；
- request injected 参数不进入 manifest；
- auth/scope/approval/audit policy 没有因 manifest 简化而丢失；
- Team connector public view 到 Brain binding 一一对应，secret value 不序列化；
- Client Manifest 确定性、schema compatibility 和内容 digest。

退出：shadow registry 与 legacy live wire 完全等价，所有差异均归一化后为 0。

### 8.2 Wave 2B：Registry 成为 runtime primary

- FastMcpProjector 从同一 Registry 注册真实 Tool/Resource；
- 按 source slice 逐组切换，不一次改完 server.py；
- 每切一组都删除对应 legacy direct register 清单，不能长期双注册；
- `server.py` 最终只做 composition；
- Brain 发布自足 McpClientManifest Release；
- Distribution HTTP route 改为明确 port mount，外部 URL 不变。

测试与部署：

1. offline registry/manifest/wire golden；
2. 临时端口启动 Brain，跑 MCP initialize/list/read/call；
3. 对所有 mutation 跑 auth/scope/approval/audit 负例，不在生产数据上做写探测；
4. 构建新 Brain image，先启动 canary 端口并与 :8932 做 normalized diff；
5. 通过后滚动重启 orchestrator 与 cockpit-bot；
6. 跑 doctor、Brain selftest、`e2e dry`、panorama p0/p2/p4 的无模型硬断言。

回滚：切 `OC_BRAIN_REGISTRY_MODE=legacy` 或恢复旧 image；Registry 不拥有业务数据，不需要数据回滚。

退出：live wire 与 McpClientManifest 同源，`server.py` 不再持工具闭集真相，现有 Hand 不升级也能继续连接。

## 9. Wave 3：Agent Profile 一级模块（影子编译）

### 9.1 实现

- 创建 `agent-profile/` model/schema/api/system/business/compile/ops/tests；
- System projector：DomainSurface.operator + system policy/skill → System Profile；
- Business projector：Team public Role/Skill/Resource/Hand view → Business Profile；
- Profile Release 自足携带 policy、role body、skill、reference 与必要 script content；
- Business Profile 必须保留 `applicability.hands`；
- Team 不 import Agent Profile，projector 在消费侧只读；
- 迁移期 System projector 可读旧 Manager profile metadata，但不写回 Team。

### 9.2 测试计划

- AgentProfile schema 合法/非法、ProfileRef 唯一性；
- 44 个 Team Role 的 identity、Hand、resource resolution 与旧 profile golden 逐项等价；
- 每个 System Profile 与 Domain OperatorSpec 一一对应；
- Business Hand applicability 缺失、未知 Hand、Resource 与 Role Hand 冲突时 fail closed；
- required OperationRef/ResourceRef 必须存在；
- Release 离线、自足、content digest 正确，删除 Team 源码后仍可读取全部 Profile 内容；
- Profile identity 不得出现 wire_name、endpoint、native path、token；
- Team Core 文件与解析行为零 diff。

### 9.3 E2E 与退出门

此 Wave 尚不替换目标机文件，但新增两个只读 E2E：

1. 从业务意图按 routing description 发现 Business Profile，并证明 Hand applicability 正确；
2. 从 Domain manager 意图发现 System Profile，并能解析其全部 logical operation。

旧 Team profile 继续服务。退出要求新 Release 可完整代表旧 profile，且 Team 的
Role/Skill/Resource/selector/binding/hand 核心抽象未改变。

## 10. Wave 4：Distribution v2 双制品消费与事务安装

### 10.1 Wave 4A：并行 renderer/package

- 新增 ResolvedProfile、InstallationPlan、InstalledState；
- 只以 McpClientManifest + AgentProfileRelease 为业务输入；
- 建立 CC、Hermes、Codex target capability matrix；
- entrypoint/lifecycle/adapter 属于 Distribution 自有 source；
- v2 renderer 与现有 Team materialize renderer 并行产出；
- bundle 只含 release content、rendered files、manifest 和 applier，不再运输 Team/Domain/Brain compiler 源码；
- 相同 release + adapter version 产生相同 package digest。

测试：

- 跨制品 join 的 missing/duplicate/incompatible ref 红例；
- required target feature unsupported 必须失败，emulated 必须入 plan；
- CC/Codex/Hermes 新旧目标树 normalized byte/semantic diff；
- tar/zip 路径穿越、symlink、secret、repo absolute path 和 compiler source 扫描；
- repo-less 环境只凭 package 完成 dry apply；
- `claude plugin validate <staged-plugin>`；
- Hermes `profile info/install` 对临时 HERMES_HOME 的结构验证；
- Codex 在临时 CODEX_HOME/local marketplace 的 plugin add/list/remove。

### 10.2 Wave 4B：事务 apply/reconcile

- stage → diff → backup owned files → atomic replace/native install → MCP register → health → ledger commit；
- 引入 `~/.oc/installations/<target>/<scope>.json`；
- 未进 ledger 的用户文件、第三方 plugin 和未知文件不得覆盖/删除；
- `oc sync` 相同 digest 必须真正 no-op；
- join/sync 中断后按 pending receipt 继续，不重复创建 Project/Board；
- v1 CLI 调用 v2 engine，公开命令和退出码保持兼容。

故障注入测试至少覆盖：

| 故障点 | 必须结果 |
|---|---|
| 下载中断/错误 digest | 未进入 stage/apply |
| schema 不兼容 | fail closed，旧安装不变 |
| 写一半失败 | 恢复全部旧 owned files |
| MCP register 失败 | 回滚文件和注册，保留失败 receipt |
| native validator 失败 | 不提交 InstalledState |
| state ledger 写失败 | 回滚目标或明确 pending，可重试收敛 |
| 重复 join/sync | 无重复注册、无重复 Project/Board |
| 用户改了 OC-owned file | doctor 报 drift；sync 按政策备份再收敛 |
| 用户自有同名文件 | 默认拒绝接管，除非显式 adoption |

退出：v2 package/apply 在隔离环境全绿，v1 仍是生产默认；repo-less package 不含上游源码/secret。

## 11. Wave 5：CC/Hermes 双 Hand canary 与生产切换

### 11.1 Claude Code canary

分两段，先不持久安装：

```text
distribution render/package --target claude-code --scope canary
claude plugin validate <staged-plugin>
claude --plugin-dir <staged-plugin> --strict-mcp-config --mcp-config <generated> -p <bounded prompt>
```

断言：

- plugin inventory 中 agents/skills/hooks/MCP 与 InstallationPlan 一致；
- Business Profile 只在匹配 CC applicability 时可选；
- System Profile 能调用现有 Brain operation；
- `/do`、`/next` 等入口仍在，命令行为不变；
- MCP initialize、只读 Resource、一个隔离 namespace mutation 走真实 wire；
- 不读取 Team/Domain 源码；
- session 退出后没有持久修改用户 CC Home。

无持久 canary 通过后，在专用临时 HOME 跑 install/sync/rollback；最后才对核心机真实 CC 安装，安装前备份
OC-owned files 和旧 MCP registration，并用 ledger 精确回滚。

### 11.2 Hermes canary

Hermes 必须在真实容器环境验证，不能因为宿主没有 `hermes` 就 skip：

```text
docker exec oc-hermes-agent /opt/hermes/.venv/bin/hermes profile install <canary-dir>
docker exec oc-hermes-agent /opt/hermes/.venv/bin/hermes profile info <canary-profile>
docker exec oc-hermes-agent /opt/hermes/.venv/bin/hermes -z <bounded prompt> ...
```

使用唯一 profile 名 `oc-e2e-<run-id>`，不覆盖 default/cto/dev 等生产 profile。断言：

- SOUL/profile/skills/config 与 AgentProfile Release 一致；
- 原生 Hermes kanban 仍禁用，Card authority 只在 Brain；
- MCP config 指向 Brain Manifest 声明的 server；
- pull/lease/signal 完成一张测试 Card；
- profile update 保留 Hermes 用户态数据，只替换 Distribution owned content；
- profile delete/Distribution rollback 后 canary 无残留。

### 11.3 切换顺序与回滚

1. CC 无持久 canary；
2. Hermes 隔离 profile canary；
3. CC 临时 HOME install/upgrade/rollback；
4. Hermes canary profile update/rollback；
5. 核心机 CC 生产 `OC_DISTRIBUTION_ENGINE=v2`；
6. Hermes 生产 profiles 分批 sync，每批后 health；
7. 远程/L2 repo-less Hand 最后切。

任一阶段失败：停止后续目标，恢复旧 package/release pointer 和 ledger 备份；Brain wire 因 Wave 2 已保持兼容，
不要求连带回滚 Brain。退出要求 CC 与 Hermes 各有一次 install、一次 no-op sync、一次升级、一次故障回滚、
一次真实 Agent 调用收据。

## 12. Wave 6：迁移所有权并改造 E2E

### 12.1 代码迁移

- System manager Role/policy/skill 从 Team 移到 `agent-profile/system`；
- Team `command` 迁 `distribution/entrypoints`；
- Team `hook` 迁 `distribution/lifecycle`，target script 迁 adapter；
- Team MCP/cc-plugin/Hand descriptor 保留；
- Team materialize public API 变成单向 compatibility shim，调用 Agent Profile/Distribution；
- Brain profile discovery 改读 Agent Profile public API；
- bundle route 只读 Distribution release store；
- CI path triggers 跟随影响面更新，Team Core 变化仍触发 Profile/Distribution contract tests。

### 12.2 现有 E2E 迁移表

| 现有用例/脚本 | 当前问题 | 目标断言 |
|---|---|---|
| CP*/TM*/EQ* | 大量直接读 Team materialize/profile 内部 | 通过 Team public view、AgentProfile Release、InstallationPlan 验证 |
| LN04/LN08 | 直接调用 Team CC/Codex apply | 调 Distribution adapter/apply |
| S0 onboarding | 硬编码“四命令+hooks+agents” | 从 release/plan 派生期望，并验 `oc join/doctor` |
| S1 team+learn | 容器内直接 `install-team.sh`，修改主仓 | 测试 Team fixture → Profile compile → `oc sync`；临时 worktree |
| S4 learning | 仍读旧 resources 路径/profile 目录 | 读 Team public resource + Agent Profile Release |
| S6 resilience | 直接调 `~/.claude/hooks/lib/squad-sync.py` | 用户入口 `oc sync/doctor` + Brain unavailable/recover |
| S8、CC16、P1 | 仍依赖 bridge-holder | 改为当前 work pull/lease/signal；通知单独按现行机制验 |
| S9 sync | 改主 roster、build 后 `git checkout` | fixture release vN→vN+1，远端 `oc sync`，不碰主仓 |
| wipe.sh | 兜底手写命令/Hook 清单 | 只按 InstalledState owned_files 清理 |

### 12.3 兼容期测试

- v1 shim 与 v2 API 对同一输入返回相同 profile/install plan；
- 全仓 static gate 禁止新增对 `team/materialize` 内部 import；
- Team catalog 删除 command/hook 后，Role/Skill/Resource/labels/selector/binding/hand 解析 golden 零变化；
- 旧 CLI/HTTP/Hand 在未升级时仍能读取兼容 package；
- 新 CLI 只消费两份 release，不读取 Team/Domain/Brain source。

退出：生产已完全走 v2；旧 shim 只有兼容流量并带可观测计数；所有活跃 E2E 不再引用旧内部路径/bridge。

## 13. Wave 7：兼容层退役与依赖闸收紧

只有满足以下条件才删除：

- 两次连续 clean release 的 CC/Hermes 全量 E2E 通过；
- Hand registry/access log 中无旧 bundle/schema reader；
- Team materialize shim 调用计数为 0；
- Manager 旧 profile/manifest 字段已无生产消费者；
- rollback 目标至少保留最近一个已验证 v2 release，不依赖 v1 compiler。

删除动作：

- Manager 旧接口层 `profile/manifest` compatibility 字段；
- Domain v1 capability catalog 消费者；是否保留 v1 生成器由外部 reader 统计决定；
- Brain legacy registrar、persona/server 手写闭集；
- Team materialize compiler/install/bundle/CLI 残留；
- Distribution bundle 中全部上游源码；
- rollout flags、旧路径豁免、旧 E2E fixture 和活跃文档表述。

删除后全仓门必须证明：

```text
Domain !imports Team/Brain/AgentProfile/Distribution
Team !imports AgentProfile/Distribution internals
Brain !imports AgentProfile and !reads Team profile/materialize
AgentProfile !imports Brain/Distribution and !writes Team
Distribution !reads Domain/Team/Brain source
Runtime Hand !runs source compiler
```

## 14. 最终 E2E 全量回归计划

### 14.1 测试环境

- Source：clean、tagged candidate SHA；
- Brain：candidate image + 已备份 Storage；
- CC：核心机现有登录态，优先 `--plugin-dir` canary，再 ledger 管理的生产安装；
- Hermes：`oc-hermes-agent` 内唯一 canary profile；
- Codex：临时 CODEX_HOME；
- Remote：L2/l3-host repo-less bundle 路径；
- Project/Board/WorkItem：统一 `e2e-<run-id>` namespace；
- User HOME：除最后生产 canary 外均临时目录；
- Report：所有 hard assertion 写 JSONL/JSON receipt，不只保留终端文本。

### 14.2 Release 候选执行顺序

| 顺序 | Suite | 目的 | skip 策略 |
|---:|---|---|---|
| 1 | `agent-interface-gate offline` | 所有静态、单元、生成、契约、golden | 0 skip |
| 2 | `agent-interface-gate install` | 三 target 隔离 package/apply/rollback | 0 skip |
| 3 | Brain canary protocol | 新旧 wire/manifest、auth/scope、HTTP release | 0 skip |
| 4 | CC plugin canary | 真 CLI 加载 Profile/Skill/Hook/MCP | 0 skip |
| 5 | Hermes profile canary | 真容器 profile + Brain 调用 + lease/signal | 0 skip |
| 6 | `e2e/run.sh dry` | 115 功能断言中的 auto 集；更新后 catalog 必须同步 | browser/live 按 tag，不得误算 pass |
| 7 | `e2e/run.sh runner zone0` | Runner/placement/lease 不受 Profile 重构影响 | 0 skip |
| 8 | 关键 live cases | CC 执行、Business/System Profile、join/sync | required 0 skip |
| 9 | Mode-B S0–S9 | onboarding、team learn、隔离、韧性、传播 | 手机物理项可人工 receipt，其余 0 skip |
| 10 | Panorama P0–P4 | 三面同真、生命周期、tenancy、上下文、降级 | 0 skip |
| 11 | Runner online/full | 若 Distribution/Runner component 或 Hand routing 受影响 | full 默认 skip=fail |
| 12 | endurance | 若 lease/runner 代码或部署改变，跑 >45min；否则引用同 SHA 既有收据 | 条件 gate |
| 13 | Post-deploy doctor | 核心服务、release、两 Hand、owned drift | 关键红 0 |

### 14.3 必须覆盖的用户旅程

#### E1 全新 CC 接入

```text
空目录/无 OC 状态
→ curl /oc | sh
→ oc join <test-project>
→ oc doctor
→ Claude --plugin-dir/生产 plugin 看见 Business + System Profile
→ 读一个 Resource、调用一个只读 Tool
→ 完成一张 test Card
```

断言中央 join 与本地锚一致，MCP 只注册一次，Profile 适用 Hand 正确，第二次 sync no-op。

#### E2 Hermes Profile 安装与工作

```text
Profile Release
→ Distribution Hermes package
→ hermes profile install/info
→ canary profile 读取 SOUL/Skill
→ Brain work pull/lease
→ signal done
→ profile update
```

断言 Hermes 原生 kanban 不成为第二 Card authority，update 保留用户态，rollback 可恢复。

#### E3 System Profile 管理 Domain

以 `project-manager` 为代表：Profile 从 Domain OperatorSpec 来，调用 Brain 的 project operation，真实写入测试
namespace，并由原有 validator/approval/audit 收口。Team 中不存在同名 System Role 注册依赖。

#### E4 Business Profile + Team MCP Resource

以 `dev` 为代表：Team Role/Skill/Resource/Hand → Business Profile；Profile requirement 经 Brain Client
Manifest 解析 connector；Distribution 不直接读 Team，Agent 能调用 MCP，服务端仍做 auth。

#### E5 声明传播

在隔离 fixture 把 Team Business Skill/Role revision 从 N 改到 N+1：编译 Profile Release → package digest 改变
→ 远程 Hand `oc doctor` 报 stale → `oc sync` 收敛 → 新会话看见新内容。主仓与生产 Team truth 不被测试修改。

#### E6 失败与恢复

- Brain 不可达时旧已安装 Profile 仍可启动，但 MCP health 明确 degraded；
- Brain 恢复后 `oc sync/doctor` 收敛；
- package 下载损坏、MCP register 失败、native validate 失败都回滚；
- 未在 ledger 中的用户/第三方文件不动；
- 重启 Brain、Hermes container、CC 新会话后 release digest 不漂。

#### E7 跨用户/跨项目安全

复用 P2/现有 scope tests，确认 Profile/Distribution 的便利性没有扩大 Brain 权限：A 用户/项目看不到 B 数据，
Profile 声明需要某 Tool 不等于获得授权，unauthorized/not-found 外部形状保持原规则。

### 14.4 最终通过标准

最终发布必须同时满足：

1. required suite 0 fail、0 skip；
2. Doctor 关键红 0；
3. MCP wire intentional diff 清单为空，或全部有已接受版本迁移；
4. Team Core 七项保护抽象 golden 零变化；
5. Domain concrete Manager 派生、调用与生成 YAML 等价；
6. Distribution package 无 Team/Domain/Brain compiler source 和 secret；
7. CC 与 Hermes 均完成 install/no-op sync/upgrade/rollback/真实调用；
8. repo-less L2 只凭 package 可接入；
9. 主工作树、用户非 OC 文件和生产业务数据没有测试残留；
10. deployment/installation/E2E/doctor 收据齐全且可由另一人复核。

## 15. 实施拆分与提交纪律

建议按以下独立 change set 推进，每个 change set 可单独回滚：

```text
C0 baseline-only fixes + golden + safe harness
C1 Domain refs/definition/surface shadow
C2 Brain registry shadow + client manifest
C3 Brain runtime primary
C4 Agent Profile shadow release
C5 Distribution resolver/renderer/package
C6 Distribution transaction/apply + OC CLI integration
C7 CC/Hermes canary and production switch
C8 ownership migration + E2E rewrite
C9 compatibility deletion + final closeout
```

禁止把 baseline refresh 与新逻辑放在同一个提交；禁止一个提交同时切 Brain runtime、目标机安装和删除旧链；
禁止在没有 golden diff 的情况下批量重生所有制品。

## 16. 开工清单

开始 Wave 0 前：

- [ ] 本 plan 经创始人确认并改为 approved；
- [ ] 专门 ADR 编号与 migration authority 确定；
- [ ] 当前文档提交，工作树只剩明确归属的用户文件；
- [ ] 为 B01–B10 建立独立修复记录；
- [ ] 确定核心机 Storage/provider 备份命令与回滚 owner；
- [ ] 确定测试 run-id/namespace/临时 HOME 约定；
- [ ] 确定允许产生模型费用的 suite 与预算；
- [ ] 先跑旧架构全绿并保存 baseline receipt。

在这些复选项完成之前，只做 Wave 0，不开始 Wave 1 代码。

## 17. 关联

- 顶层边界：[`../design/top-level-module-architecture.md`](../design/top-level-module-architecture.md)
- 四模块详细设计：[`../design/agent-interface-compilation.md`](../design/agent-interface-compilation.md)
- 验证面：[`../design/verification-plane.md`](../design/verification-plane.md)
- 安装现状：[`../design/install-architecture.md`](../design/install-architecture.md)
- 当前 E2E：[`../../e2e/README.md`](../../e2e/README.md)
- 全景 E2E：[`panorama-e2e-l5-spec-and-plan.md`](panorama-e2e-l5-spec-and-plan.md)
