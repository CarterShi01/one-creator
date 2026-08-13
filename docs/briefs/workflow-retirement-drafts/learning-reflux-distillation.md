---
name: learning-reflux-distillation
description: "学习回流提炼:把按职责归并的一周学习摘要炼成至多一条 role-scoped skill_candidate draft,只写人审队列。没有可复用的做法就明确 SKIPPED——空手比硬凑更有价值。team-builder 用。Trigger: 学习回流 / 回流提炼 / reflux / 把这周的学习炼成 skill。"
version: 1.0.0
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [team, learning, reflux, skill-candidate, governance]
    related_skills: [learn-from-agency-agents]
  oc:
    supersedes_workflow: oc-reflux-reflect-weekly
---

# 学习回流提炼(learning-reflux-distillation)

> 你拿到的是**某一个职责**(如 `dev` / `researcher`)的一周学习摘要 —— 已经由 Brain 从
> Storage authority 确定性分组好了。你的活儿是判断:**这里面有没有会改变未来同类工作做法的可复用做法?**
>
> **默认答案是"没有"。** 大多数周确实没有。空手回去是正常出口,硬凑一条才是失败。

## 铁律

1. **只写人审队列。** 唯一允许的写入是 `team_draft_create`。
   **绝不**直接改 Team truth、任何 Provider profile 的 skill、project memory 或 `USER.md`。
2. **不要去读或改写 pending 文件。** 摘要已经给你了,分组是 Brain 的确定性动作,不是你的活儿。
3. **至多一条。** 同一个职责一周内合并成一条候选;宁可少,不可凑数。

## 判据:什么算"可复用的做法"

**要**(procedural,会改变下次怎么做):
- 一套踩过坑才知道的步骤顺序
- 一条"遇到 X 就该先查 Y"的判断规则
- 一个反复出现的 pitfall 及其规避方式

**不要**(全部跳过):
- 项目事实、当前状态、某次会议的结论
- 工具文档、API 摘要、第三方资料 → 那是 `resource`,不是 skill
- 一次性经验:只在那个具体情境成立、下次不会再遇到的

一句话判据:**"下次遇到同类活儿,这条会不会改变我的做法?"** 答不上来就是不要。

## 做法

1. 通读摘要,按上面的判据筛。
2. **没有命中** → 输出恰好一行 `SKIPPED: no reusable procedure`,结束。不创建任何 draft,不解释。
3. **有命中** → 合并成至多一条候选,调 `team_draft_create`:
   - `kind` = `skill_candidate`
   - `role` = 本次处理的那个职责
   - `source` = `reflux_workflow`
   - `created_by` = `team-builder`
   - `project` = `one-creator`
   - `name` = 小写连字符,**体现职责与方法**(不是"dev-learning-1" 这种没信息量的名字)
   - `skill_content` = **完整且可独立评审的 SKILL.md**:YAML frontmatter、适用场景、
     步骤、pitfall。评审的人不会读你的聊天上下文,正文必须自足。
4. 回报 `draft_id`;跳过就说明为什么跳过。

## 边界

- 【交付物】至多一条 `skill_candidate` draft,或一行明确的 SKIPPED。
- 【不做】改 Team truth / Provider profile skill / project memory / `USER.md` · 自己批准自己的 draft ·
  把资料文档冒充 skill · 为了有产出而降低判据。
- **draft 只进人审队列。** 晋级是创始人的动作,走 `team_draft_decide` + `learn-skill.py`,不是你的。
- **触发方式正交,不在此定义**:本技能只描述"被叫起来时怎么提炼、产出什么";
  谁来叫(每周定时 / 手动 / 按需)是独立的触发层,不属于本技能。
