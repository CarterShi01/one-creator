---
id: "0036"
title: "team 底座对称 + 两线汇流 Manifest IR + ruler 前置/projector 兜底(team 编译器三段式)"
status: accepted
date: 2026-06-21
deciders: [founder, architect]
tags: [team, substrate, resources-registry, label-selector, manifest-ir, projector, ruler, compiler, glue-only, base-symmetry]
decision: "把 team 重构成编译器三段式:① 底座(声明真相源)对称 —— 新建 team/core/resources.yaml 统一资源注册表(合并 tools.yaml+capability-descriptions.yaml+bridge/plugins.yaml),每条资源带 labels,与 profile 共用同一套 selector(substrate.select_resources / resources_in_scope),binding 的 give 支持 {select:<资源selector>} 对称绑定;② IR(中间表示)—— 新建 team/scripts/manifest.py,manifest_for_profile / manifest_for_scope 两条线产同一个 Manifest(target/identity/enforcement/resources),平台无关、确定性、可对拍;③ 后端(投影)—— capability_projector.py → projector.py,唯一入口 project(manifest,engine) 按 hands.yaml projection.projector 分流:ruler(L2 equip/scope 线,真投 rules+mcp+本地skill)前置、self 兜底(profile/worker 线仍 gen-profiles/cc-apply),缺 ruler→guard 降级。装 @intellectronica/ruler 并把 CC 的 projector 从 self flip 到 ruler。治理(checkup.resource_health)与校验(validate_roster 资源不变式)同样把对象从 profile 扩到 resource(底座对称)。"
why: "四轮设计追问收敛出的结构债:(a) 资源(skill/mcp/plugin)能独立于 profile 安装分发、且真实使用里大多不派卡 —— 但 v2 只有节点(profile)侧 selector,资源没有等同的 label 管控,profile 被当成唯一 L1↔L2 抽象;(b) tools/capability-descriptions/plugins 三张表分裂、gen-profiles 与 capability_projector 两个 manifest 生产者、gen-profiles/cc-apply/capability_projector 三套物化器,没有单一 IR 与单一投影入口;(c) ruler 自 2026-06-18 引入起就是 DRAFT、从未真 apply,'A 投影引擎=ruler'的原始设计(capability-projection-plan)在 v2 被降格成未装的可选后端。对称化(资源也带 label+selector)+ Manifest IR(把'选谁'与'怎么落地'切开)+ projector 单入口(ruler 前置/self 兜底)三刀,既补齐 equip 线(profile-independent 的咨询+分发)、又让 ruler 真正当跨平台投影后端、还保住 worker 失明(resources.yaml 结构上不含 brain-mcp 板/特权工具 → equip/ruler 投不出板权限;worker 收窄面仍归 cc-apply 的 self)。glue-only:不自造投影器,projector 留 self 直连兜底,ruler 缺则 guard 降级不静默失败。"
design_refs: ["team-meta-model", "platform-projection"]
superseded_by: null
depends_on: ["0034"]
related_to: ["0007", "0011", "0013", "0016", "0024", "0029", "0035"]
---

# 0036. team 底座对称 + 两线汇流 Manifest IR + ruler 前置/projector 兜底

> **一句话(Y-statement)**:在"资源能脱离 profile 分发、真实使用多不派卡,但 v2 只有节点侧 selector、三表分裂、两个 manifest 生产者、三套物化器、ruler 名存实亡"的 context 下,面对"profile 被当唯一 L1↔L2 抽象、equip 线缺位、跨平台投影没通"的题,我们决定**把 team 做成编译器三段式:底座对称(resource 也带 label+同一 selector)→ Manifest IR(两线汇流)→ projector 单入口(ruler 前置/self 兜底)**,放弃"资源无独立管控 / 多真相源 / 多物化器 / ruler 当 DRAFT 摆设"的旧形态,以达成**资源第一公民且可被 label 选中 · 一个 IR 一个投影入口 · ruler 真当跨平台后端 · 失明结构性保住 · glue-only 不锁死**,接受**一次跨 substrate/IR/projector/治理/校验/e2e 的收口成本 + ruler 这个外部依赖**。

## 三段式(编译器架构)

```
L1 底座/前端   roster.yaml(profiles) + resources.yaml(资源,带 labels)
               substrate(roster_resolver):一套 selector 对【role 与 resource 同形 ctx】求值
                    │ 纯函数,无 IO 无平台。select_resources / resources_in_scope / give:{select} 对称绑定
                    ▼
L2 IR(keystone) manifest.py:manifest_for_profile / manifest_for_scope → 同一 Manifest
                    │ 平台无关、确定性、可对拍(manifest.schema.json)。两条线在此汇流
                    ▼
L3 后端/投影    projector.py:project(manifest, engine) 按 hands.yaml projection.projector 分流
                    ├─ ruler(L2 equip/scope 线):emit 真 .ruler/(AGENTS.md+ruler.toml+skills)→ ruler apply --agents
                    └─ self(Hermes profile / CC worker 线):gen-profiles / cc-apply;ruler 缺→guard 降级
```

**两条使用线,都属 team,都读同一底座、汇流同一 IR、共用 projector**:
- **profile 线**(看板/work):dispatcher 拆卡 → manifest_for_profile → self(gen-profiles 出 Hermes 分发;cc-apply 出收窄 worker subagent)。带 identity(SOUL/A2A Card/路由串)+ enforcement(disabled/routing_scope)。
- **equip 线**(咨询/装备,profile-independent):`/team equip` → manifest_for_scope → ruler(投 rules+mcp+本地skill 到项目原生位)。无 identity。

## 底座对称(关键决策)

资源从"被节点 selector 选中而获得的字面物"升为**带 labels 的第一公民**:同 `hand/project` 硬轴 + 开放标签,**同一 `parse_selector/selector_match`** 可选中(`select_resources` 与 `roles_matching` 完全对称,`~` 子树也跑在资源上)。binding 的 `give` 既可写字面 ref,也可写 `{select:<资源selector>}`(profile-selector → resource-selector 的对称边),**gen 期展开**成字面 refs(运行期不见、投影维度不增)。治理(checkup.resource_health:孤儿/缺描述/重复/膨胀)与校验(validate_roster:名字唯一 + give-select 可解析)同样作用于资源 = "每一级等同管控"。

> 不做"资源侧第二套 selector 引擎":对称靠**同一引擎 + 资源也当带 labels 的实体**达成,不是再造一套。逃生舱 `equip --any "<资源selector>"` 从全注册表选(绕 roster,强制写理由),curated-默认 + 例外-显式。

## ruler 前置 / projector 兜底(投影后端)

`ruler`(@intellectronica/ruler,subagents+skills+mcp 三合一,30+ 平台)= **equip/scope 线的通用扇出后端**。emit_ruler 把 Manifest 渲染成真 `.ruler/`(AGENTS.md 规则 + ruler.toml `[mcp_servers]` + `skills/<n>/SKILL.md` 本地 skill),`ruler apply --agents <id> --skills` 投到项目原生位(CLAUDE.md/.mcp.json/.claude/skills)。**CC 的 projector 从 self flip 到 ruler**(equip 线);**worker/profile 线仍 self**(cc-apply 出收窄 subagent —— ruler 的 subagents 实验性且 worker 失明面是 delicate 的,留正确接缝)。ruler 投不了的(plugin 装 / 权限收窄 / hook)= `self_supplement`(bridge/<adapter>/apply.sh)。缺 ruler → guard 降级(.ruler 草案 + 提示,exit 2,不静默失败)。

## 失明结构不变式(ADR 0011 延续)

equip/ruler 线只能投 `resources.yaml` 里的资源,而注册表**结构上不含任何 brain-mcp 板/特权工具**(team_*/plan_commit/recall_board/board)→ ruler 投不出板权限。worker 的失明收窄面仍归 cc-apply(self,profile/worker 线一行不动,gen-profiles 产物逐字节一致)。projector.selftest 把这条钉成 CI 不变式。

## 取舍 / 后续
- **保住已有功能**:resolve_resources(literal give)输出不变;tools_view/skill_descriptions/plugin_* 逐字段重现 legacy 3 文件(删表零行为变);gen-profiles `.gen/profiles` 逐字节一致;selftest_team 24/24;e2e 装备面 EQ01-18 全过 + 全量 75/0/18(0 fail)。
- **外部依赖**:ruler 真 apply(已 conformance 实测到达);真 Codex 接入(登录态/跨机)仍待。
- **真相源**:resources.yaml(资源)· roster.yaml(角色)· manifest.py(IR)· projector.py(后端)· hands.yaml projection(每引擎落点+后端)。
