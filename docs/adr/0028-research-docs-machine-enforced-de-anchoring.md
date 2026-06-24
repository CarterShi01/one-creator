---
id: "0028"
title: "调研档去锚定上机器牙:research-doc schema + banner-presence lint(L1→L3,补全 ADR-0027)"
status: accepted
date: 2026-06-18
decision: "把调研档(docs/research/)升为 adr/ 记录标准的第三个【被校验的工件类型】:新增 research-doc.schema.json(索引/带 frontmatter 者合 schema)+ validate-adr.py 的 banner-presence lint(每篇调研档正文首部必带 ⚠️ 历史调研档 / 📐 设计深挖)+ CI 触发面加 docs/research/**。但【不】让 install scaffold 空的 docs/research/——调研是涌现的,present 时才校验。"
why: "ADR-0027 给调研档定了第四类身份 + 物理围栏 + banner,但只上了【内容】层的药(手贴 banner),没上让药持久的【强制】层(schema+CI)——而 ADR-0023→0026 给 ADR/设计正是靠机器强制才把去锚定做持久。结果调研档停在 L1(靠人记得贴 banner、靠人记得别落顶层),和它自己『和 ADR 同款纪律』的主张不自洽。本 ADR 补上机器牙:banner 漏贴 / 落错地 / frontmatter 写坏 → CI 红。"
design_refs: ["README"]
deciders: [founder, architect]
tags: [docs, design-system, de-anchoring, research, ci, consistency-as-code]
depends_on: ["0027"]
related_to: ["0022", "0023", "0026"]
agent: architect
model: claude-opus-4-8
session: "2026-06-18 调研档去锚定 L1→L3"
---

# 0028. 调研档去锚定上机器牙(补全 ADR-0027 的 L1→L3)

> **一句话(Y-statement)**:在 ADR-0027 把调研档围栏进 `docs/research/` + banner 但只靠人工纪律(L1)、与 ADR/设计的机器强制(L3)不对称的背景下,面对"banner 可漏贴、调研可落错地、frontmatter 可写坏而无人拦"的缺口,我们决定**给调研档上同一道 validator + CI 的牙**(research-doc schema + banner-presence lint),放弃"继续靠人记得"和"让 install 预铺空 docs/research/",以达成**三类工件去锚定纪律一致地由机器守**,接受**多一个 schema + 一段 lint**的成本。

## 为什么 / 取舍

记录标准此前对三类工件的强制不对称:

| 工件 | 去锚定保证 | 强制等级(本 ADR 前) |
|---|---|---|
| `docs/design/`(现状,唯一真相源) | schema + 双向 provenance | **L3** 机器强制 |
| `docs/adr/`(决策) | schema + 状态链 + gen-index **自动注入** banner | **L3** 机器强制 |
| `docs/research/`(调研) | 手贴 banner + 惯例"别落顶层" | **L1** 靠人记得 |

ADR-0027 自己论证"调研档和 ADR 一个病、上同款药",却只移植了药的内容部分(围栏+banner),漏了让 ADR 的药持久的强制部分。**病(冒充现状锚定思考)的根治靠"机器拦",不靠"人记得"**——这正是 ADR-0023 的教训。本 ADR 把调研档抬到 L3。

**关键设计取舍:研究档是【被校验的工件类型】,不是【被 install 的半边】。**
ADR/设计每个项目 day-one 就有(决策日志 + 现状),所以 install scaffold 它们;调研是**涌现的**(做了调研才有),给空项目预铺一个空 `docs/research/` 是过度工程。所以:install 只**装好 research-doc.schema.json**(`docs/research/` 一旦出现即生效),不创建目录、不预置模板进项目。

| 选项 | 优点 | 缺点 |
|---|---|---|
| **A(选中)schema+banner-lint+CI,不 scaffold 空目录** | 三类工件去锚定一致机器守;调研 present 才校验,无空目录噪声 | 多一个 schema + 一段 lint |
| B 维持 ADR-0027(只手工 banner) | 零改动 | 和自身"同款纪律"主张不自洽;banner 会漏、顶层会重新长草 |
| C 给调研档也强制 frontmatter | 全工件 frontmatter 统一 | 给~16 篇冻结历史档加结构 = churn 大、价值低(它们不该被当 live 读) |

## 落地

- **schema**:`idp-standards/records/schema/research-doc.schema.json`(`doc: research|research-index`、`title`;`adrs`/`last_reconciled` 可选)。调研档**可不带 frontmatter**(冻结历史),带则合 schema;索引 `README.md` 须带(`doc: research-index`,banner 豁免)。
- **banner-presence lint**(`validate-adr.py`,递归 `docs/research/**`):每篇(索引除外)正文首 800 字符须含 `历史调研档` 或 `设计深挖`,否则红。这是 research 版的"去锚定 banner 存在性断言"(对应 ADR 的 gen-index 自动 banner——但 research 无 status 可推,故是存在性检查)。`*template*` 文件跳过。
- **CI**:`idp-standards/records/ci/adr-validate.yml` + 本仓 `.github/workflows/adr-validate.yml` 触发面加 `docs/research/**`;一道门跑三类工件。
- **install**:`install-records.sh` 多 cp 一个 `research-doc.schema.json`,**不** scaffold `docs/research/`。新调研从 `idp-standards/records/templates/research-doc.md` 复制(首行 banner)。
- **模板**:新增 `idp-standards/records/templates/research-doc.md`。

## 影响

- 三类工件的去锚定纪律现在**一致由机器守**:banner 漏贴 / frontmatter 写坏 / 调研落错带坏 frontmatter → CI 红。
- 标准的上层抽象更清晰:`adr/` = "项目知识归位 + 去锚定",对 design(现状)/ adr(决策)/ research(调研)各上一道,守同一条铁律(现状只在 design/)。
- 不变:`docs/research/` 仍人工精选(`gen-adr-index.py` 只管 ADR 索引/横幅);现状仍只在 `docs/design/`。
- CI:`design_refs: ["README"]` ⟷ `docs/design/README.md` frontmatter `adrs` 回指(ADR-0022 provenance 不变量)。

> 注:这是**决策档案**,不是现状参考。记录标准**现在**怎么用看 `adr/README.md`;本文过期会被加历史 banner。
