---
doc: design
title: "team 元模型 v2 重构 — 详尽执行计划(保功能契约 + 分阶段细粒度清单)"
adrs: ["0034", "0036"]
last_reconciled: "2026-06-21"
---

# team 元模型 v2 重构 — 执行计划

> **✅ v2(ADR 0034)已落地;其上 ADR 0036 又做了底座对称 + Manifest IR + 统一 projector(见 [`team-meta-model.md`](team-meta-model.md) §8)。** 本文下方若仍提 tools.yaml / capability_projector,是 v2 阶段语境;现状真相 = `resources.yaml` / `manifest.py` / `projector.py`。本执行计划保留作决策史。

> 本文是 ADR 0034 的落地执行清单。**这次重构几乎触及每个自研一级目录**,故拆到足够细,每步带文件 + 验证(selftest/e2e)。
> **第一节是《保功能契约表》——所有后续步骤都对着它走,任何一项悬空即停工。**

## §0 范围与铁律

- **运行时 100% 原生不动**:Hermes(脑/board 单写者/dispatcher/卡树路由)一行不改。所有新机制止于**编译期**(roster → 生成器 → 扁平 profile)。
- **greenfield**:roster v1 整删,不做向后兼容、不留 golden-file 包袱。回归基准 = "对得上规格 + Hermes 能 boot + 路由 eval 达标/冲高 + 保功能契约全绿",**不是**"和旧版字节一致"。
- **glue-only / 不造第二套**:新 selector 模型**合并**既有 `capability_scope.py` / `capability_projector.py` / `capability-scope.yaml`,不新建并行机制。ruler 保留为投影后端。
- **每阶段独立可发布可回滚**;每阶段末跑该阶段的 selftest + 相关 e2e。
- **HITL 门**:涉及 brain-mcp 部署、push、改凭证 = 创始人拍板。

## §1 保功能契约表 ★(第一节 — 一个都不许悬空)

每个历史真功能 → 现状(file:line)→ v2 的新家 → 验证它没丢的 test。

| # | 真功能 | 现状(file:line) | v2 新家 | 验证 test |
|---|---|---|---|---|
| 1🔴 | **reflux/learn_deposit 回流**(记忆护城河,学习只被交互轮喂) | `brain-mcp/learn_api.py:12-25`;`team/scripts/oc-reflux-reflect.py` | worker 能力清单**硬含** `learn_deposit`+`recall_memory`;principal 只审计不缩可达 | 新增 `selftest_capability.py`:任意 worker role 解析出的清单 ⊇ {learn_deposit, recall_memory};e2e reflux 面 |
| 2🔴 | **handoff_roles 生成**(hand≠none→dispatcher 分流桥) | `team/scripts/gen-handoff-roles.py:1-24` | 仍从 roster `labels.hand≠none` 派生;删 spawn 不碰 hand | CI 不变式:handoff_roles == {role\|hand≠none};`selftest` 重跑 |
| 3🔴 | **skills 细粒度裁剪**(按 roster.skills 删类目/子技能) | `team/scripts/install-team.sh:88-112` | selector 驱动:skill 绑定 selector 解析后压平成同样的子集 | golden 对照(仅本项保留旧→新等价断言);`selftest_capability` |
| 4 | **tier 分级部署**(--all 才装 optional) | `install-team.sh:38-40` | `tier` 降标签,provisioning 策略读 `labels.tier`;--all 逻辑保留 | `selftest`:默认装=core 集,--all=全集 |
| 5 | **ambient hooks**(intent→CC event + codex 无 hook 降级) | `team/bridge/hooks.yaml`;`bridge/cc/apply.sh` | 不动(本就是 adapter 模式);按 hand 投影 | `selftest_platform`;e2e session/reflux hook |
| 6 | **CC creds softlink**(共享 .credentials.json) | `install-team.sh:~114-190` | 不动;**别改 profile_root 路径** | install 后 softlink 存在性检查(脚本断言) |
| 7 | **项目级能力 override**(projects/<slug>/ build 时激活) | ADR 0024;`capability-scope.yaml:23-25`(projects 限定) | selector 的 `project` 维度覆盖;编译期按活动 slug 解析 | `selftest_capability`:project-scoped 资源只投该 project |
| 8 | **workflow role 绑定 + 漂移门**(tasks[].role∈roster) | `workflows/scripts/workflow.py`;`.github/workflows/workflow-validate.yml` | greenfield **保 role 名稳定**;改名则同步改 workflows + validate 解析 | `workflow.py validate`(CI);`selftest_workflow` 25/25 |
| 9🔴 | **ADR 0011 失明/计划一致性** | `brain-mcp/persona.py`;`server.py:68-75`;`recall_api.py:62-63` | 失明=worker 能力清单缺 `team_*`/`recall_board(full)`/`plan_commit`;role-in-URL 端点强制 | `selftest_persona`(改名 `selftest_surface`):worker 清单恰好=执行面、无写原语 |
| 10 | **路由 eval / 混淆矩阵**(检测描述重叠结构债) | `team/team-ops/routing/score_native.py`;`checkup.py` | 留 probe-200;③描述渲染后**重基线**;且借机消 gtm 重叠 | `checkup.py --repeat 3` 准确率 ≥ 旧基线(目标冲高) |

> 附:大脑单写者(ADR 0009/0010)、subagent per-卡收窄(ADR 0013)、description 即路由面(ADR 0016)默认保留,不在本表逐列(新架构不触动其机制);若任一阶段发现触动,立即升级进本表。

## §2 四条防误读声明(写进规格,因为连审计都误读过)

1. **selector 是编译期,不是运行时**:它上游于投影器,产出扁平 profile;运行期 Hermes 只见扁平 profile,**投影维度不增**(无 3D 爆炸、无"compiler-pressure 时点"问题)。
2. **"Hermes 降 adapter"只指 team/ 物化层中立**:Hermes 作脑/board 单写者/dispatcher 的**运行时角色一行不动**;adapter 只是 authoring 的一个投影目标。
3. **persona→principal 不破 reflux**:能力 scope 由 **role** 决定(worker 永远持 learn_deposit/recall),principal 只管审计/收权,不是能力边界。
4. **A2A 双投影不会变两份真相**:Hermes string 与 Agent Card **都从同一描述符渲染**,本质不可漂移;CI 加"同源派生"不变式兜底。

## §3 受影响的一级目录(改动面)

| 一级目录 | 改什么 | 风险 |
|---|---|---|
| `team/` | roster v2 重写;scripts 合并/改;bridge engines 加 Hermes 引擎;capability-scope 并入 selector | 高(真相源 + 全生成链) |
| `brain-mcp/` | persona env-var → 能力清单端点(role-in-URL+principal);surface 由 role 解析 | 中(Phase 3,零 Hermes 影响) |
| `workflows/` | role 名稳定性;workflow.py 的 load_roster 适配 v2 schema | 中 |
| `docs/` | 新增 team-meta-model;更新 team-roster/platform-projection/control-plane + 真相源审计 | 低 |
| `e2e/` | 加保功能契约的回归用例;现有面适配 | 中(保功能命脉) |
| `.github/` | workflow-validate 适配 v2;加新 CI 不变式 | 低 |
| `scripts/` `docker/` `hermes-patches/` `external/` `adr/` | 基本不动(adr/ 是工具,docs/adr 是档案) | 低 |

## §4 分阶段细粒度执行清单

### Phase 0 — 规格 + ADR + schema(零行为改动)【✅ 完成 2026-06-20】
- [x] 0.1 ADR 0034 决策锚 → `docs/adr/0034-team-meta-model-v2-*.md`
- [x] 0.2 执行计划 + 保功能契约表 → 本文件
- [x] 0.3 `docs/design/team-meta-model.md`:坐标模型(节点·2 硬轴·开放标签·selector 绑定·就近覆盖·A2A 描述符·adapter 注册表含 Hermes·能力 scope/强制/审计三分)+ 四防误读 + 加硬轴/加手两配方
- [x] 0.4 selector 语法规格 → team-meta-model §3(`key op value`,op∈`==/!=/in`,`and/or/not`;就近覆盖=特异度判定)
- [x] 0.5 roster v2 JSON schema → `team/schema/core/roster.schema.json`(labels 统一硬轴+软标签、顶层 `axes`、bindings、A2A descriptor/skills[])
- [x] 0.6 A2A Agent Card 对齐表 → team-meta-model §5(descriptor 单源→Hermes string + Card 双投影,导出=恒等)
- [x] 0.7 v2 roster 样例 → `team/schema/roster.example.yaml`(cto/dev/ruthless-vc,**已过 schema 校验**)
- 验证:✅ 样例过 roster.schema.json;无任何运行链路改动。待 0.4 ADR validator 在 accept 时校验 design_refs 回指。

### Phase 1 — 干净生成器(合并,不新建)
- [x] 1.1 selector 求值器 + 资源绑定解析(就近覆盖)→ `team/scripts/roster_resolver.py`(吸收 `capability_scope.py` 的 project/role 限定为特例);**selftest 绿**(8 selector 用例 + 3 角色压平断言)
- [x] 1.2 A2A 双渲染器 `render_hermes_description` + `render_agent_card`(同入参=同一 descriptor)→ `roster_resolver.py`;**selftest 含 string↔card 同源不变式**
- [x] 1.3 `gen-profiles.py` 重写为消费 `roster_resolver`:产 `profile.yaml`(渲染串)+ `config.overrides.yaml`(selector 解析)+ `.gen/agent-cards/<role>.json` + `resources.json`(压平,供 install-team)。**v2 产物对 v1 快照 artifact 级零 diff**(27 角色)
- [x] 1.4 capability scope 单一真相:`capability-scope.yaml` 的 skill 项目/角色限定移交 roster v2(labels.project + per-role bind),只留 expose/flat 软门;`capability_scope` selftest 更新、checkup 能力健康✓(无孤儿/scope 一致)
- [x] 1.5 Hermes 加进 `team/bridge/hands.yaml` 作平级 `hermes` 引擎(注明"平级"只指物化层、运行时脑角色不动)
- [x] 1.6 `install-team.sh` 退化:§4 skills 裁剪/§5b plugins 装配改读 `resources.json`(不再 re-parse roster);**creds softlink 路径未动**(契约 #6)。**已 swap `roster.v2.yaml`→`roster.yaml`**(v1 暂存 `roster.v1.yaml.bak`,commit 后删)
- [x] 1.7 `gen-handoff-roles.py` 适配 v2(读 `labels.hand`);**输出 22 角色,与 v1 一致**(契约 #2)
- [x] **下游消费者全迁**(swap 暴露的耦合):`workflow.py`(CI 门)/`checkup.py`(spawn→hand!=none)/`advisor.py`/`gen-team.sh`/`selftest_projector.py`/`codex/apply.sh` —— 经新增 `roster_resolver.role_view`(v1 兼容视图)迁移
- 已合并 Phase 2 内容:`roster.yaml`=v2(27 角色,labels+bindings+descriptor,删 spawn,三特例→3 bindings,project-scope→labels.project)· `audit_v1_v2.py` **资源 v1≡v2 零 diff、路由逐字恒等**(契约 #3/#10)。
- **验证全过**:schema 校验 · v1↔v2 资源等价 · gen-profiles artifact 等价 · handoff 一致 · **8 消费者冒烟 8/8 绿**(gen-profiles/handoff/roster_resolver/workflow-validate/checkup/advisor/gen-team/capability_scope)。待:容器内 install-team 端到端 boot + 路由 eval 重基线(需 :8317 proxy)。

### Phase 2 — greenfield 写 roster v2 内容 + 正确分层
- [ ] 2.1 按 v2 schema 重写 `team/core/roster.yaml`:顶层 `axes:[hand,project]` + `labels`(division/tier/autonomy 入此)+ `bindings`(资源声明 selector)+ 每角色 A2A `skills[]`
- [ ] 2.2 把现有 `defaults.plugins`/`division_plugins`/per-role 三层改写成 bindings(`select:*` / `select:division==engineering` / `select:name==X`)
- [ ] 2.3 **删 `spawn`**;同步改读 spawn 的处:`team-ops/checkup.py:48`(exec_leaf 改判据=无 kanban-orchestrator 能力)、`gen-team.sh`(去 spawn 列)、`selftest_team.py:31`(删断言)、`STEWARDSHIP.md` 文档
- [ ] 2.4 按 `checkup.py --repeat 3` 混淆矩阵,识别拥挤域(gtm/research 集群);在确证拥挤处插一个中间 orchestrator role(coarse description),其余保 cto 直派 leaf
- [ ] 2.5 `capability-scope.yaml` 的 project 限定(notebook-*/team-builder)迁成 bindings 的 project selector(契约 #7)
- 验证:`workflow.py validate` 过(契约 #8,role 名稳定);`checkup.py --repeat 3` 准确率 ≥ 旧基线(目标冲高);全套 selftest 绿。

### Phase 3 — persona env-var → 能力清单端点(唯一动 brain-mcp)
- [x] 3.1(核心)`brain-mcp/surface.py`:`surface_for(principal, role)` 解析器 + `emit_manifests` → `.gen/surfaces/<role>.json`(28 份)。设计澄清:座舱面=founder principal 特权,非 roster 角色能力;worker 角色一律 HAND_SURFACE。待:把 emit 接进 build。
- [ ] 3.2 `server.py` 工具注册改读连接 (principal,role) 的 manifest(替 `is_orchestrator()` env 二分);运行时按同一 manifest 断言(去重两套硬名单)  ⚠️ **碰 live brain-mcp,部署步骤**
- [ ] 3.3 连接寻址 `role-in-URL`(`:8930/p/<principal>/role/<role>`);adapter 写进 `.mcp.json`;principal 落审计  ⚠️ **碰 live**
  - ⚠️ **保功能审计发现的两处必修**(现行 env 部署不踩,role-in-URL 必处理):① `team_api`/`cockpit_api`/`recall_board` 的 14+1 处内部 `is_orchestrator()` 闸读 env,须改读连接的 (principal,role)——否则按连接发 cockpit 面但 env=hand 时工具被注册却被内部 deny;② `recall_api.py:62` recall_board 忽略传入 `persona` 参数直接读 env,须改读连接 role。即:把 (principal,role) 透进工具体,内部闸与注册闸同源于连接而非 env。
- [ ] 3.4 下掉 `OC_MCP_PERSONA`;`persona.py` 工具集真相源保留、env 闸由 surface.py 取代  ⚠️ **碰 live**
- [x] 3.5 **契约 #9/#1 硬校验**:`surface.py` selftest 证 worker manifest=执行面(无 team_*/写原语)+ 含 learn_deposit/recall;cockpit+founder=全面;未授权 cockpit **fail-closed 降级**
- 验证:✅ surface selftest 过。待(部署步骤):e2e CC/codex 手枚举工具=执行面;reflux e2e 不断;**零 Hermes 改动**确认。

### Phase 4 — validators + CI 不变式
- [x] 4.1-4.4/4.6 统一进 `team/scripts/validate_roster.py`(as-code 闸):schema · selector 键合法 · 资源无悬空 · **card↔string 同源** · **selector↔profile**(.gen)· **handoff↔hand** · A2A 必填。**注入漂移实测被拦红**
- [x] 4.5 `selftest_layering` 19/19(失明不变式仍 sound)· `selftest_projector` 已迁 v2 · `workflow.py validate --all` 绿;`surface.py` selftest 证契约 #9/#1
- [x] CI:新增 `.github/workflows/team-roster-validate.yml`(改 roster/schema/生成器 → 跑 `roster_resolver selftest` + `validate_roster --regen`)
- 验证:✅ 真 roster 全绿;故意改 binding skill 名 → 闸 `[资源]`+`[漂移]` 红。

### Phase 5 — 文档收口 + e2e 保功能回归
- [x] 5.1 `team-roster.md` 收口(指向 team-meta-model.md canonical · 修 spawn 引用 · **加嵌套-orchestrator 软防爆炸原则 + 拥挤域数据**)· `platform-projection.md`(Hermes 平级 adapter + A2A)· `control-plane.md`(persona→能力清单三分)—— 三者均加 ADR 0034 回指
- [~] 5.2 审计真相源 `docs/oc-system-model-and-control-plane-audit.md` **本分支不存在**(记忆指向的文件不在工作分支);team-meta-model.md 已是 team 抽象 v2 canonical。该 doc 所在分支再补指针
- [~] 5.3 保功能契约**经闸验证**(audit_v1_v2 · 容器 boot · validate_roster · surface selftest · selftest_layering · 路由 eval);**完整 bridge e2e 需 v2 部署后跑**(属部署步骤)
- [x] 5.4 ADR 0034 → **accepted**;`validate-adr.py` **34 份全过**(design_refs 回指满足)
- 验证:✅ ADR validator 34/34;文档回指立。完整 e2e 留待部署。

## §5 测试金字塔(保功能命脉)

- **selftest(编译期/单元)**:`selftest_capability`(新,selector 解析 + 契约 #1/#3/#4/#7)· `selftest_surface`(原 persona,契约 #9)· `selftest_projector` · `selftest_layering` · `selftest_hermes_contract`(24 kanban_db 契约,确认未扩)· `selftest_platform`(契约 #5)· `selftest_workflow` 25/25(契约 #8)。
- **路由 eval**:`checkup.py --repeat 3` + `score_native`(契约 #10,probe-200 重基线,目标冲高)。
- **CI 不变式**:roster schema · card↔string 同源 · selector↔profile 一致 · handoff_roles↔hand · Agent Card schema · workflow-validate。
- **e2e(端到端保功能)**:reflux 回流(契约 #1)· CC/codex 手枚举工具=执行面(契约 #9)· 项目级投影(契约 #7)· ambient hook(契约 #5)· 建卡→派活→收窄 subagent 主链。

## §6 验收门 / 回滚

- **每阶段验收**:该阶段 selftest + 相关 e2e 全绿;契约表受影响项不退。
- **总验收**:契约表 10/10 e2e 绿 + 路由 eval ≥ 基线 + 全 CI 不变式绿 + Hermes 零改动确认。
- **回滚**:每阶段独立 commit;Phase 2(roster 重写)与 Phase 3(brain-mcp)是两个最大爆破点,各自单独 commit、可独立 revert。Phase 3 触 brain-mcp 部署=HITL 门。

## 关联
- ADR 0034(本计划的决策锚)· 0011/0021/0019/0024(保功能契约引用的不变式)· 0016(description 即路由)· 0029(brain-mcp 三层纵切)。
- 规格:`team-meta-model.md`(Phase 0.3 产出)· `team/schema/core/roster.schema.json`(Phase 0.5)。
