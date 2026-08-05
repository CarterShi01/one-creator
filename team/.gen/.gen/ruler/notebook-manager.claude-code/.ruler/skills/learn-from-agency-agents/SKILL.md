---
name: learn-from-agency-agents
description: 从 team/reference/agency-agents 挖 division/业务角色、融进 OC roster 的方法(每次学习沉淀于此)。当要扩 OC 团队的 division/业务角色、或参考中国市场营销角色设计时用。
license: MIT
metadata:
  provenance: {derived_from: agency-agents, via: repo-learn}
  hermes:
    tags: [system, team-ops, reference-miner]
---

# learn-from-agency-agents — 从 agency-agents 挖业务组织图

## 源速览
- **mined_for**:面**resource(role)**(232 agent / 17 division 的业务组织图权威源;单面·数据面·自助闭环)。**status**:adopted。**license**:MIT。
- 上游:`github.com/msitarzewski/agency-agents`(镜像 `team/reference/agency-agents/`)。
- 一句话:它是"一人公司该有哪些 division、每个 division 有哪些业务角色"的权威参考——**不是 skill 源、不是方法论源**,是 **roster 设计源**。

## 🔍 搜索方法(怎么在这个 repo 里找)
- **组织约定**:顶层目录 = division(`engineering/ design/ marketing/ paid-media/ sales/ product/ project-management/ testing/ security/ support/ finance/ game-development/ gis/ spatial-computing/ academic/ strategy/ specialized/`)。每个 `.md` = 一个业务角色。
- **agent 文件格式**:frontmatter `name / description / color / emoji / vibe` + `## Identity & Memory` + `## Core Mission` + `## Critical Rules` + `## Deliverables` + `## Workflow` + `## Success Metrics`。**`description` 一行 = 该角色的能力+边界**,最适合直接映成 OC 的路由串。
- **定位手段**:按需求 grep `description:` 行跨 division 找匹配角色(如蒙文/中国 GTM → `grep -rl "小红书\|微信\|知乎\|抖音\|B站\|快手\|视频号\|Douyin\|Xiaohongshu" marketing/`)。`README.md` 顶部有全角色 + "When to Use" 总表,先扫它。
- **噪音/陷阱**:① `specialized/` 是大杂烩(法律/医疗/房产/游戏…),多数与 OC 无关,按需挑;② `game-development/`、`gis/`、`spatial-computing/`、`academic/` 对 OC 当前业务基本无关,跳过;③ 它的角色**极细**(232 个),OC 不要照搬数量——按 team-roster 三铁律"角色多≠好、重叠就合并"收敛。

## 🔗 融合方法(怎么映进 OC team 协议)
- **division → OC `labels.yaml` 的 division 维度**:它的 division 是参考,不是照抄。OC 现有 division(leadership/engineering/product/design/data/domain/gtm/gtm-marketing/gtm-sales/ops-finance/ops-support/strategy/meta/knowledge)。它的 `paid-media`/`sales`/`marketing` → OC 的 `gtm-marketing`/`gtm-sales`;`finance`/`support` → `ops-finance`/`ops-support`。**新增 division 前先问:OC 真有这条业务线吗?** 没有就不加(防 division 爆炸)。
- **agent → OC role**:取它的 `description` 当种子,**重写**成 OC 路由串格式(含【交付物】/【不做】边界,见现有 roster);**不直接拷它的 SOUL**(它的人格/vibe 是它的风格,OC 角色 SOUL 另策展)。
- **命名/去重对齐**:落进 roster 前过 `validate_roster`(card↔string 同源)+ 跟现有角色查混淆(team-ops checkup 混淆矩阵)。它的角色名带 division 前缀(`engineering-sre`),OC 角色名是裸 slug(`sre`)——转换时去前缀、查重名。
- **落点**:role/division 是 roster 变更 → **提 roster 建议(人工评审),team-builder 落 as-code**;不走 skill promote 管道(那是 skill 的路)。带 `metadata.provenance.derived_from: agency-agents`。
- **OC 最对口的部分**:**中国市场营销角色**(小红书/微信公众号/知乎/抖音/B站/快手/视频号/微博/小程序/私域…一大批)——直接喂 OC 的蒙文/中国 GTM division;它还有 `WeChat Mini Program Developer`、`Feishu Integration Developer` 等工程角色,对 OC 飞书链路也对口。

## 📓 沉淀日志(历次学习的决策/坑/映射规则)
- 2026-06-30 首次建档:确认 mined_for=division+business-role(非 skill/方法论);定下"division 参考不照抄、agent→role 重写 description 不拷 SOUL、china-marketing 是最对口部分"三条映射规则;标记 game-dev/gis/spatial/academic 跳过。
- 2026-07-01 四面重构:mined_for 从扁平串 `[division, business-role]` 收敛成面 `[{face: resource, kinds: [role]}]`(ADR 0052 §入向学习四面)。本源单面·数据面·自助闭环,映射规则不变。

## 流程
1. `team/reference/sync-source.sh agency-agents` 刷镜像(或确认已最新)。
2. 按【搜索方法】:先扫 README 总表 → grep `description:` 定位候选 division/角色。
3. 按【融合方法】:division 对齐 OC 维度、agent `description` 重写成 OC 路由串。
4. 落点:提 roster 建议(人工评审)→ team-builder as-code;带 provenance。
5. 把新映射/坑追加进【沉淀日志】。
