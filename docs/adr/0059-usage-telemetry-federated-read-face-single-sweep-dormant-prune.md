---
id: "0059"
title: "用量遥测:一信封 + 合流点探头 + 联邦读面(role 自看板/资源自账本)+ 单采集入口 + 休眠修剪机制"
status: accepted
date: 2026-07-03
decision: "把 ADR 0053 起的 usage 从『拼布骨架』收敛成一套一脑N手可扩的机制,四刀全是小刀零推倒:①协议不变(中性信封 {ts,kind,name,hand,outcome,count},metadata-only,append-only JSONL,读时聚合)——从0设计也会选这形状,保留;②探头装在四个合流点不装在资源上(脑内 .usage.json / 手内 OTel / 网关 prometheus / 看板 kanban.db),加一只手=加一个 adapter,协议零改;③★核心修正=联邦读面 api.usage.of(kind,name):role 的使用=派卡=交易,kanban.db 已权威记着,永不进账本(写进=两份真相=漂移),of(role) 联邦读看板;资源的使用=遥测,账本是其家,of(其余) 读账本——统一的是读面不是存储(checkup 现已如此,只是 ad-hoc,正名);④覆盖面声明式:role/skill/mcp 计量,cc-plugin/command/hook『声明不计』(前者物化成 skill 已显形/后二者 plumbing 是设计判断非数据判断),把『没探头』和『声明不计』区分开;⑤三散养 scraper(其中 gateway_scrape 建好从没被调度=死件)收敛成 team-ops/usage/sweep.py 单入口+一条 cron,活性进 doctor 防死件复发。修剪机制存在但休眠:checkup.prune_report(派卡×绑定×激活+声明式休眠规则,零数据诚实输出),建议写 .oc-suggestions(HITL 通道,webui 浮现),绝不自动合/降。canon 新域 usage-telemetry。"
why: "2026-07-03 核实:账本仅 11 条事件(team 还没真用起来,创始人在打磨系统本身),但机制骨架必须先就位、设计好、抽象对,等团队跑起来数据自然来。现状是拼布:协议对但探头三个各自求生(gateway_scrape 建好零调度=死件,又一个『机制存在但没在跑』——正是 ADR 0058 review 才踩的病),role 用量在看板 vs 资源用量在账本两源靠 checkup ad-hoc 拼,覆盖面 cc-plugin/command/hook 是漏掉不是决策。创始人要一套『特别简单、抽象特别好、适合一脑N手』的统一机制:统一协议进统一管线,但 role 不塞进账本(联邦)。此模式(声明→采集→读面→消费,合流点探头借原生账不自建计量)与 team/docs/infra 三次胜绩同构。"
design_refs: ["usage-telemetry"]
deciders: [founder, architect]
consulted: [dev]
informed: [pm, qa, devops]
tags: [architecture, usage-telemetry, popcon, federation, glue-only, team-pruning, observability]
project: "one-creator"
agent: claude-code
model: claude-opus-4-8
session: "2026-07-03 建议4(usage 修剪团队)→ 从0重设计 usage 机制 → 创始人拍板实施"
trigger: "创始人:team 还没真用起来(在打磨系统),但要 usage 机制先存在、设计特别简单抽象特别好、适合一脑N手;问统一协议/统一管线;明说别拘泥当前实现"
supersedes: null
superseded_by: null
depends_on: ["0053", "0055", "0058"]
related_to: ["0051", "0052", "0056", "0025", "0034"]
kanban: ""
---

# 0059. 用量遥测(联邦读面 + 单采集入口 + 休眠修剪)

> **一句话(Y-statement)**:在"usage 协议对但实现拼布(三探头各自求生、gateway_scrape 死件、role/资源两源 ad-hoc 拼、覆盖面有漏)、
> 且账本还基本空(team 未真用)"的背景下,面对"就地补丁 / 推倒重来 / 把已赢三次的声明→采集→读面→消费模式用到 usage"三条路,
> 我们决定**第三条**:一个中性信封(保留)+ 四合流点探头(借各层原生账不自建计量)+ **联邦读面 `api.usage.of(kind,name)`
> (role 自看板/资源自账本,统一读面不统一存储)** + 单采集入口 `sweep.py`(活性进 doctor)+ 声明式覆盖表 + 休眠修剪机制;
> 放弃"把 role 写进账本"(=两份真相=漂移)与"给每个资源装表"(一脑N手下使用天然流经合流点);
> 以达成**加一只手=加一个 adapter 协议零改、找 usage=一扇门、修剪机器就位但只举手不开火、'没探头'与'声明不计'可区分**,
> 接受**~200 行增量 + 一篇 ADR + 三读端改走门**;零推倒重来(现状目录已≈终态,本 ADR = 正名+补三缺件:of/sweep/prune)。

## 为什么 / 取舍

**问题**:ADR 0053 起的 usage 是对的方向、拼布的实现。核实(2026-07-03):账本 11 条事件;`gateway_scrape` 建好**从没被任何东西调度**(死件);
role 用量读看板(`checkup.usage()`)、资源用量读账本(`oc_usage.usage_counts()`),两源靠 checkup 内部 ad-hoc 拼;cc-plugin/command/hook 无探头(漏,非决策)。

| 选项 | 为什么不 |
|---|---|
| A(选中)一信封+合流点探头+联邦读面+单采集+休眠修剪 | — |
| B 就地补丁(单接 gateway_scrape cron) | 治标;死件是"采集三个各自求生"的症状,不收敛下次换个探头再死 |
| C 推倒重来(新计量框架) | 违 glue-only;协议本就对,推倒是浪费;各层原生账(kanban/OTel/.usage.json/prometheus)不该重造 |
| D role 也写进账本(单源统一) | ★两份真相:kanban.db 已权威记每笔派卡,再写账本=漂移病灶。统一在读面即可 |
| E 给每个资源装计量埋点 | 一脑N手下 N×M 爆炸;使用天然流经 4 合流点,探头装合流点 = O(手数) |

**关键洞察(一脑N手)**:所有使用天然流经**四个合流点**,探头装合流点、翻译成中性事件,而非给资源装表。加手 = 那手原生遥测配一个 adapter(open-closed,协议零改)。

## 四定律(机制细节的单一真相源见 design 章节 §)

1. **一信封两事件族**:`{ts,kind,name,hand,outcome,count}`。资源用量族 + 学习漏斗族(deposit/promote…)共享信封、kind 分族、读端按族取(一张纸两栏账,非脏)。
2. **探头装合流点**:脑内 `.usage.json`(镜像 delta)/ 手内 OTel(otel-ingest 服务)/ 网关 prometheus(scrape delta)/ 看板 kanban.db(不 adapter,见 §3)。
3. **联邦读面 `of(kind,name)`**:kind=role → 联邦读看板(kanban 权威,不进账本);其余 → 读账本。**统一读面,不统一存储**(= 联邦引用不吞并,同 system.yaml/记忆分层)。
4. **覆盖声明式**:role/skill/mcp 计量;cc-plugin/command/hook **声明不计**(理由入表);系统 mcp(直连/stdio)不计=底座非可修剪资源。"没探头"与"声明不计"从此可区分。

## 后果

- **好**:加手/加资源协议零改;找 usage 一扇门;修剪机器就位(休眠、只举手);死件病由 doctor 守(采集活性 + 账本新鲜度各一 check);account 覆盖面可声明可审计。
- **代价**:~200 行(of/sweep/prune_report + 覆盖表)+ 三读端(resource_pk/checkup/learning_report)改走 `of`。
- **不做**:合/降的自动执行(永远 HITL,写 suggestions 让创始人裁);role 进账本(联邦);cc-plugin/command/hook 探头(声明不计)。
- **诚实边界**:账本现基本空(team 未真用),prune_report 现输出"全员零活动、机制就绪";机制先在,数据随团队跑起来自然来。
- 改的设计章节:`docs/design/usage-telemetry.md`(canon: usage-telemetry,新域);实施波次在其 §落地。

## Verification

- 核:`of(role, X)` 联邦读看板与 checkup 现值一致;`of(skill, Y)` 读账本;selftest 覆盖 role/资源两路 + 空账本诚实。
- 采集:`sweep.py` 幂等(连跑两次第二次 delta 空);挂 cron 后 doctor 采集活性 check 转绿;历史死件 gateway_scrape 纳入 sweep。
- 修剪:prune_report 零数据输出"机制就绪";造一条派卡 → 对应 role 计数 +1;建议落 `.oc-suggestions` 且不自动执行。
- 回归:resource_pk/checkup/learning_report 改走门后各自 selftest 绿;e2e 绿。
