---
name: team-ops-lifecycle
description: "团队能力全生命链路操作手艺:从'我需要某能力'→ 搜内部 → 搜外部 → 评估(复用业界 vs 自写)→ 写/取 → 安装 → 部署 → 验证 → 维护/合并/下线。把既有工具(gen-profiles / install-team / project.sh / checkup)串成一条可对话驱动的链。agent-ops 角色用。Trigger: 管理团队 / 加角色 / 搜 skill / 装能力 / team-ops。"
version: 1.0.0
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [team-ops, agent-ops, capability, lifecycle, roster, skill-management, install, deploy]
    related_skills: []
---

# 团队能力全生命链路(team-ops-lifecycle)

> 这是 **agent-ops**(团队管理者)的操作手艺:创始人在 chat 里说"我想要某能力 / 加个角色 / 这事谁来干",你照下面的链把它落到 team-as-code 并部署。**只缝不造**——每一站都是调既有工具,不重写。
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
内部已能满足 → 直接告诉创始人"用 <角色> + <skill>",收工(这就是 team-consult 那一段,你内含它)。
> 注:旧的 `advisor.py advise/list/show` 能力图谱已退役(ADR 0035,重造原生发现面)—— 真相源改为实时 roster。

## 3. 搜外部(内部没有才搜)
- 会话内原生:`/skills search <kw>`(Hermes 技能枢)、`/skills browse`(官方 hub)。
- 现成花名册/库(已调研,见 `docs/team-references.md`):agency-agents(商业角色)· wshobson(工程)· VoltAgent(subagents)· anthropics/skills(skill 范例)· obra/superpowers(方法论)。
- MCP/plugin:github / 官方 marketplace / smithery 等。
> **L2 vs L1**:别人的 *agent/subagent* → 你的一个 **角色**(roster role);别人的 *skill/MCP/plugin* → 你的 **L1 装备**(registry)。

## 4. 评估:复用业界 vs 自写
判据:**契合度**(描述对不对位、是不是真解决)· **成熟/维护**(stars/最近提交)· **license**(MIT/Apache 可抄;无 license 只当范式别 drop-in)· **可移植**(SKILL.md / AgentCard 标准 = 易接;锁某框架 = 慎)· **座位约束**(skill 要能装在目标角色的 `hand` 那张椅子上)。
- 能抄且干净 → **复用**(下一站取来改)。
- 没有 / 都不对位 / 很薄 → **自写**(SKILL.md 或 roles/<role>.md)。

## 5. 写 / 取(落进 as-code)
- **加 L1 skill/mcp/plugin**:自写 skill→`team/skills/<name>.md`(SKILL.md 格式);mcp/cli 端点、plugin 来源、toolset → 统一 `team/resources.yaml` 加一条(带 labels,ADR 0036)。→ 再在 `roster.yaml` 里分配:per-role 用 `bind:`(语法糖=`select: name==<this>`),组级/共享用顶层 `bindings:` selector(`give`+`select`)。
- **加 L2 角色(Agent)**:`cp roles/<相近>.md roles/<new>.md` 改人设(SOUL)+ `roster.yaml` 加一行(name/tier/division/autonomy/hand/toolsets/skills/description;项目专属再加 `project:<slug>`)。参考概念对齐表把别人的 agent 1:1 映射进来。
- 边界写进 `description` 的 【交付物】/【不做】(唯一路由面)。

## 6. vet(第三方才需要)
读 SKILL.md/源 像攻击者:有没有 `curl|sh`、读凭证、网络外发、改权限的 hook?权限是否最小?**临时跑一次**验证行为(dry-run 或临时目录),再决定入库。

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

## 8. 验证 / 体检
```bash
python3 team/team-ops/checkup.py --repeat 3      # 审计 + 跑混淆矩阵(团队设计对不对、角色是否重叠)
python3 team/team-ops/routing/score_native.py    # 路由 eval(任务→角色 选对率)
python3 brain-mcp/selftest_projector.py          # 投影/项目级 scoping 回归(26/26)
```
混淆/重叠高 → 回 §5 收紧 description 或合并角色(别靠措辞,靠边界区分度)。

## 9. 维护 / 合并 / 下线(STEWARDSHIP)
照 `team/team-ops/STEWARDSHIP.md`:用量低/重叠/过时 → 合并或退役角色;能力漂移 → 重评。每次变更 `git diff` 留痕 + commit(HITL push)。

## 收尾
每完成一次,给创始人:**做了什么 + diff/影响 + 验证结果 + 下一步建议**。大动作(install/push)永远等创始人 YES。
