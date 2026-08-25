---
doc: work
title: "Infra 域 Contexture 化 —— 设计与执行计划"
status: done
owner: architect
workitem_ref: ""
---

# Infra 域 Contexture 化 —— 设计与执行计划

> 基线：`one-creator@d60cd6cf`（`docs(handoff): hand over the Team declaration refactor`）。
> 实施 Session 必须重新记录实际 SHA，不得把本文日期当未来事实。
>
> 承接 [`contexture-oc-app-target-architecture.md`](contexture-oc-app-target-architecture.md) 与
> `contexture-oc-app-migration-program.md:5.5` 的裁决，把那两句话展开成可执行的步骤。
> 同时结清 `docs/handoff/2026-08-23-team-contexture-declaration/001-session-handoff.md`
> 待办第 4 条（"怎么把网关纳进 infra 模型是 infra 自己的问题"）。

---

## 0. 决定

| | |
|---|---|
| **拆成两半** | `infra/` 这个目录名下今天装着两个不同的东西，本轮把它们分开 |
| **声明半边** | `core/*.yaml` · `api.py` · `infra-ops/` · `views/gen_system_view.py` → **`oc_app/domains/infra/`** |
| **执行半边** | `build/` · `compose/` · `deploy/` · `governance/`（doctor + 人读视图）→ **留在 `infra/`** |
| **判据** | 不是"文件现在在哪"，是"谁拥有这项事实"。声明与读取是领域事实；把镜像构建出来、把栈拉起来、拿探针去戳宿主，是交付与运维执行 |
| **消灭 fork** | `infra/api.py`(661 行) 与 `oc_app/.../declarations.py`(131 行) 是同一个投影的两份实现，本轮合成一份。这不是重构洁癖：它们**已经分叉了**（见 §1.1） |
| **不新增写口** | ADR 0104 裁定 infra 不补 typed mutation，本轮不推翻。声明仍是 as-code YAML + PR |

### 0.1 拆开之后两边各是什么

```
oc_app/domains/infra/     系统跑在什么之上 —— 这件事的声明、模型、读取、校验与投影
infra/                    让它真的跑起来、并拿探针确认它还跑着 —— build · compose · deploy · probe
```

`infra/README.md` 里"标准对象声明在 core/"那句话在本轮之后不再成立，README 要重写。

---

## 1. 为什么现在做：四条实证，不是判断

以下每条都在基线 `d60cd6cf` 上跑出来过。

### 1.1 `oc_app/domains/infra` 现在是坏的

Team 重构删除了 `oc_app/domains/team/infrastructure/`，`declarations.py:22` 把 catalog 路径
写死在那底下：

```
oc_app/domains/infra/infrastructure/declarations.py:22
_CATALOG = .../team/infrastructure/declaration_data/core/catalog.yaml   ← 已不存在
```

实测：`raw()` 通过，`edges()` / `findings()` / `procedure_diff()` 全部
`RuntimeError: Infra declaration unavailable`。`oc_app/tests/check_architecture_infra_differential.py`
以这个 traceback 失败。**infra Role 的 `query` 工具除了空参概览外，所有路径都抛异常。**

同一处，`infra/api.py` 在那次重构里被改对了（`api.py:492` 的注释解释了为什么无显式 catalog 就返回空），
**fork 的另一份没跟**。这就是两份实现并存的第一次分叉，而它花了不到一天就发生。

第二处分叉：`api.py::graph_findings()` 会检查 `declared_in` 指向的仓内路径是否存在，
`declarations.py::findings()` **不检查**。所以搬迁如果只是"删掉老的留下新的"，会静默丢掉一道闸。

### 1.2 CI 是空触发

`.github/workflows/infra-validate.yml:7` 的 paths 里写了 `oc_app/domains/infra/**`，
三条 run 却全在跑 `infra/` 的老脚本，**一条都不碰 oc_app**。
`oc-app-selftest.yml` 只跑 4 个 team 测试。所以 §1.1 在 CI 里是绿的。

### 1.3 `onboard-http-mcp` 规程已经判不了真

`selftest_procedures.py`：**11 过 · 4 败**，全是同一根因 ——
`procedures.yaml:41` 那条 `kind: capability, where: {transport: http}` 的 produces
读的是 Team 的 catalog，而 Team 不再声明 transport。

`procedures.yaml:19` 自己写着"每个 exemplar 必须满足它自己的规程，差集恒为空"。这条纪律现在是破的。

### 1.4 两条 declared_in 悬空 + 一个网关目标无人承载

`api.py::graph_findings()` 实跑（它能抓，但 `validate.py` 只调 `validation_errors`，没接进 CI）：

```
- infra://usage-sweep      → team/governance/usage/sweep.py     （team/ 根壳已随 Team 重构删除）
- infra://ticnote-recorder → team/core/skills/ticnote-api.md    （同上）
- infra://hermes-native-cron 是 critical 但没有任何断言看着它
- infra://memory-space       是 critical 但没有任何断言看着它
```

前两条是 Team 重构的直接遗留。`usage-sweep` 自己的 `recovery` 已经写了新路径
`oc_app/domains/team/assets/governance/usage/sweep.py`，只有 `declared_in` 没改。

另外，本轮建模改动会立刻多抓一条（见 §2.1）：网关有 4 条路由指向 `http://github-mcp:9000/mcp`，
而**全仓没有任何 compose 服务或 infra 组件声明 `github-mcp`**。
Team 重构刚刚第一次启用的那四份 GitHub 精确授权，路由到一个本仓不承载的主机。

---

## 2. 三个要判断的模型问题（不是搬运）

搬文件是机械的。这三条必须先定，否则搬过去的是一个已知失真的模型。

### 2.1 能力的真相源：Team 的 catalog → 网关的路由表

**问题**：`infra` 原来按 catalog 里每条记录的 `transport: http` 判断"这个能力需要一个 infra 对象"。
Team 不再声明 transport。

**决定**：真相源换成 `external/gateway/agentgateway/config.yaml` 的**路由表**。

理由是 ADR 0118 之后的事实：**所有可集中连接器经同一个网关出去**。所以"哪些能力有常驻端点"
这件事，最准确的记录就是网关自己的 target 表 —— 它不是某人手抄的一份自述，它是**真的在路由**。

投影规则不变，只换输入：

```
gateway target 的 mcp.host  ──_resolve_backing()──▶  infra://<component>
  主机名命中组件名                → 落到该组件
  ${} / 100.x / 172.18.x + 端口   → 按 _BRIDGE_BY_PORT 落到 socat 桥
  公网 SaaS 后缀                  → 正确地不落（我们不拥有它的期望态）
  其余                            → findings：一条路由指向没人承载的主机
```

四个现有 target 的解析（已实跑）：

| target | host | 解析 |
|---|---|---|
| `context7` | `mcp.context7.com` | external，正确不落 |
| `playwright` | `playwright-mcp:8931` | `infra://playwright-mcp` ✓ |
| `idea-factory-top3` | `172.18.0.1:8100` | 端口表 → `infra://l3-bridge-top3` ✓ |
| `github-mcp` | `github-mcp:9000` | **落不到任何对象 → 新 finding** |

这个改动的价值不在于"补上一个坏掉的读取"，在于它**第一次就抓到一个真缺口**。

**`onboard-http-mcp` 的 produces 随之改**：`where: {transport: http}` 去掉，
判据变成"网关路由表里有这个 target" —— 在表里本身就是"它有常驻端点"的证明。

**exemplars 从 `[playwright, lark]` 收成 `[playwright]`**。
lark 的网关路由在 Team 重构中被删（handoff 待办第 2 条：`info-interaction-officer` 暂时失去外部能力），
所以 lark 现在**确实不是**一个已完成实例。让它留在 exemplars 里会让差集恒为空这条纪律继续假绿。

### 2.2 `Hand` 撞词：本轮登记，不改

Team 与 Infra 现在都有 `Hand`，指的不是一个东西：

| | Team 的 `Hand` | Infra 的 `Hand` |
|---|---|---|
| 是什么 | 运行时类型（claude-code / codex / hermes） | 某 Engine 在某 Machine 上的**席位** |
| 声明处 | `oc_app/domains/team/hands.py` | `infra/core/hands.yaml` |
| 基数 | 3 | 5 |

`infra/api.py:122` 拿 Team 的 Hand 名去校验 `hands.yaml` 的 `engine` 字段，代码里管前者叫 `engines`。
Team handoff 刚立下"一个词两边同义，不换词"的纪律，这里正好是反例。

**本轮不改。** 理由是可测量的：`hand://` 这个 scheme 在仓内有 **159 处**引用，
横跨 activity 的 `agent_node.hand_ref`、workitem 的 `execution_policy`、
`distribution/targets/<hand>.yaml`、cockpit、runner、e2e 报告与 ADR 0096 的核心裁决。
改 scheme 是一次独立的、跨 6 个域的重命名，把它塞进搬迁提交里会让搬迁本身不可回滚。

**登记为未决项**（§7），并在本轮做一件不花钱的事：在两边的声明处各写一行交叉引用，
让下一个读到这两个 `Hand` 的人立刻知道它们不是一个东西。

### 2.3 `notifications/lark.py` 不属于 infra

98 行飞书发送适配器，和"系统跑在什么之上"没有任何关系。它在 `infra/` 下的唯一原因是
ADR 0058 解散根目录 `scripts/` 时它被扫了进来。消费者三个：`doctor.py`、
`learning_heartbeat.sh`、`tools/script/idea_top3_to_lark.py` —— 全是 ops/工具脚本。

**决定**：搬到 `tools/notify/lark.py`。目录深度不变（仓根往下两层），
文件里那段 `dirname × 3 → repo` 的推导不用改。

---

## 3. 目标形状

```
oc_app/domains/infra/                       声明 · 模型 · 读取 · 校验 · 投影
├── __init__.py                             InfraRole
├── README.md                               ★ 全景生成物落点（gen_system_view 写这里）
├── controllers/role.py                     query 工具（不变）
├── models/repository.py                    Protocol（补全新方法）
├── use_cases/query.py                      （不变）
├── infrastructure/
│   ├── declarations.py                     ★ 唯一实现，吸收 infra/api.py 全部逻辑
│   └── declaration_data/core/
│       ├── machines.yaml      + machines.schema.json
│       ├── hands.yaml         + hands.schema.json
│       ├── components.yaml    + components.schema.json
│       ├── expectations.yaml  + expectations.schema.json
│       └── procedures.yaml    + procedures.schema.json
└── assets/
    ├── README.md                           这个目录里有什么、怎么跑
    ├── infra-ops/{validate,selftest_edges,selftest_expectations,selftest_procedures}.py
    └── views/gen_system_view.py

infra/                                      交付与运维执行面
├── README.md                               ★ 重写：只讲 build/compose/deploy/probe
├── build/  compose/  deploy/               不动
└── governance/
    ├── doctor.py                           改 import 指向 oc_app；吸收 evaluate 的红绿例
    ├── infra_view.py                       从 views/ 挪来（它读 doctor 的 .state，跟 doctor 走）
    └── learning_heartbeat.sh               不动（§7 未决）

tools/notify/lark.py                        从 infra/notifications/ 挪来
```

**删除**：`infra/api.py` · `infra/core/` · `infra/infra-ops/` · `infra/views/` ·
`infra/notifications/` · `infra/__init__.py` · 根上 11 个空壳目录。

### 3.1 依赖方向

搬迁后是**严格单向**的：

```
infra/governance/doctor.py  ──import──▶  oc_app.domains.infra.infrastructure
```

oc_app 里不再有任何一处 `import infra`。今天是反的：`infra/api.py:16` 已经在
`from oc_app.domains.team.hands import HANDS` —— 旧层依赖新层，这本身就是搬迁没做完的症状。

有一处交叉依赖必须先拆：`selftest_expectations.py:89` 里 `from infra.governance import doctor`，
用来测 `doctor.evaluate()` 的红绿聚合。那 5 条断言测的是 doctor 的行为，不是声明模型的行为，
**归 `doctor.py --selftest`**。拆掉它，依赖图就干净了。

---

## 4. 纪律

1. **一步一提交，每步自己能验、能单独 revert。** 搬迁与改模型不进同一个提交。
2. **删除前先证明无人引用。** 每次删除跑一次全仓 grep，结果贴进提交信息。
3. **搬迁提交必须是纯搬迁。** 逻辑改动（§2.1 的建模、§1.4 的修指针）在搬之前各自成提交，
   这样"搬坏了"和"改坏了"永远可以分开二分。
4. **不新增写口。** ADR 0104 仍然有效。
5. **jsonschema 那半靠 CI。** 本机无 pip 也无 jsonschema，
   `validate.py` / `doctor --selftest` / `gen_system_view --check` 三条只能在 CI 上验。
   实施报告里必须把"本机验过的"与"只在 CI 验的"分开写，不许含糊成"全绿"。

---

## 5. 步骤

每步给：动什么 · 终态 · 怎么验。

### S0 · 把闸门先接上（不改任何逻辑）

`infra-validate.yml` 的 paths 里已经写了 `oc_app/domains/infra/**`，补上真跑它的两条：

```yaml
- run: python3 oc_app/tests/check_infra_domain.py
- run: python3 oc_app/tests/check_architecture_infra_differential.py
```

并把 `graph_findings()` 接进 `validate.py`（今天它只调 `validation_errors`，
所以 §1.4 那四条谁都看不见）。

**终态**：CI 此刻应当**变红**，红在 §1.1 和 §1.4 上。
**这一步的验收就是它红了** —— 一道抓不到已知缺陷的闸不是闸。

### S1 · 修 P0（纯修复，不搬不改模型）

- `declarations.py` 的 catalog 读取按 `api.py:492` 的处置对齐（无显式路径就返回空）
- `selftest_edges.py:71` 的 `api.TEAM_CATALOG`（该符号已随 catalog 移除）

**终态**：S0 加的两条测试转绿；`selftest_edges.py` 能跑完。
**验**：`check_architecture_infra_differential.py` + 三个 selftest 本机跑。

### S2 · 重建能力模型（§2.1）

在 `infra/api.py` 上做（此时它还是唯一实现）：`_catalog_http_leaves` → 读网关路由表；
`catalog_path` 参数改名 `gateway_config_path`；`procedures.yaml` 的 capability produces
与 exemplars 按 §2.1 改。

**终态**：`selftest_procedures.py` 11 过 · **0 败**；`graph_findings()` 多出 github-mcp 那条。
**验**：三个 selftest + `graph_findings()` 输出逐条核对。

### S3 · 修悬空指针（§1.4）

`usage-sweep.declared_in` → `oc_app/domains/team/assets/governance/usage/sweep.py`；
`ticnote-recorder.declared_in` → ticnote 技能正文在 Team 重构后的实际落点（要先查，查不到就据实改成 runbook 指针）。

两条 critical 无断言（`hermes-native-cron` / `memory-space`）**不在本轮处置** ——
补断言是产品判断（这两个东西怎么算"还好着"），登记进 §7。

**终态**：`graph_findings()` 只剩 critical 无断言那两条 + github-mcp 那条。

### S4 · 搬声明数据

`infra/core/*` → `oc_app/domains/infra/infrastructure/declaration_data/core/`（`git mv`，零内容改动）。
`api.py` 的 `CORE` 常量与 `declarations.py` 的 `_CORE` 同步指过去。

**终态**：两份实现读同一份数据；所有 selftest 与差分测试仍绿。

### S5 · 合并两份实现

`api.py` 的全部逻辑吸收进 `declarations.py`，`models/repository.py` 的 Protocol 补全
（`resources` · `expectations_by_target` · `render_probe` · `resolve` · `machines/hands/components` ·
`validation_errors`）。`infra/api.py` 删除。

**这是全程风险最高的一步。** 保护措施：先写一个临时差分脚本，对
`edges/expectations/findings/procedures/procedure_diff/resources` 六个面
逐字节比对两份实现的输出，绿了再删 `api.py`，差分脚本随删除一起走。

**终态**：全仓只有一份 infra 投影实现，`grep -r "from infra import api"` 为空。

### S6 · 搬 ops 与 views，拆 selftest 的交叉依赖

`infra-ops/*` → `assets/infra-ops/`；`views/gen_system_view.py` → `assets/views/`
（输出落点改成 `oc_app/domains/infra/README.md`）；`views/infra_view.py` → `infra/governance/`；
`selftest_expectations.py` 的 ④ 段并进 `doctor.py --selftest`。
`infra-validate.yml` 的三条命令改路径。

**终态**：`infra/` 下只剩 `build/ compose/ deploy/ governance/ README.md`；
`grep -rn "^from infra\|^import infra" oc_app/` 为空。

### S7 · 收尾

- `lark.py` → `tools/notify/`，改三个调用点
- `infra/README.md` 重写；`oc_app/domains/infra/assets/README.md` 新建
- `docs/design/6-infra/infra.md` 校准：组件数 43→41、`infra/model.py` 这个不存在的锚点、
  所有 `infra/core/*` 路径、`last_reconciled`
- 删根上 11 个空壳目录（`activity/ agent-profile/ architecture/ brain-mcp/ context/ desk/
  domain/ notebook/ workflows/` 只剩 `__pycache__`；`goal/ project/` 只剩 `*.yaml.lock`）
- §2.2 的两行交叉引用

**终态**：`docs/design/6-infra/infra.md` 每个代码锚点都存在。

---

## 6. 删除面

搬迁成功后消失的东西：

| 删什么 | 为什么 |
|---|---|
| `infra/api.py` 661 行 | fork 的一半，逻辑并入 `declarations.py` |
| `infra/__init__.py` · `infra/notifications/__init__.py` · `infra/views/__init__.py` | `infra` 不再是 Python 包 |
| 根上 11 个空壳目录 | 前几轮迁移的残留；未跟踪，但 `domain/` `activity/` `context/` 会作为 namespace package 参与解析，是实打实的 import 遮蔽风险 |
| `selftest_expectations.py` 的 ④ 段 | 它测的是 doctor，不是声明模型 |

---

## 7. 未决项（不在本轮处置，交创始人或下一轮）

1. **`infra://model-provider-quota`**：`declared_in: —`、`recovery: TODO(创始人补充)`、
   `doctor: declared`。一条什么都不声明、什么都不检、恢复步骤是待办的记录。
   它不满足 `components.yaml` 自己写的入选判据。**补实，还是删掉？**
2. **两个 critical 没有断言**：`hermes-native-cron` 与 `memory-space`。
   "它们怎么算还好着"是产品判断，不是搬迁能顺手决定的。
3. **`Hand` 撞词**（§2.2）：改 infra 侧为 `Seat`，还是改 Team 侧为 `Runtime`？
   159 处引用，需要独立一轮。
4. **`github-mcp` 无人承载**（§2.1）：4 条网关路由指向它，仓内没有服务声明。
   是漏了 compose 服务，还是它跑在别处而 infra 该给它一条 remote-node 组件声明？
5. **`learning_heartbeat.sh` 的归属**：它不属于 infra（它看的是备份、reflux、reflect 账本），
   属于 7-selfcheck。但它有活的宿主 crontab 注册，且 ADR 0056 明确它**刻意在 OC 调度体系之外**。
   本轮不动。
6. **`infra_view.py` 的去留**：它现在没有任何程序消费者（老的 `dumper/adapters/infra.py`
   已随迁移消失，cockpit 后端不读 `infra/.state/health.json`），只剩 CLI 人读。
   本轮跟 doctor 走，下一轮该判它是留是删。

---

## 8. 验收

```bash
# 声明模型（本机可验，无需 jsonschema）
python3 oc_app/domains/infra/assets/infra-ops/selftest_edges.py
python3 oc_app/domains/infra/assets/infra-ops/selftest_expectations.py
python3 oc_app/domains/infra/assets/infra-ops/selftest_procedures.py     # 必须 0 败
PYTHONPATH=<contexture>:. python3 oc_app/tests/check_architecture_infra_differential.py

# 需要 jsonschema（CI）
python3 oc_app/domains/infra/assets/infra-ops/validate.py
python3 oc_app/domains/infra/assets/views/gen_system_view.py --check
python3 infra/governance/doctor.py --selftest

# 需要 mcp（CI）
python3 oc_app/tests/check_infra_domain.py

# 结构不变量
! grep -rn "^from infra\|^import infra\|from infra import" oc_app/ tools/ --include='*.py'
! test -e infra/api.py && ! test -d infra/core
python3 tools/migration/check_oc_app_layers.py     # infra 应为 0 条
```

四条硬不变量：

1. 全仓只有**一份** infra 投影实现。
2. `oc_app` 不 import `infra`；`infra/governance/` 单向 import `oc_app`。
3. `selftest_procedures.py` **0 败** —— 每个 exemplar 满足它自己的规程。
4. `docs/design/6-infra/infra.md` 的每个代码锚点都存在。
