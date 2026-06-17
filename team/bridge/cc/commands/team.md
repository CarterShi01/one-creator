---
description: "团队/路由统一前门:看团队 · 咨询该给谁(dry-run)· 拆+落卡 · 进子profile —— 一条对话共享上下文"
argument-hint: "[<目标/任务> | <role>]"
surfaces: [cc]   # 物化到哪些手(per-hand;cc 现行,codex 将来)。绝不物化进 Hermes:动词在 Hermes 是原生(见 README)。
# 注:/team 是【座舱命令】——team_surface/team_commit/team_roster 是 cockpit-only 意图(:8932)。远程打工手(:8930)无这些,跑 /team 会得到清晰"不在本面"。
---

# /team — 团队规划一条龙(咨询 ↔ 拆 ↔ 落卡,共享上下文)

进入【团队规划】。本命令把"咨询该给谁"和"实际拆卡执行"合成**一段对话** —— 你边聊边给的意见
**直接带进落卡**,中途不丢。⚠️ **落卡是对共享 board 的真写,永远等我显式点头才做,绝不因为带了参数就自动落。**

## 先加载路由契约(只一次,整段复用)

调 `mcp__brain-mcp__team_surface(project=<当前项目>)` —— 一次拿全:**本项目 roster**(项目作用域:只本项目角色 +
共享 core,不是全 30)+ **原生 `kanban_decompose` 的 `system_prompt`**(和 Hermes 落卡时**同一份**)。整段对话复用,别重复拉。
> 这份 roster + prompt 就是路由面:A 用 roster 列树,B 套 `system_prompt` 路由,D 看 roster 里谁能再拆。
> (`team_surface` 不可达时才退到 `team_roster`(role/capability 查询)/ `team_roster(question=…)` 关键词兜底。)

## 按 `$ARGUMENTS` 分三用法

### A. `/team`(无参)→ 看团队
按 division/tier 把本项目角色列成**树**,一句话说每个角色干啥、标出哪些是 orchestrator(能再拆)。

### B. `/team <一句话目标>` → 咨询 + 拆(dry-run,**不落卡**)
**你(Opus)套上面 `team_surface` 给的 `system_prompt`,对 `<目标>` 做拆解/路由** —— 这是原生 decompose 的
**同一份** prompt + roster,只是用我这边更聪明的 Opus 读(免费,白嫖 flat 订阅)。给一个拆解草案:会拆成哪几块、各派给谁。
**把草案讲给我**,然后:
- 我给意见(换角色 / 合并 / 拆分 / 删某块)→ 你在**同一段对话**里改草案(我的意见全在,别丢重说);
- 反复到我满意。**这一步只在对话里,绝不写 board。**

### C. 我说"就这么落 / 落卡" → 真落(**显式门**)
**只有我明确点头**,才调 `mcp__brain-mcp__team_commit(subtasks=[…])` 把**最终定稿**落成卡(大脑单写者,ADR 0009),
assignee 用我们对话里定的。落完一句话回我:落了哪几张卡(id)+ 哪个板。之后走 dispatcher → bridge → `/work`。

### D. `/team <role>` → 进子 profile(递归)
起 `@<role>` subagent(它 roster 定义的窄身份 / 最小工具)。
- **若它是 orchestrator**(roster 里该角色有 team_commit 能力)→ 在它里面可以再 `/team`(咨询它的子树)/ 再落卡,
  **递归往下、深度无限**(= Hermes 看板 orchestrator 链)。子树落的卡和顶层一视同仁,落同一块 board。
- **若它是 leaf 执行角色**(无 team_commit)→ 只能干活,不能再拆。

## 规则
- **规划在对话里(共享上下文)· 执行才下放 subagent**:落卡后由 `/work` 起角色 subagent 干,**不在本对话里执行**。
- 路由/拆解**永远复用原生契约**(`team_surface` 给原生 prompt+roster)——你只是用更聪明的 Opus 读**同一份**;
  编排单写者仍是脑(ADR 0009)。**改 roster 描述/原生 prompt → Hermes 和这里同时变(定义即一致)。**
- 撞 7 硬门的活,落卡时标清;执行时 `/work` 会停等我 YES。
- 这是源头②的统一入口;`/track` 已并入(轻量 park 一张卡 = `/team <一句话>` 直接确认落)。
