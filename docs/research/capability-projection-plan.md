> ⚠️ **历史调研档(去锚定,无权威)。** 一次性调研/落地记录/被取代的旧设计;系统现状以 docs/design/ 为准。

# 能力投影层 — 实施方案(capability-projection)

> **✅ 已落地并归档(2026-06-21,ADR 0036)。** 本文是当时的前瞻路线图;现状真相已沉淀:底座对称 + Manifest IR + projector 三段式见 ADR 0036 与 [`docs/design/team-meta-model.md`](design/team-meta-model.md) §8 / [`docs/design/platform-projection.md`](design/platform-projection.md);ruler 已真接(equip 线 emit 真 `.ruler/` + `ruler apply`,conformance 实测到达)。原文下方保留作决策史。
>
> **性质(原文)**:前瞻实施路线图(不是 design 现状,不是 ADR)。落地后:现状沉淀进 `docs/design/`、决策落 ADR(0024 修订)、本文归档。
> **目标**:把 OC 的 team 从"看板/profile 驱动"扩成**给所有 L2 通用平台集中管理 profile + skill + tool 的能力层**——即使不开看板、不链 profile,也能按 scope 把 skill/tool 投影到任意执行手。
> last_reconciled: 2026-06-18

## 0. 一页结论

- **本质**:skill/tool 升为 **1.5 公民**(被 team-ops 治理 + 有独立 scope,但不进路由/拆卡)。rule 与 skill 是"知识装备" family 的两种投影形态(`kind: rule|skill`);mcp 是"工具" family(wired)。profile 仍是 1 公民(看板拆卡的确定 bundle)。
- **架构(已定)**:**A 投影(声明一处→各平台原生)永远要 + 可选 B 网关(MCP 运行时聚合,scoped 视图)**。
- **选型(已调研三轮)**:
  - **A 投影引擎 = `intellectronica/ruler`**(2762★ MIT,CLI 可脚本,subagents+skills+mcp 三合一,30+ 平台含 Antigravity)。OC 不自造投影器,只写"registry(+scope)→ 生成 ruler 配置 → 调 ruler"薄 glue。
  - **B 网关(可选)= `1MCP`(CC+Codex 双验证)或 `mcphub`(groups=scoped 视图)**。
  - **skill 安装(备选/补充)= `vercel-labs/skills`**(`npx skills --agent`,22.8k★,⚠️license 待核)。
  - **标准锚点**:rules→AGENTS.md(CLAUDE.md for CC)· skills→SKILL.md(agentskills.io)· tools→MCP。
  - **管理/治理无开源** → **OC team-ops 扩域自己做**(差异化)。
- **命令**:新增 **`/equip`**(装备面,与 /team 控制面正交);自动推荐走 hooks。
- **诚实分界**:OC glue(registry/scope/生成器/advisor/`/equip`/hooks/checkup)**现在可全建可测**;ruler/网关的**真实跨平台 apply 需外部工具安装 + 各平台在场**,本轮**做到"生成 + dry-run + guard 降级",真 apply 留集成验证**。

## 1. 架构回顾(最终形态)

```
OC roster/registry(单一真相源:profile + 能力注册表[rule/skill/tool] + scope)
   │  team-builder/team-ops:增删改 + 分配 scope + 体检 + vet(统一治理三类)
   ├─ profile 路径(确定):看板拆卡 → profile 的 skill/mcp bundle → gen-profiles/install-team(Hermes)+ projector(手)
   └─ skill/tool 路径(1.5 公民,两种投影):
        ① 随 profile 进项目(上一行)
        ② 推荐 JIT(任务初始化/过程中,人工 /equip 或自动 hook)→ projector 装在 L2 手侧,不进 kanban/profile
   projector(bridge,泛化 project.sh):registry(+活动 scope)
        → 生成 .ruler/ 配置 → `ruler apply` 投到各平台原生(rules→AGENTS.md/CLAUDE.md · skills→SKILL.md 目录 · mcp→原生配置 或 指向网关 scoped 端点)
   (可选)B 网关:挂全部 MCP server + 按 scope 出 namespace 视图;projector 投"指向该 scope 视图的端点"
   Hermes 既是脑(L1,路由/编排,不变)又是被投影平台之一;原生学到的 skill 经 reflux 回 registry(不被下行覆盖)
```

## 2. 与现有 team/ 的边界(谁动谁不动)

| 现件 | 处置 |
|---|---|
| `roster.yaml` / `roles/*.md` / `team-ops/` / `eval/` / 看板路由 | **核心不动**(profile 真相源 + 治理机制) |
| `scripts/project.sh` | **缩**:skill/mcp/subagent→各平台 这段交 ruler;OC 特有(commands/hooks/tool-policy/prune)留 |
| `tools.yaml` + `skills/` | **升**:成带 scope 的能力注册表 + ruler 配置生成源 |
| `bridge/` | **泛化**:从只-CC → 多平台投影层;`bridge/cc/` 工作模式留;新增 projector + ruler 接入 |
| `scripts/advisor.py` | **扩**:增"为任务推荐 skill/tool 子集 + 出装机指令"出口 |
| `team-ops/checkup.py` + `STEWARDSHIP.md` | **扩域**:治理对象从 profile → +skill/tool(重叠/孤儿/scope 膨胀/别铺平/vet) |

## 3. 1.5 公民的数据模型(Phase A 落地)

能力注册表条目(在 `tools.yaml` 扩 + `skills/` 元数据 + 新 `capability-scope.yaml` 或内联):
```yaml
# 知识装备 family
- name: writing-plans
  family: knowledge          # knowledge | tool
  kind: skill                # rule | skill(family=knowledge 时)
  source: self|oss|registry
  scope: { projects: [<slug>...] | "*", roles: [<role>...] | "*" }   # 默认 "*"=全局
  tier: core|optional
# 工具 family
- name: playwright
  family: tool
  protocol: mcp              # mcp | a2a
  endpoint: <tools.yaml 引用>
  scope: { ... }
  expose_via: direct|gateway # gateway=经 B 网关 scoped 视图
```
- **scope** = skill/tool 的独立作用域(与 profile 的 `project:` 平行);projector 按"活动 project ∩ scope"决定投哪些。
- **不铺平**:某 scope 暴露的 tool 数有软上限(team-ops 体检告警)。

## 4. 分阶段(buildable-now 优先;外部依赖后置)

| Phase | 交付 | buildable now? | 测试 |
|---|---|---|---|
| **A 注册表+scope** | 能力注册表 schema + scope 字段 + selftest 校验器 | ✅全 OC glue | selftest_registry |
| **B 投影器** | `registry(+scope)→.ruler/` 生成器 + projector(ruler 在→apply / 不在→dry-run+guard)+ bridge per-engine | ✅生成可测;真 apply 需 ruler | selftest 生成产物对拍 + dry-run |
| **C advisor+/equip** | advisor 推荐出口 + `/equip` 命令(调 advisor→选子集→projector 装) | ✅全 OC glue(装步骤复用 B 的 guard) | selftest advisor 推荐 + /equip dry-run |
| **D 自动 hooks** | `oc-equip-{init,suggest,gap}` hooks(SessionStart/UserPromptSubmit/缺口) | ✅脚本可测(注入建议) | hook 单测(给定 prompt→建议) |
| **E team-ops 扩域** | checkup skill/tool 健康检查 + STEWARDSHIP 扩 | ✅全 OC glue | checkup --no-run 跑出新报告 |
| **/brain 手册** | /equip 进全景图 | ✅ | 渲染检查 |
| **e2e** | 新 case 覆盖 A–E | ✅定义+跑可跑 | e2e harness |

## 5. 前置核实清单(采用外部工具前)

- ☐ `vercel-labs/skills` 真实 license(GitHub 实测无 SPDX,调研说 MIT 不可信)——确认前不硬依赖。
- ☐ `ruler` 对 Antigravity/Cline 覆盖深度 + 是否支持"指向网关端点"的 MCP 投法。
- ☐ 网关(1MCP/mcphub)对 Codex 远程 MCP 实测(文档未列≠不通)。
- ☐ `cc-switch` 仅作人肉 GUI 面板候选(不可脚本、全局无 scope、profile=供应商切换),不进自动链路。

## 6. 不锁死 / glue-only 保障

- ruler/网关都 MCP/AGENTS.md/SKILL.md 标准 + 开源自托管 → 战略不锁死;projector 留**直连降级**(网关挂/ruler 缺→OC 自己投原生配置)。
- 治理(team-ops)是 OC 自留地,不外包。
- registry 是唯一真相源;所有工具都是"被 OC glue 调用的执行手"。
