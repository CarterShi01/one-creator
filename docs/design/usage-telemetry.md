---
doc: design
title: "用量遥测 — 一信封 + 四合流点探头 + 联邦读面 + 单采集入口 + 休眠修剪(一脑N手)"
status: current
summary: "usage 怎么统一:合流点探头借原生账,role 自看板/资源自账本,一扇门读面"
canon: usage-telemetry
adrs: ["0059", "0053", "0051", "0056"]
last_reconciled: "2026-08-08"
---

# 用量遥测(usage-telemetry)

> **本章 = "OC 怎么统一统计一脑N手下所有资源/角色的使用"的单一真相源。** 决策史 ADR 0059/0053;
> "实际怎么跑"以 `team/materialize/state/oc_usage.py` + 代码为准。**本域 canonical**。

## 0. 一句话

所有使用天然流经**四个合流点**。探头装在合流点、借各层原生账翻译成一个**中性事件信封**;
**role 的使用是交易(看板权威)、资源的使用是遥测(账本是家)** —— 统一在一扇**读面**(`api.usage.of`),不统一存储。
= "声明→采集→读面→消费" 模式(team roster / docs frontmatter / infra system.yaml 已赢三次)第四次用到 usage。

## 1. 四定律

### 定律 1:一个信封,两个事件族
事件 = `{ts, kind, name, hand, outcome, count}`(metadata-only,**绝不记 args/内容**;append-only JSONL,读时聚合)。
两族共享信封、用 `kind` 分族:**资源用量族**(skill/mcp)+ **学习漏斗族**(learn_deposit/reflect_run/skill_candidate/skill_promoted,ADR 0056)。
读端按族取(`usage_counts` 默认排除漏斗族;漏斗读方显式 `kinds=`)。一张纸两栏账,不是脏。

### 定律 2:探头装在合流点,不装在资源上(一脑N手的关键)
一脑N手下,给每个资源装埋点 = N手×M资源 爆炸。但所有使用天然流经**四个合流点**,探头装合流点 = O(手数):

| 合流点 | 原生已记什么 | 探头(adapter) | 现状 |
|---|---|---|---|
| **脑内**(Hermes) | `<home>/**/skills/.usage.json`(use_count/view_count) | `hermes_usage_scrape.py`(镜像 delta) | ✅ |
| **手内**(CC/Codex) | harness 原生遥测(CC=OTel) | `otel-ingest`(compose 服务,收 `claude_code.skill_activated`) | ✅ CC;Codex 待声明后补 |
| **网关**(agentgateway) | prometheus `agentgateway_mcp_requests_total` | `gateway_scrape.py`(counter delta) | ✅ 件在;W2 接入 sweep |
| **看板**(kanban.db) | 每卡 assignee/status/run(权威) | **不 adapter**(见定律 3) | ✅ 权威 |

**加一只新手 = 那手原生遥测配一个 pull-adapter,信封与读面零改**(open-closed,同 ADR 0007 加手=加 adapter)。

### 定律 3:交易面联邦,遥测面入账 —— 统一读面,不统一存储 ★
- **role 的使用 = 派卡 = 交易**,`kanban.db` 已权威记着每一笔(assignee×status)。**再写进账本 = 两份真相 = 漂移病灶 → role 永不进账本。**
- **资源的使用 = 遥测**,没有权威存储,账本(`resource-usage.jsonl`)就是它的家。
- 统一在**读面**:`api.usage.of(kind, name)` —— kind=`role` 联邦读看板(`checkup.usage()` 已如此,本 ADR 正名成公共门),其余读账本。
  消费者(checkup/resource_pk/周报/prune)只认这一扇门,不知底下是两个源。

> = "联邦记忆,引用不吞并" / system.yaml "declared_in 指针不搬家" 在计量层的同构应用。

### 定律 4:覆盖面声明式("没探头" ≠ "不计")
每个 kind 明确判"计量吗、为什么",落码为常量,进本表:

| kind | 计量? | 判据 |
|---|---|---|
| **role** | ✅ 联邦自看板 | 修剪决策的主语 |
| **skill** | ✅ 脑+手两探头 | promote/退役决策靠它 |
| **mcp**(leaf,经网关) | ✅ 网关 scrape | 下线决策 |
| mcp(系统/直连 stdio:serena/github/team-ops) | 🚫 **声明不计** | 底座,非可修剪资源(与 tier:system 咬合) |
| **cc-plugin** | 🚫 **声明不计** | 物化成 CC 内 skill/command,价值已透 skill 激活显形;单独计=重复 |
| **command / hook** | 🚫 **声明不计** | plumbing,全局 4+10 个,去留是设计判断非数据判断 |

## 2. 修剪机制:存在但休眠(建议4)

机器造好、装上膛不开火(团队还没真用,现无数据支撑合/降):
- **`checkup.prune_report`**:每角色一行 = `派卡数(of role)× 绑定资源数(roster)× 激活资源数(of skill/mcp)`,
  加**声明式休眠规则**(如 `90 天零派卡 → 建议 tier:optional`)。零数据时诚实输出"全员零活动,机制就绪"。
- **建议不自动执行**:写进 `.oc-suggestions.json`(team-suggestions HITL 通道,webui 浮现);**合/降永远人裁,机器只举手**。
- **管线自身进 doctor**(ADR 0058):**采集活性** check(`host-cron:sweep.py` —— sweep cron 有没有被调度)防"gateway_scrape 式死件"复发(ADR 0058 review 的教训)。
  ⚠️ **刻意不做"账本新鲜度"check**:打磨期 team 未真用、账本本就几乎不增长(正常非故障),做 mtime 阈值会持续假红;
  "采集在跑"才是真信号,"账本在涨"是团队用起来后的自然结果。

## 3. 组织:分布的身体,集中的骨架

改一件事动几处,只应是 1(判据):改协议→核 1 处;加手→加 1 个 adapter;加消费者→它自己;找 usage→1 扇门。

```
① 核(协议+账本+联邦读面)= 1 模块,唯一真相
   team/materialize/state/oc_usage.py — 信封 · record() · read_events/usage_counts · ★of(kind,name)
   门 = api.usage(ADR 0055,谁都不深捅)
② 采集(探头)= 1 目录 1 入口,身体贴合流点
   team/team-ops/usage/ — ★sweep.py(单入口,幂等,一条 cron)· hermes_usage_scrape · gateway_scrape · otel_ingest(服务)
   部署面归 infra:otel-ingest 服务 + sweep cron 声明进 infra/core/components.yaml,doctor 看活性
③ 埋点(漏斗)= 长在事件发生处,每处 1-3 行,纪律=必经 api.usage.record
   brain-mcp/offline/sourcing/{reflux,oc-reflux-reflect,learn-skill}.py
④ 读端(消费)= 各归业务,全走 ① 的门
   team-ops/checkup.py(+prune_report)· recommend/resource_pk.py · learning_report.py
```

**读写彻底分离**:读端不知探头在、探头不知读端在,中间只有账本 + 门。

## 关键不变量 / 边界
- **role 永不进账本**(看板权威);统一的是 `of()` 读面,不是存储。
- **探头借原生账,不自建计量**(kanban/OTel/.usage.json/prometheus);加手=加 adapter,协议零改。
- **修剪只举手不开火**(HITL,写 suggestions);机器不自动合/降。
- **管线活性进 doctor**:采集/账本任一断,doctor 报——机制存在≠机制在跑。
- **覆盖面声明式**:不计的 kind 是"声明不计"(有判据),不是"忘了做探头"。
