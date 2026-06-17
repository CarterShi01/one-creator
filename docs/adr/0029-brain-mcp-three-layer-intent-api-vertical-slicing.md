---
id: "0029"
title: "brain-mcp 严格三层 + 纵切意图 API:30 铺平工具 → 12 意图工具,两 persona 条件注册焊死失明"
status: accepted
date: 2026-06-18
decision: "brain-mcp 从 30 个横向铺平工具重构为按能力纵切的 12 个意图工具(work_*/team_*/learn_*/recall_*);写/家务原语下沉 cockpit;两 persona 条件注册让 thin 手只见 9 个执行意图(失明在 wire 上成立)。"
why: "30 工具混了意图/原语/脑侧家务,~16 个裸工具被手直调、绕过 /work·/team·/learn 前门,调用链无纵深;且旧 persona split 漏(手仍有 complete/block/claim/comment)。纵切 + 条件注册把分层从纪律变机制。"
design_refs: ["interaction-alignment"]
deciders: [founder, architect]
consulted: [dev]
informed: [qa, pm]
tags: [architecture, brain-mcp, mcp, layering, capability, persona, single-writer, hand, anti-lock-in]
project: "one-creator"
agent: architect
model: claude-opus-4-8
session: "2026-06-18 brain-mcp 三层纵切重构(30→12 意图工具)"
trigger: "创始人梳理 brain-mcp 对外接口,发现 30 个铺平工具无分层、~16 个裸工具绕过 3 命令前门,要严格三层 + 纵切"
supersedes: null
superseded_by: null
depends_on: ["0009", "0011", "0020", "0021"]
related_to: ["0013", "0016"]
kanban: ""
---

# 0029. brain-mcp 严格三层 + 纵切意图 API

> **Y-statement**:在 brain-mcp 对外暴露 30 个横向铺平工具(意图/原语/脑侧家务混面、~16 个裸工具被手直调、
> 绕过 `/work`·`/team`·`/learn` 前门)的背景下,面对"调用链无纵深、ADR 0011 失明只靠纪律不靠机制"的问题,
> 我们决定**把 L2(brain-mcp)按能力纵切成 12 个意图工具(work_*/team_*/learn_*/recall_*),写/家务原语下沉
> cockpit,两 persona 条件注册**,放弃"保留 30 工具仅靠 call-time `denied()` 守门",以达成手面在 wire 上恰好
> 9 个执行意图(失明=机制不是纪律)、薄复用原生零重实现可 CI 守,接受一次性全量改名 + 200+ 文件爆炸半径的适配成本。

## 为什么 / 取舍

**三层(纵切):** L1 = `/work`·`/team`·`/learn` + 4 hook(外部前门);L2 = brain-mcp 12 意图工具(`work_api`/
`team_api`/`learn_api`/`recall_api`/`cockpit_api`);L3 = Hermes 原生(现有 `kanban_tools`/`team_tools`/`routing`/
`memory_tools`/`notebook_tools`/`reflux`/`housekeeping` 当适配层,函数不动)。**总原则:写/动作经 L1 命令(策展+硬门);
只读 `recall_*` 可直调**(无副作用,hook 也靠它注入)——解掉"中间层只被上层调"对只读的尴尬。

**焊死机制(关键取舍,选 B):**

| | A. 全注册 + call-time `denied()`(旧) | B. 条件注册(选它) |
|---|---|---|
| thin 手 `tools/list` | 仍出现 team_*/原语,调了才被拒 | **恰好 9 意图,降级工具连出现都不出现** |
| 失明 | 靠每工具的 `denied()` 早退(纪律) | persona 干脆不注册 team/cockpit(机制) |
| 可断言 | 难校验"⊆ 9" | **wire 上 `tools/list==HAND_SURFACE` 可 CI 断言** |

**12 意图 + 合并:** work_next/context(+fetch 折附件)/signal/alive/report · team_surface/commit/roster(合并
roster_query+team_manifest+consult)· learn_deposit · recall_memory(合并 search/read/list)/notebook/board。
**`recall_board` persona-aware**:手 `view=mine` 只本人卡(= 旧 my_work);整板视图(list/boards/digest)非
orchestrator 即 `denied` —— 守 ADR 0011 失明(否则合并会反向"开盲")。

**下沉 cockpit(不删,只移出手面):** kanban_complete/block/claim/comment/cancel/sweep · memory_write/ingest_adr。
happy-path 这些不由手碰(complete/block 由 bridge 原生做、手只 work_signal;ADR 0010 不破)。底层 helper 始终在
`kanban_tools`/`memory_tools`/`housekeeping`(bridge/plan/housekeeping 直调,不经 MCP)——移出只是去掉手-MCP 包装。

**薄复用不变量:** 每个 `*_api.py` import L3 适配层、**绝不 import hermes_cli**;`server.py` 退成按 persona 条件
注册的瘦装配器(无 `@mcp.tool`)。`selftest_layering.py`(进 vendor-free CI)守:手面 ⊆ 12 且恰好 9、写原语不在手面、
薄复用不 import hermes_cli、server 瘦装配、命令 spec 引用 ⊆ 对应 persona 面、helper 未被误删、wire 注册集 == 声明面。

## 后果

- **好**:调用链有纵深(L1→L2→L3),手面失明=机制(条件注册,wire 可证:实测 hand=9 / orchestrator=full);
  路由/落卡/学习仍薄复用原生,三处同源不变量 CI 守;写原语+家务收进 cockpit,founder 控制台保留兜底。
- **代价**:一次性全量改名,爆炸半径 = brain-mcp 核心 + 17 selftest + L1 命令/hook + e2e 50 用例 + 活文档 + 5 ADR
  映射指针(分 4 Phase 落,每 Phase vendor-free CI 绿)。`/team` 成为**座舱命令**(team_* cockpit-only :8932),
  远程打工手 :8930 跑 `/team` 得"不在本面"。
- **改了哪些设计章节(`design_refs`)**:`docs/design/interaction-alignment.md §9`(目标态→已落地)。活文档
  `inner-outer-loop-contract.md`/`hermes-orchestration-mechanics.md` + `brain-mcp/README.md` 同步;历史 ADR
  0006/0007/0011/0020/0021 加映射指针(不重写)。
- **后续**:落地在分支 `refactor/brain-mcp-intent-layering`,待 review→merge→**部署时** `docker compose restart
  brain-mcp brain-mcp-orchestrator`(源码只读挂载,无需 rebuild)。e2e audit 既有 DRIFT(CC02/CC08/GV01/GV02
  有目录无实现)是 master 既存债,本次未处理。

> 注:这是**决策档案**,不是现状参考。系统**现在**怎么样看 `docs/design/interaction-alignment.md §9`。
