---
id: "0026"
title: "设计文档纳入记录标准成第一类:install 同时 scaffold docs/design/ + schema/CI(决策 diff 与设计 integral 一对)"
status: accepted
date: 2026-06-18
deciders: [founder, architect]
tags: [process, governance, docs-as-code]
decision: "把设计文档(integral)提升为 adr/ 记录标准的第一类公民,与 ADR(diff)成对:新增 design-doc.schema.json + 索引/章节模板;install-records.sh 同时 scaffold docs/design/;validate-adr.py + CI 校验设计文档 frontmatter 并保留 ADR↔章节双向 provenance。目录名保留 adr/(不改名),作为显式取舍记录。"
why: "此前 adr/ 是真第一类标准(声明→install→runtime),但只覆盖 ADR;而设计文档——按 ADR-0022/0023 反而是更重要的『当前状态单一真相源』——没有 schema/模板/install,只作为 ADR provenance 链的另一端被读。后果:install 进项目只得决策半边,validator 的 design_refs 检查会指向 install 从未创建的 docs/design/。补齐 integral 半边,让『决策溯源 = diff + integral 一对』整体成为第一类概念。"
design_refs: ["README"]
related_to: ["0022", "0023"]
superseded_by: null
---

# 0026. 设计文档纳入记录标准成第一类(决策 diff 与设计 integral 一对)

> **一句话(Y-statement)**:在 `adr/` 已是第一类 install→runtime 标准、但只覆盖 ADR(diff)、
> 而 ADR-0022/0023 已把设计文档(integral)定为更重要的"当前状态真相源"的背景下,面对
> "install 进项目只得决策半边、design_refs 校验指向 install 从没建过的 `docs/design/`"的半标准缺口,
> 我们决定**把设计文档提升为同一标准的第一类半边**(schema + 模板 + install scaffold + CI),
> 放弃"设计文档只当 ADR provenance 的被动一端"和"另起一个顶级 `design/` 标准",
> 以达成"决策溯源 = diff + integral 一对"整体第一类、install 一次两半齐备,
> 接受 `adr/` 目录名从此略名不副实(已记录,见下)。

## 为什么 / 取舍

ADR-0022 立"设计文档=integral(当前状态真相源)、ADR=diff",ADR-0023 进一步把 ADR 降为按需查的档案。
但标准的**机制**只长在 ADR 半边:`adr/` 有 schema/模板/validator/CI/install,设计文档却只是 `validate-adr.py`
里 `design_refs ↔ adrs` 那段交叉校验的"另一端",**没有自己的声明件**。直接后果:

- `install-records.sh <project>` 只 scaffold `docs/adr/`,**完全不碰 `docs/design/`**;
- 项目装完拿到决策机制,却没有设计文档骨架/schema/模板;
- validator 的正向 `design_refs` 检查会去找 `docs/design/<stem>.md`——install 从没给它建过。

即:**更重要的那半(integral)恰恰是没被标准化、没被 install 的那半。** 一级概念只立起了次要的半边。

| 选项 | 优点 | 缺点 | 取舍 |
|---|---|---|---|
| **A·设计文档纳入 `adr/` 同一标准(选中)** | install 一次两半齐备;两半本就被同一 validator 联合校验;"diff+integral 一对"是同一个第一类概念 | `adr/` 名略窄(已校验设计文档) | **选**:名是 cosmetic,机制对齐现实 |
| B·另起顶级 `design/` 标准 | 名各正其实 | 把"本是一对"的两半拆成两个顶级目录 = 在目录层复刻 ADR-0022 要消的混淆;两个 install、两套 CI | 弃 |
| C·维持现状(设计文档只当 provenance 被动端) | 零改动 | 半标准缺口长期存在,install 产出自相矛盾 | 弃 |

**改名(`adr/`→`records/`/`decisions/`)单列考虑、本次不做**:爆炸半径大(每篇 ADR 互引、`CLAUDE.md`/memory/install 硬编码、CI),且属独立迁移决策,不塞进本 PR。保留 `adr/` 这一业界熟名,在 `README` 显式声明它现在管"ADR + ADR 驱动的设计文档"一对。

## 后果

- **好**:`install-records.sh` 一次落两半——`docs/adr/`(diff)+ `docs/design/`(integral 索引 + 章节模板);
  `design_refs` 校验不再指向 install 没建过的目录;设计文档 frontmatter 进 CI 强制(与 ADR 半边对称)。
- **新增声明件**:`idp-standards/records/schema/design-doc.schema.json`、`idp-standards/records/templates/{design-index,design-chapter}.md`;
  `validate-adr.py` 加设计 frontmatter schema 校验(模板文件按 basename 含 `template` 跳过);
  CI(`idp-standards/records/ci/adr-validate.yml` + 本仓 `.github/workflows/adr-validate.yml`)触发面加 `docs/design/**`。
- **设计文档仍人工精选、不生成**:`gen-adr-index.py` 只管 ADR 索引/横幅;设计索引 `docs/design/README.md` 人工维护(ADR-0022 原则:integral 拼不出,只能精选)。
- **顺手修**:`docs/design/2-interfaces/interfaces.md` 的 `doc:` 由误标 `design-index` 改回 `design`(`design-index` 仅体系索引 README 用)。
- **代价**:`adr/` 目录名略名不副实(已作为显式取舍记录);设计章节多一道 frontmatter 校验。
- **改了哪些设计章节(=`design_refs`)**:`docs/design/README.md`(机制章节补"设计文档 install/schema 化"一段 + 本 ADR 回指)。

> 注:这是**决策档案**,不是现状参考。记录标准**现在**怎么用看 `adr/README.md` 与 `docs/design/README.md`;本文过期会被加历史 banner。
