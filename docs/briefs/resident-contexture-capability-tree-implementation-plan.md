---
doc: plan
title: "Resident Contexture 能力树实施计划"
status: implemented
owner: architect
summary: "在不移动 Machine、Hands、agentgateway、Task Automation 和 Information Event authority 的前提下，以 Hermes 为首个 Provider 落地 resident Contexture 树、Provider-neutral projection 与宿主 MCP report ledger。"
last_reconciled: "2026-10-27"
design_ref: "docs/briefs/resident-contexture-capability-tree-detailed-design.md"
baseline: "2c111cd7"
---

# Resident Contexture 能力树实施计划

> 状态：后端协议、Hermes Adapter、Agent Reported ledger 与 Cockpit W6 迁移均已实施；真实 Muse 宿主接入待取得环境后执行。目标设计见
> [`resident-contexture-capability-tree-detailed-design.md`](resident-contexture-capability-tree-detailed-design.md)。
> 每一波完成后在本文记录代码证据和 Gate；未完成波次不能写成现状真相。

## 1. 目标与完成标准

本次实施完成时必须同时满足：

1. OC Runtime Contexture 出现稳定 `resident` 根，按 `providers / automations / connections` 渐进披露。
2. Hermes 是第一个 Provider；现有 Schedule CRUD、run-now、Run history/output 经新树可用。
3. Information Connections 经新树可查询，但 Information Event/Outbox/Officer authority 不迁移。
4. 常驻宿主可经同一 OC MCP 上报 Provider、Definition、Run 和 Connection 的有界事实；不存在万能
   `update-tree`。
5. API Managed 与 Agent Reported 是两种 Provider control mode；无供应商 API 时不伪造主动控制。
6. 旧 `schedule`、`information` 兼容入口、Machine、Hands、Omnigent 和 agentgateway 行为保持不变；Cockpit
   自动化与信息集成切到统一 Resident 投影。
7. 用 Hermes fixture 验证读取、写入和运行；用无 API 的第二个 fake Provider 验证宿主上报及路由不绑 Hermes。
8. Contexture compile/list/inspect、领域测试、存储迁移测试和相关既有回归通过。

## 2. 调用与 authority

```text
Agent / Resident Host / Cockpit
        │ MCP / explicit HTTP
        ▼
capabilities/resident                 入站翻译；不含业务规则
        ▼
modules/resident/api                  consumer-neutral contract
        ▼
ResidentApplication                   聚合、授权、ref 路由、partial failure
   ├── Hermes projection adapter ──► existing ScheduleAPI / InformationAPI
   └── Report repository          ──► bounded provider/run/connection ledger
```

宿主执行一次任务后的两类写入：

```text
业务结果    → 既有 Project / Work / Information / Document Tool
运行证据    → resident/providers|automations|connections report Tool
```

Resident report 只保存状态、摘要、digest、result refs、freshness 和 provenance；不保存 transcript、浏览器
帧、原始输出目录或凭据。

## 3. 波次

### W0 · 设计与基线

- [x] 产品方向备忘录。
- [x] Resident Contexture 树详细设计。
- [x] 明确 Agent Reported 是无 API 默认路径，API Managed 是可选增强。
- [x] 记录 dirty worktree；不触碰既有 Omnigent 配置改动。
- [x] 保存相关测试基线（既有 Schedule/Information suites 作为兼容门禁）。

退出门：详细设计覆盖每个节点的公开文案、读写门、Module/Adapter 边界和迁移顺序。

### W1 · Resident 纯模型与 API

状态：**完成**。

新增：

```text
oc_app/modules/resident/
├── api/facade.py
├── domain/{model.py,refs.py}
├── application/{ports.py,service.py}
└── adapters/{hermes.py,reported.py,reports.py}
```

要求：

- canonical ref 编解码 fail closed；调用者不能直接提交 external ID；
- Provider/Automation/Run/Connection 输出均带 schema、provider_ref、freshness、supported_actions；
- 聚合列表保留 partial provider failure；
- Hermes adapter 只调用 ScheduleAPI/InformationAPI，不 import Hermes transport；
- Automation list 不返回 instruction body；get 才返回；Run list 不返回 output body。

退出门：领域测试用 Hermes fake Schedule/Information API 验证完整投影和写路由。

### W2 · Contexture 树

状态：**完成**。当前编译面为 76 Roles / 62 Skills / 366 Tools。

新增 `oc_app/capabilities/resident/`，注册：

```text
resident/manifest
resident/providers/{diagnose-provider,list,get}
resident/automations/definitions/{author-automation,change-automation,list,get,validate,
                                  create,update,pause,resume,delete}
resident/automations/runs/{recover-automation-run,list,get,get-output,start}
resident/connections/{diagnose-connection,list,get}
```

要求：

- description/instructions 与详细设计逐字一致；
- Skill `uses` 全部解析；
- read/write 使用正确 Contexture gateway；
- `resident://manifest` Resource 指向 `resident/manifest`；
- 旧 `schedule` 和 `information` roots 保留。

退出门：Contexture check/list/inspect 与 application-root/routing tests 更新且通过。

### W3 · Hermes 真链路验证

状态：**完成**。

- 使用现有 Hermes Schedule HTTP fixture 验证 list/get/create/update/pause/resume/delete/start。
- 使用 Information Hermes identity fixture 验证 Provider 与 Connection 状态。
- 验证 Provider 不可达返回 partial/stale，而不是空列表。
- 验证新树写入后旧 Schedule API 立即可见，证明没有第二 authority。

退出门：`check_resident_hermes.py` 与既有 schedule/information suites 通过。

### W4 · Agent Reported ledger

状态：**完成**。

新增 append-only schema migration 和 typed repository：

```text
provider observation
reported automation definition
automation run transition
connection observation
idempotent report receipt
```

规则：

- Reporter Principal 必须绑定 Provider；
- generation/sequence 单调，等值同 digest 幂等，等值异 digest 冲突；
- terminal Run 不倒退；
- report 不修改 managed Definition；
- result refs 只作为引用保存，业务对象仍由原 owner Tool 写入；
- payload 有大小和字段闭集；无 secret。

Contexture 增加：

```text
resident/providers/report-observation
resident/automations/definitions/report
resident/automations/runs/report
resident/connections/report-observation
```

退出门：用绑定的 Agent Reported host principal 完成 register → running → succeeded → query 闭环，并验证
越权、乱序、重放和 terminal rollback 全部 fail closed。API Managed Hermes 必须拒绝宿主改写 Definition；其
真链路由 W3 单独验证。

### W5 · 第二 Provider 与兼容验收

状态：**完成（contract fixture）**。真实 Muse/Grok 接入仍须等到取得宿主环境后执行，但不再需要供应商
API：fixture 使用 `ReportedResidentProvider`，只经 report ledger 与 Hermes Managed Provider 共存。

- 注册无供应商 SDK 的 Fake Reported Provider；
- 同时列出 Hermes Managed 与 Fake Agent Reported；
- 验证 ref 路由、partial failure、supported_actions 和 control_mode；
- 运行所有相关既有回归；
- 文档只把真实落地部分积分到 `docs/design/`。

退出门：两个 Provider 可共存，移除 fake 不影响 Hermes，旧入口无行为漂移。

### W6 · Cockpit 微调

状态：**完成**。页面位置保持不变，旧 `schedule` / `information` 根继续作为兼容入口。

- 自动化页面数据切到 Resident projection，位置保持；
- `Cron Hermes` 硬编码改为 Provider badge；
- Information Connections 改读 Resident Connections；
- Agent Reported Provider 不显示不可执行的 OC 控制按钮；
- Machine/Agent、程序访问、外部工具页面不动。

Panel 新增显式 Resident BFF DTO 和动作白名单；浏览器不解析 Provider external ID，也不获得 report 写入口。

## 4. 回滚

- W1—W3 为增量 facade：从 Contexture roots 移除 `ResidentRole` 即可停止新入口，旧 Schedule/Information
  继续工作。
- W4 migration 只新增 owner 表；回滚代码不得删除表或数据。旧版本因 migration prefix 不匹配会 fail
  closed，故生产回滚必须使用包含该 migration 的兼容版本。
- 不做 Schedule/Information 双写和数据搬迁，因此无需反向迁移 Provider job。

## 5. 验证命令

```bash
.venv/bin/python ops/source_manager.py prepare --id contexture
CONTEXTURE_SRC="$(.venv/bin/python ops/source_manager.py path --id contexture)"
PYTHONPATH="$CONTEXTURE_SRC:$PWD" .venv/bin/contexture check
PYTHONPATH="$CONTEXTURE_SRC:$PWD" .venv/bin/contexture list
PYTHONPATH="$CONTEXTURE_SRC:$PWD" .venv/bin/contexture inspect resident --all
uv run python -m oc_app.tests.check_resident_domain
uv run python -m oc_app.tests.check_resident_surface
uv run python -m oc_app.tests.check_resident_hermes
uv run python -m oc_app.tests.check_schedule_domain
uv run python -m oc_app.tests.check_schedule_transport
uv run python -m oc_app.tests.check_information
uv run python -m oc_app.tests.check_application_root
uv run python -m oc_app.tests.check_routing_surface
```

最终再运行仓库与本改动相关的完整 OC App selftest；任何未覆盖的失败必须明确归因，不能只凭窄测试宣布完成。

## 6. 实施记录

| 波次 | 状态 | 代码证据 | 验证证据 |
|---|---|---|---|
| W0 | complete | 本文、详细设计、既有 root 保留 | ADR validator；既有 Schedule/Information tests |
| W1 | complete | `oc_app/modules/resident/{domain,application,api,adapters}` | `check_resident_domain` |
| W2 | complete | `oc_app/capabilities/resident`、`ResidentRole`、`resident://manifest` | Contexture check；`check_resident_surface`；root/routing tests |
| W3 | complete | `HermesResidentProvider` 只依赖 ScheduleAPI/InformationAPI | `check_resident_hermes`；Schedule HTTP/ownership tests |
| W4 | complete | `resident.v1` migration、`SqlResidentReportRepository`、四个 report Tools | `check_resident_reports`；Storage custody selftests |
| W5 | complete | Managed Hermes + no-API Reported fixture 共存 | provider routing/control_mode/partial/stale tests |
| W6 | complete | `cockpit/{contract,panel,web-next}` 的 Resident DTO、BFF 与两个页面 | Panel tests、Web lint/build/UI contract、J15 |

## 7. 已落地的终态约束

- Hermes 当前走 `api-managed`：Resident 只是薄投影，写入仍由现有 Schedule authority 完成。
- 没有供应商 API 的 Provider 走 `agent-reported`：宿主自己执行、自己通过 OC MCP 记账；OC 不模拟点击
  Muse/Grok App，也不把网页自动化包装成可靠控制面。
- Agent Reported Provider 必须先有静态 Declaration 和 reporter Principal binding；运行时报告只能更新稳定
  节点下的数据，不能动态增删 Contexture 节点。
- report ledger 是追加式证据账，不是 transcript 或供应商状态的镜像库；同 generation/sequence 重放必须同
  digest，terminal Run 不得回退，credential-shaped 字段拒绝入库。
- `result_refs` 写入前必须通过既有 owner 的读取授权；当前组合根认可 Project、Project Intent 与
  Information Event ref，其他 owner 以后按明确用例扩展。
- Hermes Create 的 idempotency key 不能穿透到现有物理 Provider，因此回执明确标记
  `not-provider-enforced`；不能把它宣称为 exactly-once。
