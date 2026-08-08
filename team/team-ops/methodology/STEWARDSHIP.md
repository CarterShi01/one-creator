# team-ops/STEWARDSHIP.md — 团队治理 playbook(你照着走的纪律)

> **这是操作平面的正脸:每次碰团队(加/改/合角色、定期体检)照着走的流程。**
> 它**不重抄方法论**——每一步要么【复用 harness】的判断、要么用 [`binding.md`](binding.md) 翻成 Hermes、
> 要么调【原生】`checkup.py`。harness 一改进,标着【复用】的步骤自动变好(submodule bump,零成本)。
>
> 三层:底座 = `team/reference/harness`(复用) · 字典 = `binding.md` · 传感器 = `checkup.py`/`routing/`。

---

## 纪律 1 · 加角色

| # | 步骤 | 来源层 |
|---|---|---|
| 1 | **查重叠**:先跑 `checkup.py --routing` 快测;确需稳定混淆证据再跑 `--full-routing`;读相近角色 description | 【原生 checkup】+【复用 harness Phase 3-0 去重逻辑】 |
| 2 | **过 4 轴**:专业性/并行性/上下文/复用性——真该独立,还是并进现有角色? | 【复用】`reference/harness/.../agent-design-patterns.md` 4 轴表(原样) |
| 3 | **写区分度够的 description**:一句话谁做什么 + 边界(`【交付物】/【不做】`),别和邻居含糊 | 【复用】`skill-writing-guide.md`(pushy/具体)·【绑定】对象=roster.description |
| 4 | **选协作模式**:它进哪个拓扑(Pipeline/Producer-Reviewer/…)?定 `spawn` + 在描述里写交接 | 【绑定】[`patterns.md`](patterns.md) |
| 5 | **落 roster + regen**:roster.yaml 加一行 → `python3 team/scripts/gen-profiles.py` | 【原生】 |
| 6 | **验证无新重叠**:`checkup.py --full-routing`,确认没引入新的稳定混淆 | 【原生 checkup】 |
| 7 | **记一句为什么**:append 到本文件末「变更记录」 | 【复用 harness Phase 7 change-log】 |

## 纪律 2 · 改角色(含 sharpen 描述)

| # | 步骤 | 来源层 |
|---|---|---|
| 1 | 改 roster.yaml 的 `description`(或 spawn/skills) | 【原生】 |
| 2 | `gen-profiles.py` regen | 【原生】 |
| 3 | **改完必测**:`checkup.py --full-routing` 比对改前 acc 均值——**别靠感觉**(措辞效应常在噪声内) | 【原生 checkup】·【绑定】with/without 对照 |
| 4 | 若没过噪声(改前改后均值在 ±std 内)→ **这条措辞改无效,回退或转纪律 3 合并** | 【改造:本会话教训】 |
| 5 | 记一句为什么 | 【复用 Phase 7】 |

## 纪律 3 · 合并 / 重切角色 ★(高 ROI,真还债)

> 当 `checkup.py` 报**稳定混淆**(全 N 轮都互混)或**磁铁角色**:这是结构债,**措辞救不了**。

| # | 步骤 | 来源层 |
|---|---|---|
| 1 | `checkup.py --full-routing --repeat 5` 锁定稳定混淆对 / 磁铁(过噪声的真信号) | 【原生 checkup】 |
| 2 | 对每个稳定对,过 **4 轴**重判:它俩**本就该是一个角色**吗?(差别只剩一个域 = 倾向合并) | 【复用 harness 4 轴】 |
| 3 | 合并:删一个角色、把交付物并进保留者的 description;或重切:把边界在描述里写死 | 【原生 roster】·【复用 harness 去重表的"完全包含→复用/部分→一般化"】 |
| 4 | regen + `checkup.py --full-routing --repeat 5`:确认该稳定混淆**消失**(降的是结构混淆,非噪声) | 【原生】 |
| 5 | 大改(删/并角色)→ 记进项目 ADR(`docs/adr`)不只本文件,因为它改团队编制 | 【复用 Phase 7】 |

## 纪律 4 · 定期体检(Phase 0,建议每次大改后 / 月度)

```
python3 team/team-ops/checkup.py                     # 静态审计,零 LLM
python3 team/team-ops/checkup.py --full-routing      # 624 次完整路由评测,按需显式跑
python3 team/team-ops/checkup.py --usage             # 加读 board:真实派工量 + 0 派工角色(零 LLM)
```
读报告:① 审计(空/薄描述)② 资源治理(孤儿/重复)③ **运行用量(per-role 派工量 + 0 派工候选)** ④ 路由健康(acc±std)⑤ **稳定混淆 + 磁铁**。
> 用量(`--usage`)= STEWARDSHIP 的**动态**信号(读 kanban board,零依赖,ecosystem-glue-plan ⑨),补静态"孤儿"缺的运行维度;判退役/合并先看它。
→ 空描述 = 纪律 2 补写;稳定混淆/磁铁 = 纪律 3 合并;能力缺口(没人接某类活)= 纪律 1 加角色。

## 反馈路由表(症状 → 改哪;详见 [`binding.md`](binding.md))

| 症状 | 动作 |
|---|---|
| 稳定互混 / 磁铁 | **纪律 3 合并**(先);sharpen 次选 |
| 空/薄描述 | 纪律 2 补写 |
| 能力缺口 | 纪律 1 加角色 |
| 协作断 | 改 spawn / 描述写交接 |

---

## 变更记录(每次动 roster 记一句:日期 · 改了什么 · 为什么)

| 日期 | 改动 | 为什么 |
|------|------|--------|
| 2026-06-12 | 建 team-ops 治理体系(binding+checkup+本 playbook) | 借 harness 方法论管原生队,复用底座、自建薄操作面 |

---

## skill / mcp / cc-plugin 生命周期(资源 = 带 labels 的 1.5 公民,ADR 0036 底座对称)

资源和 profile 一样进 team-ops 治理,但矮半级(有 labels=scope、被治理,**不进路由/拆卡**)。
真相源:统一能力目录 `capability/core/catalog.yaml`(每条 = 一个 skill/mcp/cc-plugin,带 labels;ADR 0036 合并旧 tools.yaml/capability-descriptions.yaml/plugins.yaml 三表;toolset/cli 已移出=引擎原生工具面/底座二进制,非可分发资源);自写 skill 的 SKILL.md 仍在 `skills/`;**作用域由 labels + roster `bindings:` 的 selector 表达**(capability-scope.yaml 已退役,ADR 0034)。

**加一个 skill/mcp/cc-plugin**:① 定义(mcp 端点·plugin 源 → `capability/core/catalog.yaml` 加一条带 labels;自写 skill → `skills/<name>.md`)
② 分配:per-role 用 roster `bind:`(语法糖 = `select: name==<this>`),组级/共享/项目级用顶层 `bindings:` 的 selector(`give`+`select`,project 维度即作用域)
③ 跑 `python3 team/scripts/validate_roster.py`(资源存在/selector 键/card↔string 同源 一致性)
④ vet 第三方(看源/权限/license;skill 市场无安全保证,自己 curate)。

**分配/调 scope**:改 roster `bindings:` 的 selector(project/label 维度;就近覆盖,越具体越胜);projector 按"活动 project"解析投影(ADR 0036)。
**别铺平**:单 scope 暴露 tool 数有软上限(原 `capability-scope.flat_expose_max`,ADR 0034 迁到 `validate_roster.py` 按 role 算),超了 `checkup` 告警 → 收窄。

**退/合**:`checkup` 报"孤儿 skill(没角色用)"(静态)+ `--usage` 报"0 派工角色"(动态)→ 两信号合看,确认是 equip-only / 新角色未启用 / 该退;重叠的合并定义。
**下线 = disable 或 删(as-code,二选一;无独立 `disabled` 字段,用现成机制)**:
- **软 disable**:角色 → roster 里改 `tier: optional`(不再默认装,`--all` 才装);资源 → 解除其 binding(没角色用 = checkup 报孤儿,留着备用)。runtime 侧也可在 webui 面板 toggle(`skills.disabled`,install-team 不覆盖)。
- **硬删**:删掉 roster 该角色条目(+ `roles/<role>.md`)或 `capability/core/catalog.yaml` 该资源条目 → `git diff` 即下线记录 → **`install-team` 自动 prune**(声明里没有的类目从运行时移除)。
- 合并:把被合角色的 description/skill 并入留存角色,删掉前者,regen + `checkup --repeat` 确认混淆消失。

**体检**:`python3 team/team-ops/checkup.py --no-run --usage`(零 LLM)= 角色审计 + **资源健康(孤儿/重复/膨胀)** + **运行用量(派工量/0 派工候选)**。
