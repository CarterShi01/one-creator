---
description: "装备面:给当前这只手按需配 skill/tool(推荐→装)——不进看板/profile,任务初始化或过程中随时用"
argument-hint: "[<任务/需求>]   (无参=列本 scope 起始推荐)"
surfaces: [cc]   # 物化到哪些手(per-hand;cc 现行,codex 将来)。不进 Hermes(skill/tool 投影是手侧的事)。
---

# /equip — 给当前手装备能力(skill + tool)

进入【装备面】。把这只手做当前活**真正需要的最小 skill/tool 子集**配齐 —— **推荐 → 你确认 → 装**。
和 `/team` 正交:`/team` 是控制面(拆卡→落看板,走脑);`/equip` 是装备面(给**本地这只手**配能力,
**不进看板、不进 profile、不进拆卡推理** —— skill/tool 是 1.5 公民)。

## 用法(`$ARGUMENTS`)

### `/equip <任务/需求>` → 推荐 + 装
1. **推荐**(限本 scope,挑最小子集):
   `python3 team/scripts/advisor.py equip <当前project> <role|-> "<任务>"`
   它从**本 project/role scope 内的候选**里(不是全集 —— 不铺平)挑出做这件事真正需要的 skill/tool,
   每个带理由 + 一句"不必装别的因为…"。**宁少勿多**(装多了拖累推理)。
2. **把推荐讲给我**,我点头/调整(去掉某个 / 加某个,但只能从 scope 候选里加)。
3. **我确认后才装**(默认建议、**绝不静默装**):
   `python3 team/scripts/capability_projector.py --apply <project> [role]`
   投影器按 scope 把选定的 skill/tool 投到当前平台原生位(CC=`.claude/skills/`+`.mcp`;Codex=`.agents/skills/`+`AGENTS.md`);
   ruler 在场则经 ruler,否则 guard 降级(生成草案 + 提示)。

### `/equip`(无参) → 列本 scope 起始推荐
按当前 project scope 列"这项目通常该挂哪些 skill/tool",我选哪些装。

## 时机(两个,都可手动也可自动)
- **任务初始化**:开局配起始集(自动版 = `oc-equip-init` SessionStart hook 给建议)。
- **过程中**:活到一半发现缺能力,随时 `/equip <还要做的事>` 追加(自动版 = `oc-equip-suggest`/`oc-equip-gap` hook 提示)。

## 规则
- **scope 优先,不铺平**:只在本 project/role scope 内推荐/安装;暴露太多工具会拖垮推理(team-ops 体检会告警超阈值)。
- **默认建议不静默装**:auto hook 也只"建议 + 一键确认";高信任 scope 才可设 auto-install。
- **和 /team 交叉引用**:这活若该上看板(多步/要派给别的角色)→ 我会提示你改用 `/team`;`/team` 拆卡时也会提示"这块你还要 /equip X"。
- **不碰 profile/看板/脑**:/equip 只动当前手的本地能力配置;profile 路由/拆卡是 /team 的事。
