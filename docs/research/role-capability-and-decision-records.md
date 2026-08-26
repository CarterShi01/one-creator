> ⚠️ **历史调研档（去锚定、无权威）。** 旧 Team profile-distribution 决策记录；系统现状以 `docs/design/` 为准。

> ⚠️ **已退役参考。** 本文保留 2026-06 的 Team profile-distribution 演进过程；其中安装命令与目录
> 均不是现状。当前所有权见 [`team-layout.md`](../design/team-layout.md)，生成/安装链见
> [`agent-interface-release-lifecycle.md`](../design/agent-interface-release-lifecycle.md)。

# 角色能力 与 决策记录 —— 落地约定(谁住哪)

> 本文记录一次深度讨论的结论:**角色的能力(skill+tool)放哪、项目花名册放哪、决策与事件放哪**,以及由此得出的
> **oc-pattern 塌缩**决定。是 [`orthogonal-layers-and-orchestration.md`](orthogonal-layers-and-orchestration.md) 心智模型的**落地细化**,
> 并修正了 [`pattern-management.md`](pattern-management.md) 里"用 oc-pattern catalog 管能力"的早期设想。
>
> 可信度:✅ 一手核实(vendored 文档 / 源码)· 🟡 业界共识(多源)。

---

## 0. 核心抽象
**Project HAS Role;Role HAS skill + tool。** 一棵树。难点不在"画视图",在"每层住哪、是否归一、是否原生"。

## 1. 谁住哪(结论表)

| 层 | 单一真相源 | 机制 / 业界实践 |
|---|---|---|
| **Role 的 skill + tool**(能力) | **profile 本身**(`skills/` + `mcp.json`)→ 打成 **profile-distribution** | Hermes 原生;`distribution.yaml`(YAML 标准 manifest);git-tag 版本化;`install/update` 回灌 |
| **可复用角色包 / copy 到别的项目** | **profile-distribution**(profile = 一个 git 仓) | `hermes profile install/update`;distribution-owned 替换、memories/.env 永不动 |
| **Project → Role 花名册 / 上下文** | **项目 repo** | `AGENTS.md` 的 `## Team` 节([AGENTS.md 开放标准](https://agents.md/));富则 `memory-bank/`([Cline/Roo Memory Bank](https://docs.cline.bot/features/memory-bank)) |
| **固定流程剧本(分阶段)** | **项目 repo** | Roadmap([GitHub Spec-Kit](https://github.com/github/spec-kit) 风格)→ orchestrator 拆成 Kanban 卡 + 依赖 |
| **耐久决策(为什么这么定)** | **项目 repo** `docs/adr/` | **ADR**([Nygard](https://martinfowler.com/bliki/ArchitectureDecisionRecord.html) / [adr.github.io](https://adr.github.io/));按决策编号、扁平、角色作字段 |
| **一次 event 串各角色的现场意见** | **Kanban 卡 + 评论** | 原生协调轴;下手 `kanban_show` 自动读到前人意见;SQLite 持久、随 hermes-home 备份 |
| **协调 / 路由** | Kanban board / `hermes profile describe` | 原生 |

**一句话:能力在 profile(+distribution);项目上下文/花名册/剧本/决策在项目 repo;现场事件在 Kanban 卡。**

## 2. 能力为什么用 profile-distribution(不用自创 roles.tsv / oc-pattern catalog)✅
- `distribution.yaml` 是 YAML 标准 manifest;能力 = 仓里实打实的 `skills/` + `mcp.json`(不是某张 .tsv 清单),**单一处、原生、版本化**。
- 业界**验证了这个概念**但都是**别的运行时**:[AgentRegistry](https://github.com/agentregistry-dev/agentregistry)(agent 绑 skill+MCP + Web UI)、[CrewAI Studio](https://github.com/strnad/CrewAI-Studio)、AutoGen Studio、[GitAgent](https://github.com/open-gitagent/gitagent)。**整套搬进来 = 换掉 Hermes 脑**,违背"1 个 Hermes、glue-only",且之前已定调不引入 CrewAI/AutoGen 框架。→ 用 Hermes 原生 profile-distribution(等价物)。
- `.tsv` / `roles.tsv` / 放 `scripts/` **都不是共识**,是自创,弃用。

## 3. oc-pattern 塌缩决定
逐层抽掉后 oc-pattern 已空心:
- 能力 → 移到 profile-distribution(§1);
- project/role 上下文 → 移到项目 repo(`AGENTS.md`,私有、随项目,比放 notebook 更原生);
- 剩下的 copier 脚手架,其**独立仓的唯一理由**(copier.yml 要在 git 仓根 + tag 版本化)**是为了支撑"scaffold 到 notebook"**——这层一撤,独立仓理由蒸发。
- copier `update`(中心改模板→回灌 N 个项目)是**规模工具**:1–3 个项目时是过度设计(YAGNI);真到 10+ 项目复杂结构再引回。

→ **决定:撤 oc-pattern 独立仓**;花名册落项目 repo `AGENTS.md ## Team`(或先靠 `profile list` + roadmap 不写)。
> ✅ 执行已于 2026-06-18 完成:移除 `.gitignore`/README 的 `/oc-pattern/` 引用 + 清理各文档对 oc-pattern 的引用(`pattern-management.md` 改为 profile-distribution、`notebook-migration.md` 去举例)。远端独立仓 `CarterShi01/oc-pattern`(若存在)请手动归档。

## 4. project ↔ profile 要不要建强制 map?——不要(辩证结论)
| | 该不该 |
|---|---|
| map 当**约束**(项目只准用某些 profile 的 ACL) | ❌ 反模式:违背正交复用;且 profile 非安全边界(只隔离状态、不隔离文件系统),ACL 强制不了任何真东西 |
| map 当**声明花名册 / 视图** | ✅ 要,且已有:`AGENTS.md ## Team`(纯意图,不拦人) |

实际"谁在这个项目干"是 **Kanban 卡 assignee 的涌现**,不预声明。Hermes 故意留正交 + 用看板动态协调,是深思熟虑,不是遗漏。

## 5. 决策与事件:ADR + Kanban,三层各归其位
- **ADR**(`docs/adr/`,项目 repo):耐久"为什么+结论";按决策编号扁平;角色是 `Deciders:` 字段(不按角色分目录)。
- **Kanban 卡 + 评论**:一次 event 的现场各角色意见;下手接卡 `kanban_show` 自动读到;持久在 `kanban.db`(备份到 oc-brain-bus,但二进制、不是项目 repo 里的可读线)。
- **要"留在 git、串起一次全角色决议的可读线" = 主动把卡片结论蒸馏成一条 ADR**(项目 repo,markdown)。卡片评论回链 `ADR-NNNN`。

**一次 event 的流:**
```
event → 开 Kanban 卡 → architect/backend/qa 各自评论(现场,kanban_show 可见)
   → 收敛 → architect 蒸馏出 docs/adr/NNNN.md(Deciders: 各角色 · Kanban: 卡号)→ 进项目 repo git
   → 卡片回链 "决议见 ADR-NNNN"
```

**没有引擎硬保证**(诚实,同记忆纪律):Hermes 无原生 ADR 引擎。靠软栏杆 + 门:
- **skill `write-adr-from-decision`**(本次新增,装在 architect profile)——触发线索 + ADR 模板 + 回链纪律;
- **卡片完成定义(DoD)**:架构类卡"done"需附 ADR;
- **PR / merge 人工门**:评审查 ADR 在不在(唯一硬兜底,事后)。

## 6. 当时状态 / 未落项
**已落地**:
- 4 角色 profile 差异化(SOUL 能力段 + `distribution.yaml`),能力归位 profile;矩阵在 `notebook/knowledge/role-capability-map.md`(SilverBullet 可看)。
- 新 skill `write-adr-from-decision` 装入 architect profile(随 hermes-home 备份)。

**当时未落项（历史记录，不作为当前执行清单）**:
- ~~执行 oc-pattern 塌缩(§3)~~ ✅ 已完成(2026-06-18);
- 给项目 repo 落 `AGENTS.md`(含 `## Team` + `## Roadmap`)样板;
- 各 profile 收尾:挂 MCP(qa/architect ← playwright)、按矩阵裁 skill(可选)。

---

## 7. 花名册替换:采用 oh-my-hermes 作为 role-team(2026-06-08)

**决定**:用社区已验证的 `oh-my-hermes`(`Salomondiei08/oh-my-hermes`,MIT)花名册**替换** §6 的自建 4 角色,作为 role-team 的落地基线。**并把"团队建设"提升为一级目录 `team/`(team-as-code)**:声明在 git、`hermes-home` 为运行时真相源、迁移一条命令重建(见 `team/README.md`)。oh-my-hermes vendored 进 `team/reference/oh-my-hermes/`(内容源,只挖不跑)。

**旧 → 新映射:**
| 旧(orchestrator/architect/backend/qa/mongolist) | 新(7) | 说明 |
|---|---|---|
| orchestrator | **CTO** | 同为 route-only 总指挥;CTO 更全(升级/日报/委派) |
| architect | 折叠进 **CTO + Dev** | oh-my-hermes 无独立 architect;深度设计 = 给 Dev 挂 `writing-plans`/`plan` skill,不单列 profile |
| backend | **Dev** | 实现者,`choose-engine` 委派 Claude Code/Codex/terminal |
| qa | **QA** | 不变 |
| mongolist | **Mongolist** | 保留;旧 SOUL 的深水区内容已并入 `external/oh-my-hermes/agents/mongolist.md` |
| — | **PM / Ops / Security** | 新增:issue→票 / 部署监控 / PR 安全审 |

**为什么换**:它是"看板驱动的脑队 + 委派开源手"的现成 glue-only 实例,和本仓既有结论一致——能力在 profile、事件在 Kanban、人工 merge 门。比从零搭 4 角色更完整(自带 PM/Ops/Security + 全套 skill/workflow)。

**与本文既有决策的关系(大多保留,两处分歧记下):**
- ✅ 保留:花名册声明进项目 `AGENTS.md ## Team`(oc-init.sh/project.sh cc --apply 投影);决策走 ADR;事件走 Kanban;一个脑、角色全局共享、workspace 切项目。
- ⚠️ 分歧 1:oh-my-hermes 把 skill 装在**全局** `~/.hermes/skills/`,非 §1 理想的"每 profile 的 `skills/` + distribution.yaml"。可接受(全局 skill = 可复用能力,合 CLAUDE.md);未来要 distribution 语义再各角色 `distribution.yaml` 包一层。
- ⚠️ 分歧 2:它是 installer 脚本,非 `hermes profile install` 的官方 distribution。

**已修的真 bug**:upstream 把角色写进 `profiles/<role>/agent-role.md`——经核验 vendor 源码 **Hermes 只加载 `SOUL.md`**(agent-role.md 零引用),人设不生效。已改 `setup-cto.sh` 写 `SOUL.md`(备份旧的)。

**绑定语义**:角色 = 全局 profile(一套共享);setup 每次把它们绑到一个 repo(`github-repo` 记忆键 + cron + `/goal`)→ **同时只服务一个 active 项目**;并行多项目靠 kanban+worktree([[concurrency-kanban-worktree-first]])。

**已落地(2026-06-08 重构)**:建 `team/` 一级目录(build.sh/roster.tsv/souls/skills/source/team.protected.json/README);7 角色 SOUL 策展进 `team/souls/`(worker 自动追加 `_worker-discipline.md` 看板纪律);你旧 4 SOUL 的 monge-ai 产品上下文(传统≠西里尔门禁/多供应商不训模型/服务端竖排/不碰密钥/worktree)保留进 bootstrap 的 `AGENTS.md`;**已退役 `scripts/setup-role-team.sh` + `scripts/role-team/`**;保留你的 installer 机制(--clone/--description/board)演进为 `team/build.sh`;修了 SOUL.md bug。

**当时未落项**:给 Dev 挂 `writing-plans`(✅ 已做);ops/deploy 按 monge-ai 平台重写;清理仍引用旧 `scripts/role-team` 的文档(✅ 已做)。

## 8. team-as-code 重构为 monorepo-of-profile-distributions(2026-06-08)

调研业界 Hermes 最佳实践(`docs/team-references.md`):Hermes 原生能力单元 = **profile-distribution**;团队级全景是 GAP;业界标准 = **A2A AgentCard**(能力声明)+ **squad 布局**(团队/路由外壳)。据此把 `team/` 从"souls/ + build.sh(--clone)"重构为:

- **`team/profiles/<role>/` = 完整 distribution = 能力唯一真相源**:`SOUL.md`(自包含)+ `config.overrides.yaml`(差异化 delta:model/toolsets/disabled/mcp)+ `agent-card.json`(A2A 标准声明)+ `skills/`(策展)+ `distribution.yaml`。
- **关系反转**:`team/profiles`(git)= 蓝图真相源;`hermes-home/profiles` = 装出来的运行实例 + 累积态。`install-team.sh` 单向 git→机器;运行态(memories/sessions/creds)永不覆盖(`team.protected.json`)。
- **不再 `--clone` homogenize**:install 按各 distribution 的 `config.overrides` + 裁剪 skills **差异化**(修了 4 角色 skill 一模一样的根因)。
- **`TEAM.md` 生成**(`gen-team.sh` 读 agent-card)= 真"一眼看清";`roster.yaml` = 花名册 manifest;`routing.md` = 路由。
- 退役 `scripts/role-team`(早)+ `team/{build.sh,roster.tsv,souls/}`(本次,内容迁入 profiles/)。
- 这是本文 §1/§2(能力=profile-distribution,非手写 catalog)的**真正落地**;仍 glue-only。

**当时未落项（旧 Team installer 路径已退役）**:`install-team.sh` 在容器内实跑一次(把核心4装进 hermes-home);per-role skills 实测裁剪效果;mongolist 的 Mongolian MCP + encoding-review skill;model 逐角色调(OAuth 通后)。

---

## 附:来源
- 原生(一手):Hermes `profiles.md` / `profile-distributions.md` / `features/skills.md`(vendored);Kanban 卡评论(角色 SOUL)。
- 业界标准:[AGENTS.md](https://agents.md/)、[GitHub Spec-Kit](https://github.com/github/spec-kit)、[ADR(Nygard/adr.github.io)](https://adr.github.io/)、[Cline Memory Bank](https://docs.cline.bot/features/memory-bank)。
- 概念验证(别的运行时,不采用):[AgentRegistry](https://github.com/agentregistry-dev/agentregistry)、[CrewAI Studio](https://github.com/strnad/CrewAI-Studio)、AutoGen Studio、[GitAgent](https://github.com/open-gitagent/gitagent)。
