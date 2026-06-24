---
id: "0044"
title: "认下 IDP 标准层 + adr/ 正名 records/ + 补 product 根 + CI 只守形"
status: accepted
date: 2026-06-25
decision: "把 OC 那批'声明一次→install→进每项目'的标准件(team/records/workflows)正式认作一个 IDP 标准层(与 runtime 脑分开);把中央模块 adr/ 正名 records/(它管四类记录,ADR 只一类);补 docs/product/ 产品根(PM 拥有,ADR 用 prd_ref 回指当'为什么'锚点);CI 收回到'只守形'(design_refs 回指降 warning,prd_ref 只校验存在);写作劳动落 skill(write-prd/write-design-doc)挂 2 个真相 owner(PM/architect),schema/CI 不进 skill;伞目录名锁定 standards/ 暂不建。"
why: "ADR 与 CC 交流'悬在空中'的根因 = ① 模块名 adr/ 误导(实管四类记录,被当纯决策档喂 LLM 锚定);② 缺产品真相根 —— design/adr/research 求的都是'解',没东西钉住'题',架构 agent 每 session 凭空重发明'为什么'→ 飘移;③ CI 的语义双向硬门(design_refs↔adrs 回指)超出业界常规、必假阳性、劝退写文档。调研证实'一族 skill 共享中央安装标准底座'是业界最成熟模式(ESLint shareable config / Vale styles / Backstage golden path = paved road),OC 只在'agent 当安装器'是新增量。ADR 侧 OC 现有机制已是业界 skill 的超集(不替换,只松 CI);PRD 侧无旧机制可删,纯补缺,采 deanpeters prd-development 8 阶段为蓝本。"
design_refs: ["idp-standards-layer"]
deciders: [founder, architect]
consulted: [pm]
tags: [idp, records, paved-road, prd, product-root, ci-form-only, glue-only, governance, rename]
depends_on: ["0022", "0023", "0026", "0027", "0028", "0034"]
related_to: ["0030", "0042", "0043"]
agent: architect
model: claude-opus-4-8
session: "2026-06-24/25 IDP 标准层设计 + records 正名 + product 根 + CI 收形(业界 paved-road / deanpeters PRD 调研)"
---

# 0044. 认下 IDP 标准层 + adr/ 正名 records/ + 补 product 根 + CI 只守形

> **一句话(Y-statement)**:在「中央模块 `adr/` 实管四类记录却错名为决策、又缺产品真相根、CI 语义硬门误报劝退写文档,导致与 CC 交流'悬在空中'」的处境下,面对「自造一套文档治理 vs 复用业界 paved-road 范式」与「glue-only / 装 vs 跑分层 / CI 只守形」约束,我们决定**把 team/records/workflows 认作 OC 的 IDP 标准层、`adr/` 正名 `records/`、补 `docs/product/` 产品根(ADR 经 `prd_ref` 锚回)、CI 收回只守形、写作落 skill 挂 2 个真相 owner**,放弃「再加文档严格度 / 把 schema 塞进 skill / 建一堆文书子角色」,以达成**决策不再悬空(每条 ADR 锚一个稳定产品真相)+ 名实相符 + 写文档不再跟编译器打架**,接受**一次正名 churn + 多一类 product 记录要维护 + 伞目录 standards/ 推迟**的代价。

## 背景 / 问题

`adr/` 模块实际维护四类工件(经 ADR-0022/0026/0027/0028 演化:design/adr/research),但名字仍叫 ADR,被当"纯决策档"理解并整堆喂 LLM → 锚定。更深的根因:**design/adr/research 全在描述"解(架构)",没有任何工件钉住"题(产品需求)"** —— 架构 agent 写 ADR 的 `why` 时只能凭空重发明产品动机,session 间飘移,这就是"悬在空中"。CI 又有一道 `design_refs↔adrs` 语义双向硬门(accept 却没回指就红),超业界常规、误报频发(README 已删过同类 supersede 双向 CI)。

## 决策(D1–D7)

| # | 决策 |
|---|---|
| D1 | `adr/` → `records/` 正名(管四类记录;`docs/adr/` runtime 不改名;`install-adr.sh`→`install-records.sh`) |
| D2 | 认下 **IDP 标准层**(team/records/workflows = 被装的标准件)与 runtime 脑(在跑)分开:**IDP ⊊ one-creator** |
| D3 | 补 `docs/product/` **产品根**(PM 拥有;一 PRD 一文件 `P-NNNN`);ADR 加 `prd_ref` 回指当"为什么"锚点 |
| D4 | CI **只守形**:`design_refs` 回指硬门 → warning;`prd_ref` 只校验"指向存在",语义交 review |
| D5 | 写作劳动 = **skill**(`write-prd`/`write-design-doc`/`write-adr`)挂 2 个真相 owner(PM/architect);**schema/CI 不进 skill**(共享底座 + repo/CI 绑定) |
| D6 | 分发先 vendor、N≥4 再 reference-by-version（action@tag）；schema 永远 vendor |
| D7 | 伞目录名锁定 `standards/`，**Phase 3 才建** |

## 为什么 / 取舍

- **业界对齐(非臆想)**:"一族 skill 共享中央安装的标准底座" = paved road / golden path,成熟二十年(ESLint shareable config、Vale styles、Backstage `catalog-info.yaml`+scaffolder)。OC 直接抄底座,只在"agent 当安装器"是新增量。详见 `docs/design/idp-standards-layer.md` §2/§9。
- **schema 不进 skill**:被一族 skill 共享 + CI 必须在项目 repo 的 GitHub Actions 跑(大脑侧 skill 装不下)。判别尺:只在 agent 会话内跑→可 bundle;要在 CI/pre-commit 独立跑或被多 skill 共享→独立 installed 模块。
- **2 个真相 owner 不是 5 个文书角色**:文员/裁决/调研是"活动/程序"=skill,不是身份;按真相归属塌缩成 PM(产品)+ architect(解)。skill 攒到需要独立卡队列才升格子角色。
- **删旧前体检(§9.3 对账)**:ADR 侧不删(OC 是业界 skill 超集),只松 CI——砍的是 OC 自造门,不丢任何业界普适 ADR 目标;PRD 侧纯补缺,采 deanpeters 蓝本。

## 后果

- **好**:决策有产品锚点(悬空根因被焊死);名实相符;CI 不再误报劝退;写作劳动可复用、可演进。
- **代价**:一次正名 churn(已做,git 识别为 rename);多一类 product 记录要 PM 维护;`standards/` 伞目录推迟(N≥4 触发)。
- **改了哪些设计章节**:新增 `docs/design/idp-standards-layer.md`(本决策的现状 integral;含 §7 实施计划 + §9 调研对账)。
- **落地**:Phase 1(正名 + CI 收形)+ Phase 2(product 根 + skill)代码已实现并测试通过(端到端 7/7、OC 自身 43/43 green、install 通、validate_roster PASS)。
