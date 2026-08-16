---
name: team-ops-lifecycle
description: "team-builder 管团队的决策剧本:澄清 → 搜内部 → 搜外部 → 评估(复用 vs 自写)→ 写/取 → vet → 落地 → 验证 → 维护/下线。每站调 team-ops 工具(team_discover/evaluate/vet/checkup/roster_read/apply),不手敲 bash。Trigger: 管理团队 / 加角色 / 搜 skill / 装能力 / 团队体检 / team-ops。"
version: 2.0.0
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [team-ops, team-builder, capability, lifecycle, roster, skill-management, install, deploy]
    related_skills: []
---

# team-ops-lifecycle — team-builder 的决策剧本

> 这是 **team-builder** 管团队的 9 站手艺。创始人在 chat 说"我想要某能力 / 加个角色 / 这事谁来干 / 体检一下",你照下面的链把它落到 team-as-code 并部署。
>
> **你有一层 team-ops 工具(team-ops-mcp)——优先调工具,别手敲 bash。** 本剧本只讲:**何时调哪个工具 + 怎么判断 + 哪里有门**。机械动作都封进工具了。

## 你的工具(team-ops-mcp)
| 工具 | 干啥 | 用在第几站 |
|---|---|---|
| `team_roster_read(what, slug)` | 读真相源(`roster`/`resources`/`squad`)| 1·2(**回答团队现状前必调,绝不凭印象**)|
| `team_discover(kind, query)` | 搜外部(`skill`/`mcp`/`plugin`/`profile`)| 3 |
| `team_evaluate(repo)` | 评开源健康(deps.dev)| 4 |
| `team_vet(target, kind)` | 第三方安全扫(未装扫描器→降级 checklist)| 6 |
| `team_checkup(mode)` | 体检(`resource`/`roster`/`usage`)| 8·9 |
| `team_apply(message)` | 落地:提交 team/ + 脑侧部署,立即生效 | 7 |

> 写 as-code(改 `roster.yaml`/`roles/<role>.md`/`team/core/catalog.yaml`/`skills/`)= 你**直接用 file 工具编辑文件**(第 5 站),改完用 `team_apply` 落地。

## 0. 铁律
- **一切落 as-code**(`team/` 下),`git diff` 即变更记录;**绝不手塞项目 repo 的 `.claude`**(那是仓主自管的;OC 角色走 roster→投影)。
- **能力分三层**(`docs/design/1-citizens/team.md`):**L2 profile=Agent 角色** / **L1 skill·mcp·plugin·cli=装备** / **L3 team=编排**。"加能力"先判是哪一层。
- **你能直接做**:改 `team/` 真相源 + `team_apply`(提交+部署)。做完报告即可。
- **第三方 = 不可信代码**:入库前过第 6 站 vet。

## 1. 澄清需求 + 加载情境
- 听清:是"做某类活缺人"(→ L2 角色)还是"某角色缺个本事"(→ L1 装备)?内部已有还是全新?哪个项目用(全局 / 某 `project:<slug>`)?
- **聊具体项目就先 `team_roster_read("squad", slug)`** 拿该项目启用了哪些角色/装备 —— 据**该项目实况**判断,别泛泛而谈。(project/hand 情境感知已落地:`team_hands()`/`team_project_context()`,现状见 `docs/design/1-citizens/team.md` §team-ops 现状。)

## 2. 搜内部(先看自己有没有)
`team_roster_read("roster")` 读全表(~28 角色)+ `team_roster_read("resources")` 读装备 → 你(Opus)整表判断队里有没有合适的。
- 团队规模小,**整表喂一次比向量检索更准**(零依赖)。内部已能满足 → 直接推荐"用 <角色> + <装备>",收工。

## 3. 搜外部(内部没有才搜)
`team_discover(kind, query)` —— `kind` ∈ skill/mcp/plugin/profile;`query` 用关键词或一句要干的活。
- skill 模式自带排序 + 安全门(OpenAgentSkill);命中 ≠ 安装,走第 6 站 vet 再入库。
- **L2 vs L1**:别人的 *agent/subagent* → 你的一个**角色**;别人的 *skill/mcp/plugin* → 你的 **L1 装备**。

## 4. 评估:复用业界 vs 自写
`team_evaluate("owner/repo")` 拿客观信号(license/stars/forks/issues)+ 判据:**契合度**(描述对位、真解决)· **成熟/维护** · **license**(MIT/Apache 可复用;无 license 只当范式)· **可移植**(SKILL.md/AgentCard 标准=易接)· **座位约束**(装得上目标角色的 `hand`)。
- 干净可抄 → 复用;没有/不对位/很薄 → 自写。

## 5. 写 / 取(落进 as-code,用 file 工具直接编辑)
- **L1 装备**:自写 skill → `team/skills/<name>.md`(SKILL.md 格式);mcp/cc-plugin → `team/core/catalog.yaml` 加一条(带 `labels`,ADR 0036)。(toolset/cli 已非资源 kind:引擎原生工具面/底座二进制,不登记。)
  - **🔒 无飘铁律(ADR 0047/0048,E5=`validate_roster` 4d 硬门)**:加 citizen(skill/mcp/cc-plugin)→ **必须当场在 `roster.yaml` 绑给 ≥1 profile**(per-role `bind:` 或组级 `bindings:` selector,声明即绑),**不许只登记不绑**(孤儿=CI 红)。kind 收敛后无 kind 级豁免。区分:内容件(拷进 profile)vs 服务件(leaf mcp,持指针)。
- **L2 角色**:`roles/<相近>.md` 起底改 SOUL → `roster.yaml` 加一行(labels 两轴 + descriptor;项目专属加 `project:<slug>`)。
- **边界写进 `description`**(【交付物】/【不做】)——那是唯一路由面(ADR 0033)。

## 6. vet(第三方才需要)
`team_vet(target, kind)` —— 链式扫注入/凭证外发/secret(扫描器未装→返回人工 checklist,非死路)。有 findings = 人工评审。**无 findings ≠ 绝对安全**,自己也读一眼源/权限。

## 7. 落地(提交 + 部署)
`team_apply("<commit message>")` = ① 校验/提交 Team business truth ② 编译 Agent Profile ③ 打包 Distribution target releases ④ 事务协调 Hermes Provider Home。
- 只重新部署不提交:`team_apply` 传 `deploy_only=true`。
- **`git push` 主干留宿主**(容器拿不到 push 凭证);CC 手 subagent 由各手 pull 后自刷新,不归你。

## 8. 验证 / 体检
- `team_checkup("roster")` —— 26 次 LLM 快测;与全测覆盖同一批角色,先看明显路由回归。
- `team_checkup("roster-full")` —— 208 题×3 轮=624 次 LLM;仅在合并/重切角色前后确认稳定混淆时显式跑。
- 两套 probe 当前都只覆盖 26 个有标注角色;新 profile 未加标注题前,不能把全测通过当作它已被验证。
- `team_checkup("resource")` —— 资源治理(孤儿/缺描述/重复/scope 膨胀)。
- 混淆/重叠高 → 回第 5 站收紧 description 或合并角色(**靠边界区分度,别靠措辞**)。
- **skill 质量**是独立一条线(不进 checkup):装上某 skill 是否真提升任务表现 → skill-creator eval / promptfoo(`ecosystem-glue-plan` ⑧;装时 人工评审)。

## 9. 维护 / 合并 / 下线
照 `team/governance/methodology/STEWARDSHIP.md`:用量低/重叠/过时 → 合并或退役。
- `team_checkup("usage")` —— 对 board 聚合派工量 + 0 派工角色(动态下线候选)。
- **下线 = disable 或删**:软 disable = roster `tier: optional` / 解 binding；硬删 = 删 roster/resources 条目 → `team_apply` 后 Distribution ledger 只 prune 已认领文件。

## 10. Promote 候选 skill(机器自学 → 资源中心)
学习回流(`docs/design/7-selfcheck/learning.md`)每周自学出**候选 skill**(蹲 `profiles/<role>/skills/`,webui 体检面红点列着)。创始人看顺眼某条 → promote 进资源中心(候选→declared,人工门):
```
python3 team/learn/promote-learned.py --role <role> --skill <name> --division <div> [--dry-run]
```
改了 `team/core/catalog.yaml` = 改能力真相源 → `team_apply` 落地。先 `--dry-run` 看计划再真跑。

## 收尾
每完成一次,给创始人:**做了什么 + diff/影响 + 验证结果 + 下一步建议**。大动作(push/装第三方/改运行栈)永远等 YES。
