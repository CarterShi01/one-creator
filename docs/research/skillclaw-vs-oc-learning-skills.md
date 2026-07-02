---
doc: research
title: "SkillClaw 评估与结论(现阶段不采纳)"
last_reconciled: "2026-06-23"
---

> ⚠️ **历史调研档(去锚定,无权威)。** SkillClaw 评估快照(结论:现阶段不采纳);现状真相以 docs/design/ 为准。

# SkillClaw 评估与结论 —— 现阶段不采纳

> **结论:现阶段不采纳 SkillClaw。** 它对标的"技能从用法自进化"那一段,**Hermes 原生已覆盖、Hermes 就是这方面专家、OC 也已接上**;再上 = 重复造(违 glue-only)+ 与 Hermes curator 抢同一批 skill 目录(冲突)+ 把记忆/用户模型(护城河)往外交(方向反)。**保留为 `team/reference/` 参考源**,仅在两个触发条件下再议(§6)。
> 源:`team/reference/SkillClaw`(submodule,AMAP-ML/阿里高德,MIT,arXiv 2604.08377)。

## 1. 它是什么(读码结论)

两件套,只经共享存储相遇:
- **client proxy** —— 拦 `/v1/chat/completions`+`/v1/messages`,记录 session、管本地 `SKILL.md` 库、改 agent 配置指向自己。
- **evolve server** —— 读共享存储的 session → `summarize → aggregate → execute(merge/create)` + `session_judge` + `skill_verifier` + **PRM 质量打分** → 写回库;引擎 `workflow`(固定3段)/ `agent`(openclaw 直接编辑)。

存储 = OSS/S3/**local**/Nacos;格式 = `SKILL.md`(Anthropic 标准);能力 = 多 agent/多设备/多用户 → 一个统一库(去重+互授+回灌)+ `validation worker` + dashboard。~21k LoC。**它的"team" = 一个 shared group 喂同一个进化库,不是组织结构。**

## 2. 它对标我方哪一段(精确)

SkillClaw = **自底向上"从用法蒸馏 skill → 候选 → 策展进库"**那一整段 = 我方 **Line B(deposit→reflect→候选)+ promote(候选→资源中心)**,且做得更全(去重/PRM/verify/版本)。**它不对标** team-builder 的"搜现成复用"(自顶向下采购),也不碰 roster/路由(平库,无组织结构)。

```
自动半(SkillClaw 对标)= Line B + promote:usage → 蒸馏/去重/质量/版本 → 进库
治理半(OC 独有,SkillClaw 没有)= team-builder:绑角色/路由 · 体检 · 下线 · 顶向下采购
```

## 3. 关键事实:Hermes 原生自进化已经在跑(不采纳的根据)

live `hermes-home/config.yaml` + cron 实证 —— **自动半其实 Hermes 原生已包办**:

| 件 | 状态(live) |
|---|---|
| 记忆 + 用户模型(护城河) | `memory_enabled: true` · `user_profile_enabled: true` |
| skill 生成(skill_manage) | Line B `oc-reflux-reflect` cron 每周经 `hermes chat` 驱动**原生 skill_manage** |
| skill 治理(curator) | `curator.enabled: true`(168h/周,stale 30d→archive 90d,prune builtins,带备份) |

即 OC 的 Line B 本就是**薄触发**,真活由 **Hermes 原生 skill_manage + curator + memory** 干(有意的"A+旋钮":Hermes 当记忆/技能权威)。

## 4. 为什么不采纳(三条)

1. **重复造**:自动半 Hermes 原生已覆盖,且 NousResearch 的核心就是学习闭环 + 用户模型 —— Hermes 是这方面专家,OC 已接上。再引 SkillClaw 违 glue-only。
2. **治理冲突**:SkillClaw 的 skill 治理会与 **Hermes curator 抢同一批 skill 目录**(两个治理器打架)。
3. **护城河方向反**:记忆/用户模型是 Hermes 护城河;SkillClaw 想接管 proxy + 库 = 把护城河往外交。

## 5. OC 独有、SkillClaw 给不了

roster / 角色 / 描述路由(ADR 0033)/ squad / install-team / team-ops-mcp / 治理 —— 这是 team-builder 那层,SkillClaw 完全没有。

## 6. 触发再议的条件(到了才动,且优先"借模式"非整套采纳)

1. **跨引擎集体进化**:需要 skill 在 CC↔Codex↔Hermes、多设备间**合并去重、互相授粉成一个共享库** —— 这是 Hermes 原生够不到的(它只进化自己 profile 的 skill),也是 SkillClaw **唯一的净增量**。
2. **真实"重复/质量"痛点**:Hermes curator 是**按时间归档**,不主动 merge 重复、不打质量分;若 skill 库真出现重复/低质泛滥,**借 SkillClaw 的 merge + PRM 一个模式**焊进 reflux 即可,不必整套上。

## 相关
- 学习线现状:[`learning-lines.md`](learning-lines.md) · [`learning-loop.md`](learning-loop.md)
- 参考源:`team/reference/SkillClaw`(submodule)· `team/reference/README.md`(只挖不跑纪律)
