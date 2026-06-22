---
doc: design
title: "SkillClaw vs OC 学习回流/技能库:对照 + 采纳取舍"
last_reconciled: "2026-06-23"
---

# SkillClaw vs OC —— 对照与采纳取舍

> 评估文档(非已定决策)。源:`team/reference/SkillClaw`(submodule,AMAP-ML/阿里高德,MIT,arXiv 2604.08377)。
> 一句话结论:**SkillClaw 是"技能集体进化 + 共享"系统,不是团队(roster/角色)管理系统。它对标我方的「学习回流(Line B)+ 技能库」,不对标 `team/` 的 roster/路由。可作那一层的候选引擎试点,但有三条红线。**

## 1. 它到底是什么(读码结论)

两件套,只经共享存储相遇:
- **client proxy** —— 拦 `/v1/chat/completions`+`/v1/messages`,记录 session、管本地 `SKILL.md` 库、改 agent 配置指向自己。
- **evolve server** —— 读共享存储的 session → `summarize → aggregate → execute(merge/create)` + `session_judge` + `skill_verifier` + **PRM 质量打分** → 写回库;引擎 `workflow`(固定3段)/ `agent`(openclaw 直接编辑)。

存储 = OSS/S3/**local**/Nacos;格式 = `SKILL.md`(Anthropic 标准);能力 = 多 agent/多设备/多用户 → 一个统一库(去重+互授+回灌)+ `validation worker`(候选→空闲客户端复核→达阈值发布)+ dashboard。~21k LoC。

**它的"team" = 一个 shared group 喂同一个进化库,不是组织结构。**

## 2. 与 OC 的一致处(同频)

| OC | SkillClaw |
|---|---|
| 学习回流 Line B(hook+deposit→reflect→promote) | session→evolve→publish —— **同一思想,它更完整**(去重/PRM 质量分/版本/验证) |
| skill-creator + `SKILL.md` | 同格式 → **天然兼容** |
| 使命:复利 + 不锁死 | 会话经验复利成可移植 `SKILL.md` → 同频 |
| 硬门 / 盖章 | `validated publish`(候选→复核→阈值)≈ HITL 门 |
| 一脑 N 手 + 技能投影 | 多 agent/跨设备共享一个进化库 —— 该理念的**具体机制** |
| `cli-proxy-api` 路由位 | 它的 proxy 链上游 → 可坐在我方 `:8317` **前面**(agents→skillclaw→8317→provider) |

## 3. 可直接拿来用的能力

- **`evolve_server` 的 session→skill 进化管道**(summarize/aggregate/execute/verify + PRM)→ 驱动/替代我方 Line B 尚未建全的 reflect+promote。
- **技能去重 / 质量分 / 版本管理**(`skill_manager`/`prm_scorer`/`nacos_versions`)→ 治"skill 库乱、重复、过时"。
- **跨手/跨设备同步**(`skills pull/push/sync` + 共享存储)→ CC/Codex/Hermes 共享一个进化库。
- **dashboard**(看本地/共享 skill、版本、session 溯源)+ **validation worker**。

## 4. 它取代不了的(`team/` 核心保留)

roster / 角色 / 描述路由(ADR 0033)/ squad / install-team / team-ops-mcp / 治理 —— SkillClaw **完全没有这层**。"取代一部分 `team/`" 只可能是**技能进化/库管理**那部分,**绝不动** roster/role/routing。

## 5. 采纳取舍(决断)+ 三条红线

**建议**:把它当「学习回流 + 技能库」层的**候选引擎试点**,别让它接管配置/路由,别用它的云存储。

- 🔒 **只用 `local` 存储,绝不 Alibaba OSS** —— session 出境 = 撞「核心机绝对私域」安全分区红线。
- ⚠️ **别让它自动改配置** —— 它的 proxy 会重写 `~/.hermes/config.yaml`、`~/.claude`,与 `gen-profiles/install-team` + `cli-proxy-api` **打架**;setup 选 `none`,手动把它 upstream 链到 `:8317`。
- ⚠️ **试点不 all-in** —— 2026-04 才开源(~2 月)、README 营销味重,维护/稳定性未知。

**下一步候选**:① local 存储跑一个最小闭环(喂真实 OC session → 看产出 `SKILL.md` 质量)对比 Line B;② 若达标,把 evolve 管道作为 Line B 的 reflect/promote 实现接进来(引用不吞并:产出落 OC 自己的技能库,不依赖其 proxy/云)。

## 相关
- 学习线现状:[`learning-lines.md`](learning-lines.md) · [`learning-loop.md`](learning-loop.md)
- 参考源:`team/reference/SkillClaw`(submodule)· `team/reference/README.md`(只挖不跑纪律)
