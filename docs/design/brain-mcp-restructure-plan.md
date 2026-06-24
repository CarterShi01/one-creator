---
doc: design
title: "brain-mcp 目录重构 — 按层(语义名)组织 + sourcing 入向桥归位"
last_reconciled: "2026-06-25"
status: in-progress
---

# brain-mcp 目录重构 — 实施计划

> **目标**:把 44 个平铺文件按**架构语义**组织成目录(像 MVC,非 l1/l2/l3 层号),可读性=名字即架构;并把 **sourcing(手→脑入向桥)** 从 team-ops 迁入 brain-mcp,与 reflux 合成完整入向桥。

## 目标目录树(纯语义名)
```
brain-mcp/
├── server.py            装配器(按 persona 注册)
├── _paths.py            导入引导:把所有子目录加进 sys.path(沿用 materialize 模式,零 import 重写)
├── gate/                前门:persona · surface(谁看到什么)
├── intent/              手面意图 — 按模式
│   ├── serve/           资源中心(脑→手读):recall · team_read(roster/consult)
│   ├── control/         控制中心(脑统筹+采集):work · dispatch(team_commit)· learn
│   └── cockpit/         座舱专属:cockpit_api · squad_api
├── native/              Hermes 原生适配(手不直碰)— 按资源域
│   ├── kanban/ team/ memory/ notebook/ + anticorruption.py(hermes_native)
├── bridge/              脑侧异步桥(手↔脑)— 按方向
│   ├── dispatch/        出向(脑→手派卡):bridge
│   ├── sourcing/        入向(手→脑采集):reflux · reflux_reflect · 【迁入】reverse-import/promote-learned/learn-skill
│   └── housekeeping/    sweep/digest · lark_notify
├── registry/            project · projects_registry · projects_sync
└── tests/               selftest_*(跨层 layering/contract 在 tests 根)
```

## 导入策略:sys.path-flat 引导(零 import 重写)
- `_paths.py` 把所有子目录加进 `sys.path`;`server.py` + 每个 selftest `import _paths`。
- 模块文件名不变 → `import work_api` 不管搬到哪都解析 → 零 import 重写。唯一例外:team_api 拆成 team_read + dispatch(新名,改 server 注册)。

## 分阶段(每阶段一提交、可回滚、测试绿)
| 阶段 | 内容 | 测试门 |
|---|---|---|
| 0 基线 | 全套绿 + 回滚点 | run-selftests |
| 1 骨架+引导 | 建目录树 + `_paths.py` + server/selftest `import _paths` | 全套绿(no-op) |
| 2 native/ | kanban_tools·plan_tools→kanban;team_tools·routing→team;memory/notebook;hermes_native→anticorruption | selftest_team/memory/projector/hermes_contract |
| 3 bridge/ | bridge→dispatch;housekeeping·tick·lark_notify→housekeeping;reflux·oc-reflux-reflect→sourcing(改 dispatcher spawn + cron 路径)| selftest_bridge/reflux/housekeeping |
| 4 gate/+registry/ | persona·surface→gate;project*→registry(改 install-team 末段 projects_sync 路径)| selftest_persona/project/projects |
| 5 intent/+拆 team_api | recall→serve;work·learn→control;cockpit·squad→cockpit;**拆 team_api→serve/team_read + control/dispatch**;改 server 注册 | selftest_layering + wire thin=9 |
| 6 **sourcing 迁移** | team-ops/pipeline/ingest/{reverse-import,promote-learned,learn-skill}→bridge/sourcing;改调用方(/learn spec·team_apply·cron·learn_api)+ roster_resolver import 路径 | selftest_reflux + validate |
| 7 tests/+CI+README | selftest_*→tests/;改 selftest_layering 路径断言 + run-selftests + CI;写 README 架构图 | 全套回归 |
| 部署 | push→live pull→重启 brain-mcp→wire 实测(9 意图/reflux/dispatch/sourcing)| live |

## team-ops 留下(非手↔脑桥)
discover · evaluate · vet · apply · recommend · routing · checkup。数据真相(roster/resources)仍在 `team/core`,sourcing 只搬机制。
