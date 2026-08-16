---
id: "0024"
title: "能力三面(skill/MCP/agents)联邦分层:项目层落 hermes-home/projects/<slug>/,build 时统一激活,profile 守正交"
status: superseded
superseded_by: "0039"
date: 2026-06-15
decision: "把 skill/MCP/agents 从『profile 专属资源』升级为『联邦分层资产』(全局永驻 + 项目层 `hermes-home/projects/<slug>/` + 精选 tap 供应链),切 workspace 时由一个『build 时 workspace-activation 钩子』统一套用三面(绕开 mcp 无热重载),profile 保持正交、仅用 `default_profile` 指针绑定;并配 discover→vet→integrate→maintain 融合流水线(`/skill-intake`)。"
why: "融合开源 skill 将高频化,但 Hermes 现在把 skill/mcp 只挂在 profile 一根轴上(skill 的 external_dirs 显式不认 cwd;mcp_servers 在 per-profile config.yaml、build 时加载、无 per-workspace reload)——想让某能力只在某项目生效,今天只能克隆 profile = 撞 CLAUDE.md 禁的『每项目一个 profile』反模式;且 skill 一多就拖垮选对率与上下文预算(>90%→~13%、超 ~30-50 个明显退化)。正确范式我们已为『记忆』写过(0021/0005 两层联邦、冲突项目胜、引用不吞并),能力是第二类该遵守同一法的资产;分层 scoping 本身就是限爆炸的主控手段。"
design_refs: ["learning-loop"]
deciders: [founder, architect]
consulted: [dev]
tags: [skills, mcp, agents, capability-scoping, federation, layering, per-project, profile-orthogonality, supply-chain, skill-explosion, glue-only, anti-lock-in]
depends_on: ["0021", "0016", "0004"]
related_to: ["0005", "0007", "0013", "0020"]
agent: architect
model: claude-opus-4-8
session: "2026-06-15 融合开源 skill 高频化 → 找/融/管流程 + 是否拆 skill↔profile↔project 正交"
---

<!-- ADR-STATUS-BANNER:START (auto, gen-adr-index.py) -->
> ⚠️ **历史决策,已被取代([0039](0039-per-project-assets-centralized-brain-slug-anchor.md))——不代表现行设计。** **现状真相在 `docs/design/`,别把本文当 live 约束**(ADR-0023:ADR 是按需查的档案,不是推理上下文;当时对、今天未必)。
<!-- ADR-STATUS-BANNER:END -->

# 0024. 能力三面(skill/MCP/agents)联邦分层

> ⛔ **已被 [ADR 0039](0039-per-project-assets-centralized-brain-slug-anchor.md) 取代**(2026-06-22)。本 ADR 的每项目能力路线(roster `project:` 标签 + repo `.claude/` + 项目感知 apply.sh)押在"项目是 git + 手脑同机"假设上,跨机 / 非 git 项目不成立。每项目资产改走 0039 的中心化模式(脑侧 `projects/<slug>/squad.yaml` 按 slug + `.oc/` 免 git 锚 + 手经 brain-mcp 物化)。下文留作决策史。

> **一句话(Y-statement)**:在"融合开源 skill 将高频化、而 Hermes 把 skill/mcp **只挂在 profile 一根轴**上(`external_dirs` 不认 cwd、`mcp_servers` build 时加载)"下,面对"想要项目专属能力就被迫克隆 profile = 反模式,且 skill 一多拖垮选对率/上下文",我们决定**把 skill/MCP/agents 升级为联邦分层资产**(沿用记忆 0021/0005 的两层联邦法),项目层落**已存在且已随 notebook 自动备份**的 `hermes-home/projects/<slug>/`,**build 时由一个 workspace-activation 钩子统一套用三面**,profile 用 `default_profile` 指针绑定、**保持身份正交**;放弃"破坏正交做项目专属人格"与"把能力塞进各自代码 repo",以达成**能力随项目精确收窄、又不锁死身份、不污染外部 repo、随 notebook 复利**,接受 **mcp 项目层只能 build 时(非会话中途)切换**。

## 为什么 / 取舍

错的不是"profile/project 正交"(行业共识对:Mem0 `agent_id`、Letta persona block 都把身份当独立轴),而是 **skill/mcp 没上正交、没分层**。引擎事实:skill 解析 = `[本地 HERMES_HOME/skills] + external_dirs`(有序 list、本地胜),`external_dirs` 显式按 HERMES_HOME 解析、**从不认 cwd**;`mcp_servers` 在 per-profile `config.yaml`、build 时加载、**无 per-workspace reload**。⟹ 项目专属能力只能克隆 profile = 杀复利。而我们已为记忆写好正确范式(两层联邦、冲突项目胜、引用不吞并),且 `hermes-home/projects/<slug>/` 这目录**已存在**(`project.yaml`+`memory.md`)并**已被 `backup.sh` cron 自动备份到 one-creator-notebook**。

考虑过的四个选项:

| 选项 | 优点 | 缺点 |
|---|---|---|
| **A(选中)三面联邦分层 + 项目层落 `projects/<slug>/` + build 时激活 + profile 指针绑定** | 复用记忆已验证的联邦法 + 已存在且已备份的目录;不污染外部 repo;身份保正交;分层天然限爆炸 | mcp 项目层只能 build 时切;要建 activation 钩子 + intake 流水线 |
| B 维持现状(skill/mcp 仅 profile 轴) | 零改动 | 项目专属能力=克隆 profile=反模式;爆炸无解 |
| C 项目层落各自代码 repo(`<repo>/.oc-skills/`) | 能力随代码走 | 多数是外部 repo 塞不进;能力当 code 锁死;不随 notebook 备份 |
| D 破坏正交,做项目专属 persona | "三面一起切"最直白 | 身份不可移植=破使命;Mem0/Letta 全行业刻意避开 |

## 后果

落地机制(七条;详细 file:line 论据见本 PR 附的调研文档 `docs/research/skill-ecosystem-and-management-research.md`):

1. **解析 = 三层 union,冲突项目胜**(与记忆 0021 同一方向,全系统一个心智模型):全局/profile 层(`HERMES_HOME/skills`、profile `mcp_servers`)永驻、不切;项目层(`projects/<slug>/`)切 workspace 时套用;精选 tap = 可信供应链来源(非覆盖层)。
2. **项目 bundle 落 `hermes-home/projects/<slug>/`,扩展已存在 registry**(不造 `.oc-skills`):新增 `skills/`(→ external_dirs)、`mcp.yaml`(build 时 merge)、`team.yaml`(roster + `default_profile`),与现有 `project.yaml`+`memory.md` 同处,随 notebook cron 自动备份。
3. **切换 = run/session build 时的 workspace-activation 钩子**(插在 gateway 设 profile-override 同位、agent build 之前):按 `project.py resolve()` 的 slug 读 bundle,一次性重写 `external_dirs` + merge `mcp_servers` + 选 roster/`default_profile`。**因发生在 build 前,mcp 不能热重载的问题自动消失**。约束:build 时切,非会话中途。
4. **profile 守正交**:`default_profile` 是可覆盖指针,不是项目专属人格(明确弃 D)。
5. **公共 vs 项目判据**:跨项目都用 → 全局层(永驻、**不参与切换**);仅本项目 → 项目层;**默认进项目层**保全局瘦(防"项目细节灌进全局"头号反模式)。"公共 skill 怎么切"=不切,切换只重写 external_dirs 的项目条目,解析器自动 union。
6. **爆炸控制(分层 scoping 为主)**:项目 skill 只在该 workspace 常驻 → 活动集天然有界("分层"与"防爆炸"同一答案);叠加原生 progressive disclosure + 描述质量纪律 + 用量统计**人工裁剪**;全局集真过 ~30-50 再上 `defer_loading`/语义检索(别自造,等 Hermes 跟进)。
7. **融合流水线(`/skill-intake`,operational companion)**:**discover**(分级:tap→官方→社区,复用原生 `unified_search`)→ **vet**(把第三方 skill 当不可信代码:CI 阻断式 capability 扫描 + 沙箱 dummy-cred 试跑 + mini-eval;今天最大空白,行业 36.8% skill 有缺陷)→ **integrate as-code**(SHA-pin + lockfile + PR,此步定 scope)→ **maintain**(inventory + 用量 + 每 bug→eval 回归 + 人工裁剪)。

- **正**:能力随项目精确收窄(限爆炸)而不克隆 profile;复用记忆联邦法 + 已存在已备份目录(近零新基建);身份保正交、persona 可移植;不污染外部 repo;能力随 notebook git 复利;intake 给高频融合一条带安全门的可复现流水线。
- **负 / 接受**:mcp 项目层只能 build 时切;要新建 activation 钩子 + capability 扫描门 + tap repo + `/skill-intake`;能力栈不"随代码 repo 走"(以 `project.yaml: local_workdir` 关联 slug↔repo 替代 —— 对 OC 单机/单脑/多外部 repo 恰当)。
- **不变量**:① profile=身份正交不破;② 项目细节绝不上浮全局;③ 冲突解析单一方向=项目胜(与记忆一致);④ 高价值能力真相源 = `hermes-home/projects` + tap repo,非 CC 本地孤岛(承接 0021)。
- **改了哪些设计章节(`design_refs`)**:`learning-loop`(把 0021/0005 的记忆/skill 分层延伸到能力三面的 scoping/切换;**已记入该章一节,标注决策已定、实现待落地**)。
- **后续动作(明天起实现;落地件最小切片 → 完整)**:① `projects/<slug>/skills/` + build 时 `external_dirs` 注入钩子 + selftest(切 workspace → 仅该项目 skill 激活)→ ② `mcp.yaml` build 时 merge + `team.yaml`/`default_profile` → ③ OC 精选 tap repo + skill-lockfile(SHA-pin)→ ④ CI 阻断式 capability 扫描门(扩 `gate.py`)→ ⑤ `/skill-intake` skill → ⑥ 闭合 `skill_manage` per-profile 写出未回 tap 的泄漏。实现落地时把对应现状写进 `docs/design/`(card-sources/learning-loop)并附 file:line + `last_reconciled`。

## 2026-06-16 修订:项目域收敛到 profile 单轴(本 ADR 框架简化)

与创始人复盘后,把本 ADR 的"skill/MCP/agents 三轴各自联邦 + external_dirs/build 钩子"**收敛为单轴**:

- **项目域只落 profile**;skill/MCP 是 profile 的**装备**,随 profile 走,**不再有独立的 skill/mcp 项目 scoping 机制**。依据:skill/MCP 从不被独立派卡,只在 agent loop 内被消费 —— 派活/路由的颗粒是 profile(它的 `hand` 字段是脑↔手的铰链)。
- **执行器决定 profile 定义在哪**:CC 执行器 = repo 的 `.claude/skills`+`.mcp.json`(CC 原生、零自建,= 该项目的 CC profile;已落 idea-factory `.claude/skills/ruthless-vc`);Hermes 执行器 = `hermes-home/profiles/<role>`,skill 经 `roster`→`install-team` 放进 `<profile>/skills`。
- **撤销**(过度工程,违 glue-only):上文"后续动作"里的 external_dirs 注入钩子 / `team.yaml` skills 层 / `mcp.yaml` 项目层 / tap+lockfile+CI 扫描门。原型 `team/scripts/oc-workspace-skills.py`+selftest **已删**(commit 1988a3c)。
- **仍有效**:联邦原则(全局 + 项目专属、冲突项目胜、引用不吞并)、profile 守正交、限爆炸靠 scoping —— 只是现在全部表达在 **profile** 这一层,而非 skill/mcp 三层。
- **已实现(项目级 profile 机制,本次落地)**:roster 加 `project: <slug>` 标签 + `project.sh cc --apply` 改项目感知(按活动 slug 部署 `{全局 ∪ 该项目}` 角色到执行器 `~/.claude`、prune 别项目;活动 slug 经 `OC_PROJECT` 或 cwd 复用 brain-mcp `slug_from_path`)。`gen-profiles`/`install-team` 出 Hermes profile(chat 可选)。首例 = `ruthless-vc`(`project: idea-factory`),`selftest_projector` 26/26。OC 全程不感知具体项目、不碰项目 repo;远程 Codex 同套(`OC_CC_HOME`)。
- 现状真相源:`docs/design/system-model.md`(脊柱节)+ `learning-loop.md`(能力分层节)。

> 注:这是**决策档案**,不是现状参考。系统**现在**怎么样看 `docs/design/`;本 ADR 的 §Decision/后续动作 已被上面"2026-06-16 修订"收敛。
