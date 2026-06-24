---
doc: design
title: "资源 kind 收敛执行落地 — 删 toolset · OC 系统能力=mcp+tags:system · 拆卡是实例级(per-file)"
adrs: ["0047", "0048", "0036", "0034"]
last_reconciled: "2026-06-25"
---

# 资源 kind 收敛执行落地

> 落地 [`resource-model.md §10`](resource-model.md) 的收敛:`RESOURCE_KINDS` 收到 `skill/mcp/cc-plugin`;删 `toolset`(引擎原生默认全开);OC 自建系统 mcp 打 `tags:[system]`;拆卡确认为实例级能力(profile 零配置)。`cli` 已于 2026-06-24 删(`46019af`)。
> 基线:master `dc03606`(已对齐另一 session 的 core 重构 `2445a3c`/`db228a2`/`07a6f0d` + 入站路由 `6a7de3a`)。
> **基线变更注(2026-06-25 二次对齐)**:core 重构把 ① kind 值域内联 enum 从 `resources.schema.json` 搬到 `core/labels.yaml`(`closed` 枚举);② 用「声明即绑」替代 per-resource `substrate:true` flag(但 `SUBSTRATE_KINDS={"toolset"}` 的 **kind 级**豁免仍在,代码注释已预告「待移出」)。故本计划"删什么"不变,**"在哪删"** 见 §2 第 5/5b/6 行已修正。ADR 0043(入站能力网格)与本收敛**无冲突且互证**(选 profile=选能力集;LIVE 实证拆卡=系统级 decompose)。

## 0. 一句话目标
删掉 `toolset` 这个资源 kind 与全部 roster 绑定 → 引擎工具回归各引擎默认(Hermes 规则#3 全开 / CC `tools:` 白名单);`disabled_toolsets` 保留作减法。**拆卡不受影响**(实例级 `auto_decompose`+aux 模型,见 §4)。

## 1. ⚠️ 致命前提:空 toolsets 必须**省略 key**,不能写 `[]`

`get_tool_definitions`:`enabled_toolsets=None`(key 缺)→ 规则#3 全开;`enabled_toolsets=[]`(空列表)→ 规则#1「只给列的」= **零工具**。
- `gen-profiles.py:111` 现在**无条件**写 `"toolsets": res["toolset"]`。删绑定后 `res["toolset"]==[]` → 会写 `toolsets: []` → **profile 啥工具都没有 = 全崩**。
- **改法:`res["toolset"]` 非空才写 `toolsets:` key;空则省略。** 这是本次最关键的一行改动。

## 2. per-file 改动

| # | 文件 | 改动 |
|---|---|---|
| 1 | `team/core/resources.yaml` | 删 8 条 `kind: toolset` 资源条目(browser/code_execution/file/hermes-cli/kanban/memory/terminal/web) |
| 2 | `team/core/roster.yaml` | 删全部 ~91 行 `bind: {toolset: X}`(**含 cto 的 kanban**——拆卡不靠它,见 §4)。`disabled_toolsets:` 行**全保留**(引擎原生名 passthrough) |
| 3 | `team/materialize/resolve/roster_resolver.py` | `RESOURCE_KINDS` 去掉 `"toolset"` → `("skill","mcp","cc-plugin")`;`role_view` 的 `"toolsets": res["toolset"]` 改为安全取(无 toolset kind 后恒空)→ 保留字段返回 `[]` 即可(下游靠 §1 的省略逻辑) |
| 4 | `team/materialize/render/hermes/gen-profiles.py` | **§1 改动**:`toolsets` 非空才写进 `config.overrides`;`resources.json` 的 `toolsets` 可留 `[]`。`disabled_toolsets`/`mcp_servers`/`kanban.routing_scope` 不变 |
| 5 | `team/core/labels.yaml`(★改点搬家) | **kind 值域已于 core 重构(`db228a2`)从 schema 内联 enum 搬到这里**:`dimensions.kind.values: [skill, mcp, cc-plugin, toolset]`(`closed: true`)去掉 `toolset` → `[skill, mcp, cc-plugin]`;附带改 `kind:` 上方注释里 toolset 措辞 |
| 5b | `team/core/resources.schema.json` | **enum 已不在此**(现 `kind: {type: string}`,值域靠 labels.yaml + validate);仅更新 `description` 串(删「toolset=引擎原生底座」一句) |
| 6 | `team/materialize/check/validate_roster.py` | `SUBSTRATE_KINDS = {"toolset"}`(:165)→ `set()`(toolset 删后无 kind 级豁免;"声明即绑"下所有 citizen 必绑,--regen 抓孤儿);改 :164 注释「toolset...待 §8 移出」措辞 |
| 7 | `team/core/resources.yaml` | OC 自建系统 mcp 的 `labels.tags` **追加** `system`(结构已存在,非新建):**team-ops** `[team-ops] → [team-ops, system]`、**oc-workflows** `[workflow-orchestration] → [workflow-orchestration, system]`(外部 lark/notion/playwright/a-browser/a-cu/a-win 不加) |
| 8 | CC 侧 | **零改**(tool-policy → `tools:` 白名单,本就不读 toolset 资源) |

> 注:`disabled_toolsets` 引用的名字(kanban/terminal/file/...)是 **Hermes 原生 toolset 名**,删 OC 的 `toolset` 资源 kind **不影响**它们(它们是 profile config 的 passthrough 字段,不是 OC 资源引用)。

## 3. 执行步骤(单波,内部有序;每步跑 CI)

1. **改 gen-profiles(§1 省略空 toolsets)** —— 先改它,后面删绑定才不会产出 `toolsets: []`。
2. 删 resources.yaml 的 8 条 toolset 条目 + 给 team-ops/oc-workflows 加 `tags:[system]`。
3. 删 roster 全部 `bind:{toolset}`(保留 disabled_toolsets)。
4. resolver `RESOURCE_KINDS` 去 toolset;**`labels.yaml` kind 值域去 toolset**(★非 schema.json,enum 已搬家);schema.json 仅改 description;validate `SUBSTRATE_KINDS` → `set()`;prose 同步去豁免措辞(`team-builder.md:20`「标 substrate:true / cli/toolset 自动豁免」+ `checkup.py:64` 注释)。
5. `python3 .../check/validate_roster.py --regen` + `roster_resolver --selftest` + `manifest --selftest` + `gen-gateway-config --selftest` + `gen-team.sh`。
6. **关键人工核验**:抽查生成的 `hermes-home/profiles/<role>/config.overrides.yaml` —— 执行角色**无 `toolsets:` key**(=默认全开);有 `disabled_toolsets:` 的角色保留;**没有任何 `toolsets: []`**。
7. brain-mcp selftest 全套 + e2e dry(team-mgmt/learn 等)。
8. 容器 `install-team.sh` 重物化 + 抽查容器内 `config.yaml` 同上。

## 4. 为什么删 toolset(含 kanban)不影响拆卡 + 不破角色(必读)

### 拆卡是实例级,不在 profile（resource-model §10.5）
- 拆卡 = dispatcher `auto_decompose`(config.yaml `auto_decompose: true` + `auxiliary.kanban_decomposer` 模型,**已配**)读 roster 描述、aux 模型扇出子卡。**不经 profile toolsets。**
- worker 领卡:`HERMES_KANBAN_TASK` 自动给 kanban 工具(complete/heartbeat/递归子拆 create)。
- 顶层拆卡:座舱 `team_commit`(brain-mcp 单写者,`PERSONA.is_orchestrator()` persona 闸)。
- → **cto 删了 `{toolset: kanban}` 照样派卡**(两路都不读它);`kanban-orchestrator` skill 是 OC 路由 sugar,保留(不动)。

### 默认全开为何不破角色
- **hand:claude-code 角色(绝大多数)**:执行经 CC bridge(人驱动 CC),受 `tool-policy.yaml` → subagent `tools:` 白名单管;**Hermes profile 的 toolsets 对它们基本是 moot**。删了零影响。
- **hand:hermes 角色**(cto/team-consult/team-discuss):
  - team-consult/team-discuss 已有 `disabled_toolsets:[kanban,terminal,file,code_execution,web,browser]` → 默认全开减这些 = 仍只读咨询面,**保持收窄**。
  - cto:默认全开减 `[terminal,file,code_execution,web,browser]`;kanban 不在默认全开里(opt-in),但 cto 拆卡走 team_commit/worker-env,**不需要 native kanban**。
- 净:执行角色拿到的原生工具**可能比之前多一点**(创始人已认可"profile 默认全开 OK";真限制靠 7 硬门 + CC permission + `disabled_toolsets`)。

## 5. 验收门(套现有 CI)
```bash
python3 team/materialize/resolve/roster_resolver.py --selftest
python3 team/materialize/assemble/manifest.py        --selftest
python3 team/materialize/render/projector.py         --selftest
python3 team/materialize/check/validate_roster.py    --regen
python3 external/gateway/agentgateway/gen-gateway-config.py --selftest
bash    team/materialize/views/gen-team.sh            # regen + 抽查 .gen 无意外漂移
for f in brain-mcp/selftest*.py; do python3 "$f"; done
# 人工:grep -L "toolsets:" hermes-home/profiles/*/config.overrides.yaml(执行角色应无该 key);
#       grep -rn "toolsets: \[\]" hermes-home/profiles/(应为空 = 无空列表陷阱)
```

## 6. 不变式 / 红线
- **空 toolsets 必须省略 key,绝不写 `[]`**(§1;否则 profile 零工具)。
- `disabled_toolsets` 保留(引擎原生减法旋钮);其引用名是 Hermes 原生 toolset 名,与 OC kind 无关。
- 拆卡开关在实例 `config.yaml`(`auto_decompose` + `auxiliary.kanban_decomposer`),**不在 profile**;本次不动。
- `kanban-orchestrator` skill / `is_orchestrator` 保留(OC 路由 sugar),与拆卡解耦。
- CC 侧零改(tool-policy 管 `tools:` 白名单)。
- `RESOURCE_KINDS` 终态 = `skill / mcp / cc-plugin`;OC 系统能力 = mcp + `tags:[system]`;workflow 非 kind;cli/toolset 已移出。

## 关联
- [`resource-model.md §10`](resource-model.md)(收敛设计 + 拆卡是实例级的认知纠偏)· ADR 0047/0048。
- 代码锚点:`vendor/hermes-agent/model_tools.py:347-373`(toolset 解析三规则)· `hermes_cli/kanban_decompose.py`(拆卡=系统函数)· `hermes-home/config.yaml`(`auto_decompose`/`auxiliary.kanban_decomposer`)。
