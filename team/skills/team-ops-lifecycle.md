---
name: team-ops-lifecycle
description: "团队能力全生命链路操作手艺:从'我需要某能力'→ 搜内部 → 搜外部 → 评估(复用业界 vs 自写)→ 写/取 → 安装 → 部署 → 验证 → 维护/合并/下线。把既有工具(gen-profiles / install-team / project.sh / checkup)串成一条可对话驱动的链。team-builder 角色用。Trigger: 管理团队 / 加角色 / 搜 skill / 装能力 / team-ops。"
version: 1.0.0
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [team-ops, team-builder, capability, lifecycle, roster, skill-management, install, deploy]
    related_skills: []
---

# 团队能力全生命链路(team-ops-lifecycle)

> 这是 **team-builder**(团队管理者)的操作手艺:创始人在 chat 里说"我想要某能力 / 加个角色 / 这事谁来干",你照下面的链把它落到 team-as-code 并部署。**只缝不造**——每一站都是调既有工具,不重写。
>
> **概念锚点(必握)**:能力分三层(见 `docs/design/team-roster.md` §三层概念)——**L2 profile=业界 Agent**(roster 角色)/ **L1 skill·mcp·plugin=工具**(registry)/ **L3 team=编排**。"加能力"= 要么给某 profile 加 L1 装备,要么加一个 L2 profile(角色),要么调 L3 编排。先判断是哪一层。

## 0. 铁律(门)
- **改 roster/roles = as-code**:一切落 `team/roster.yaml`(角色 + 组级 bindings/selector)+ `roles/<role>.md` + registry(自建 SKILL.md→`skills/` · mcp/cli/plugin/toolset→统一 `resources.yaml`,ADR 0036 合并旧 tools.yaml/capability-descriptions.yaml/plugins.yaml),`git diff` 即变更记录。**绝不手塞进项目 repo 的 `.claude`**(那是仓主自管的;OC 角色走 roster→投影)。
- **安装/部署/对外/改凭证 = HITL**:你**先给方案 + diff + 影响**,创始人 YES 才执行 `install-team` / `project.sh --apply` / commit-push。不可逆动作绝不自作主张。
- **第三方能力 = 不可信代码**:装之前看源/权限/license,试一次(dry-run / 临时 OC_CC_HOME),再入库。

## 1. 澄清需求
听清创始人要什么:是"做某类活缺人"(→ 可能加 **L2 角色**)还是"某角色缺个本事"(→ 加 **L1 skill/mcp/plugin**)?要内部已有还是全新?哪个项目用(全局 / 某 `project:<slug>`)?

## 2. 搜内部(先看自己有没有)
读**实时 roster** 判断队里是否已有合适角色/能力:
- 座舱里直接 `/team <这件事>`(Opus 读 `team_surface` 的 roster + 描述给排序推荐),或
- 切到 `team-consult`(只读咨询/推荐角色)问"这事谁来干、缺不缺能力"(多角色议事另走 `team-discuss`)。
- **主路 = LLM 读全表选**(团队规模小:~28 角色/60 资源整表几千 token,一次喂 Opus 比向量检索更准、可给边界理由、零依赖)。**不引入向量库/embedding=过度工程**(规模比向量库起作用门槛小 2-3 个数量级;ecosystem-glue-plan ②)。
内部已能满足 → 直接告诉创始人"用 <角色> + <skill>",收工(这就是 team-consult 那一段,你内含它)。
> 注:旧的 `advisor.py advise/list/show` 能力图谱已退役(ADR 0035,重造原生发现面)—— 真相源改为实时 roster。

## 3. 搜外部(内部没有才搜)
- 会话内原生:`/skills search <kw>`(Hermes 技能枢)、`/skills browse`(官方 hub)。
- **生态 glue(ecosystem-glue-plan ③;四类资源,全 curl 免 key 实测可用)**:`bash team/team-ops/pipeline/discover/discover.sh <mode> <kw>`,mode ∈ `mcp`(官方 MCP Registry)· `plugin`(官方 plugin marketplace + ccpi,带 verification.score)· `profile`(VoltAgent subagent 库索引=现成 agent 定义)· `skill`(awesome-list 粗筛)。发现≠安装,命中→走 vet→进真相源(mcp/plugin→resources.yaml;profile→roster role + roles/<role>.md;skill→取或自写)。
- 现成花名册/库(已调研,见 `docs/team-references.md`):agency-agents(商业角色)· wshobson(工程)· VoltAgent(subagents)· anthropics/skills(skill 范例)· obra/superpowers(方法论)。
> **L2 vs L1**:别人的 *agent/subagent* → 你的一个 **角色**(roster role);别人的 *skill/MCP/plugin* → 你的 **L1 装备**(registry)。
> skip:find-skills(CC 插件,team-builder hand:none 用不了);PulseMCP(B2B key)。

## 4. 评估:复用业界 vs 自写
判据:**契合度**(描述对不对位、是不是真解决)· **成熟/维护**(stars/最近提交)· **license**(MIT/Apache 可抄;无 license 只当范式别 drop-in)· **可移植**(SKILL.md / AgentCard 标准 = 易接;锁某框架 = 慎)· **座位约束**(skill 要能装在目标角色的 `hand` 那张椅子上)。
- **生态 glue(ecosystem-glue-plan ④;实测可用)**:`bash team/team-ops/pipeline/evaluate/health.sh <owner/repo>` → 客观信号 `{license, stars, forks, open_issues, desc}`(打 deps.dev 免 key);喂"复用 vs 自写"决策门。**OpenSSF Scorecard 安全分 deps.dev 此端点不给** → 需要时跑 Scorecard CLI 兜底(`ghcr.io/ossf/scorecard`,需 PAT);license 存疑 → ScanCode。
- 能抄且干净 → **复用**(下一站取来改)。
- 没有 / 都不对位 / 很薄 → **自写**(SKILL.md 或 roles/<role>.md)。

## 5. 写 / 取(落进 as-code)
- **加 L1 skill/mcp/plugin**:自写 skill→`team/skills/<name>.md`(SKILL.md 格式);mcp/cli 端点、plugin 来源、toolset → 统一 `team/resources.yaml` 加一条(带 labels,ADR 0036)。→ 再在 `roster.yaml` 里分配:per-role 用 `bind:`(语法糖=`select: name==<this>`),组级/共享用顶层 `bindings:` selector(`give`+`select`)。
- **加 L2 角色(Agent)**:`cp roles/<相近>.md roles/<new>.md` 改人设(SOUL)+ `roster.yaml` 加一行(name/tier/division/autonomy/hand/toolsets/skills/description;项目专属再加 `project:<slug>`)。参考概念对齐表把别人的 agent 1:1 映射进来。
- **生态 glue(ecosystem-glue-plan ⑤)**:写 SKILL.md 用 **Anthropic skill-creator**(装进 team-builder skills/,7 阶段产 SKILL.md+自带 eval)+ **obra/superpowers `writing-skills`** 当写作纪律模板;CC subagent 用原生 `/agents`。`roles/<role>.md`(L2/SOUL)生态无对应物→维持 OC 自有模板。
- 边界写进 `description` 的 【交付物】/【不做】(唯一路由面)。

## 6. vet(第三方才需要)
读 SKILL.md/源 像攻击者:有没有 `curl|sh`、读凭证、网络外发、改权限的 hook?权限是否最小?**临时跑一次**验证行为(dry-run 或临时目录),再决定入库。
- **生态 glue(ecosystem-glue-plan ⑥)**:`bash team/team-ops/pipeline/vet/vet.sh <已下载目录> [--kind skill|mcp]` —— 链式跑 **skill-scanner / mcp-scanner**(cisco-ai-defense,Apache-2.0,AI 能力专扫:注入/凭证/外发,YARA 免 key)+ **gitleaks**(secret)+ **semgrep**(附带代码 SAST)。有 findings→非零退出=HITL 门。扫描器**装本身=deploy HITL**(未装时 vet.sh 给安装提示并跳过)。注:无 findings ≠ 绝对安全。

## 7. 安装 / 部署(HITL:先方案后执行)
```bash
# 物化 + 装进大脑(Hermes profile,chat 可选)——容器内:
docker compose exec -u hermes hermes-agent bash /one-creator/team/scripts/install-team.sh        # 默认 core
docker compose exec -u hermes hermes-agent bash /one-creator/team/scripts/install-team.sh --all  # 含 optional
# 投影到 CC 执行器(subagent;项目感知,只装该项目的项目级角色):
OC_PROJECT=<slug> bash team/bridge/project.sh cc --apply
# 刷新全景(roster 总览):
bash team/scripts/gen-team.sh
```
(install-team 内部会先跑 `gen-profiles.py` 从 roster+roles 物化 `.gen/profiles/`。)
> 投影后端=ruler(现有,维持;ecosystem-glue-plan ⑦)。**rulesync 触发线**:仅当投影 IR 真要扇出 hooks/permissions/per-role 最小权限时才考虑换后端,现在不换。

## 8. 验证 / 体检
```bash
python3 team/team-ops/checkup.py --repeat 3      # ②路由:审计 + 混淆矩阵(团队设计对不对、角色是否重叠)
python3 team/team-ops/routing/score_native.py    # ②路由 eval(任务→角色 选对率)
python3 brain-mcp/selftest_projector.py          # 投影/项目级 scoping 回归
```
混淆/重叠高 → 回 §5 收紧 description 或合并角色(别靠措辞,靠边界区分度)。
- **①skill 质量(新线,与②路由正交;ecosystem-glue-plan ⑧)**:测"装上这 skill 是否真提升任务表现" —— **Anthropic skill-creator eval**(`evals/evals.json`,with-skill vs baseline 双 subagent 跑 pass_rate delta;executor 走计量通道严禁订阅 OAuth shim)+ **promptfoo**(MIT,judge 一行接本地 `http://localhost:8317/v1`,作细粒度断言/CI 回归门)。**别塞进 checkup**(checkup 管②路由),skill 质量是独立一条线。

## 9. 维护 / 合并 / 下线(STEWARDSHIP)
照 `team/team-ops/methodology/STEWARDSHIP.md`:用量低/重叠/过时 → 合并或退役;能力漂移 → 重评。每次变更 `git diff` 留痕 + commit(HITL push)。
- **下线 = disable 或 删**(二选一,as-code):软 disable = roster 改 `tier: optional`(不默认装)/ 解 binding;硬删 = 删 roster 条目(+`roles/<role>.md`)或 resources.yaml 资源条目 → `install-team` 自动 prune 出运行时。
- **生态 glue(ecosystem-glue-plan ⑨)**:`python3 team/team-ops/checkup.py --no-run --usage` —— 直接对 kanban board 聚合(GROUP BY assignee)出**真实派工量 + 0 派工角色(动态下线候选)**,补静态"孤儿"缺的运行维度。零新依赖(读 board)。**不引入 Langfuse/AgentOps**(那是 LLM-trace 粒度,非 STEWARDSHIP 的 role/card 粒度)。

## 10. Promote 候选 skill(机器自学 → 资源中心)
学习回流(`docs/design/learning-lines.md`)里,每周 Hermes 从各角色上报里自学出 **候选 skill**(蹲在 `profiles/<role>/skills/`,webui Team 体检面有红点列着,带全文/来源/近似提示)。创始人看顺眼某条 → 让你把它 **promote 进资源中心**(候选→declared,人工门)。做法:
```
# 把某角色的候选 skill 搬进 team/skills/ + resources.yaml(带 scope 绑定 labels)
python3 team/learn/promote-learned.py --role <role> --skill <name> --division <div> [--hand '*'] [--project <slug>]
# 成功后:git diff 留痕 + commit;再 install-team 把它分发到相关角色 profile
bash team/scripts/install-team.sh
```
- **scope = 给谁用**:`--division` 决定哪个职能组拿到(创始人在 webui 表单填好后会把这些 label 一并给你)。默认 hand/project = `*`(所有)。
- promote 后候选副本自动删、候选台账减一(webui 红点同步)。**先看 `--dry-run` 计划,再真跑**;改了 resources.yaml = 改真相源,commit + install 是 HITL,做完汇报。

## 收尾
每完成一次,给创始人:**做了什么 + diff/影响 + 验证结果 + 下一步建议**。大动作(install/push)永远等创始人 YES。
