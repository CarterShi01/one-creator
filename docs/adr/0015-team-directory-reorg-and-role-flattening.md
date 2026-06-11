---
id: "0015"
title: "team 目录重组 + role 扁平化(catalog/roles/docs 分层 + 物化时生成样板,学 oh-my-codex)"
status: accepted
date: 2026-06-11
deciders: [founder, architect]
consulted: [dev]
informed: [qa, security]
tags: [architecture, team, directory, refactor, simplification, oh-my-codex]
project: "one-creator"
agent: architect
model: claude-opus-4-8
session: "2026-06-11 team 目录重组会话(参考 oh-my-codex 组织哲学)"
trigger: "team/ 一级目录混 5 种海拔、核心被淹没;参考 oh-my-codex 后定 role=扁平文件、样板物化时生成"
supersedes: null
superseded_by: null
depends_on: ["0014"]
related_to: ["0007", "0012", "0013"]
kanban: ""
---

# 0015. team 目录重组 + role 扁平化

> **Y-statement**:在 team/ 一级目录混了 5 种海拔(核心源/菜单/角色体/脚本/文档/生成物)、`roster` 核心被
> 淹没、且每个角色背着 4 件套(3 个是 roster 重复或可生成)的背景下,参考 **oh-my-codex**(role=一个扁平
> prompt 文件、样板由 `omx setup` 生成、运行态与声明分离、注入宿主用 marker 不吞并),我们决定 **(1) 顶层
> 按功能分层(`roster.yaml` + `roles/` + `catalog/` + `scripts/` + `harness/` + `docs/`),(2) 把每个角色从
> `profiles/<role>/`(4 件套)扁平成 `roles/<role>.md`(只剩人格),(3) 把 `config.overrides`/`distribution`
> 等 Hermes 分发样板改由 `install-team.sh` 物化时从 roster+catalog 生成**,放弃"per-role 手存样板",以达成
> source 端每角色一个 `.md`、核心一眼可见,接受需改动 ~6 个路径消费方 + 重写 install-team 生成逻辑的代价。

## Context and Problem Statement

承 ADR 0014(catalog/assignment 分离)。`ls team/` 仍是 13 个混合海拔项,`roster.yaml` 和生成的 `TEAM.md`、
参考 `reference/` 并排,核心被淹没;且 `profiles/<role>/` 每个背 4 件套,实测 3 个冗余/可生成:
- `config.overrides.yaml`:`toolsets`/`model` 逐字重复 roster;`disabled_toolsets`(16 角色)是真 delta;
  `mcp_servers`(frontend/qa)= `roster.mcp` + `toolhands.yaml` 端点可生成。
- `distribution.yaml`:23 个共用 1 个模板,只 name/desc 变(=roster.name/does)→ 100% 可生成。
- `skills/`:空占位(install 落地目标)。

**oh-my-codex 的组织哲学**(`reference/oh-my-codex`,MIT):role = `prompts/<role>.md` 一个扁平文件;`omx setup`
**生成**脚手架;运行态进 `.omx/`(与声明分离);注入宿主用 `<!-- OMX:START/END -->` marker(adapt 不吞并)。

## Decision Drivers
- **核心收敛**:顶层一眼看出"团队 = roster(谁)+ roles(身份)+ catalog(能力)"。
- **source 零样板**:每角色一个 `.md`,Hermes 分发要件物化时生成(扩 super-team 友好)。
- **不破坏**:install/装机、webui Team 面板、kanban 看板、selftest 全绿。
- **无损**:物化产物(喂给 Hermes 的 config/distribution/SOUL/plugins)迁移前后逐字一致。

## Decision Outcome

**目标结构**:
```
team/
├── README.md
├── roster.yaml ★          # 谁 + 点菜 + (吸收 disabled_toolsets)
├── roles/                 # 角色 = 一个扁平文件(原 profiles/<role>/SOUL.md)
│   ├── dev.md  cto.md … + _HUMAN.md
├── catalog/               # 菜单
│   ├── skills/*.md  plugins.yaml  toolhands.yaml  engines.yaml
├── scripts/               # 物化(从 roster+catalog 生成 Hermes 分发)+ 成本闸
├── harness/cc/            # CC 执行纪律
├── docs/                  # routing.md  HANDS.md
├── eval/  reference/      # 侧置(不动)
└── .gen/TEAM.md           # 生成物移出 source
```

## 影响半径(必须一并适配 —— 已测绘)

**必改代码消费方**:
- `scripts/install-team.sh`:`profiles/`→`roles/<role>.md`;**重写为生成** config(toolsets/model/disabled/mcp_servers)
  + distribution;`plugins.yaml`→`catalog/plugins.yaml`。
- `scripts/project.sh`:`toolhands.yaml`→`catalog/toolhands.yaml`。
- `scripts/gen-team.sh`:`profiles/_HUMAN.md`→`roles/_HUMAN.md`;输出 `TEAM.md`→`.gen/TEAM.md`;头文本。
- `brain-mcp/team_tools.py`:`toolhands.yaml`/`engines.yaml`→`catalog/`。
- `brain-mcp/selftest_multibrain.py`:临时 fixture 写 `engines.yaml`→`catalog/engines.yaml`。
- `vendor/hermes-webui/api/team_routes.py`:`plugins`/`engines`→`catalog/`,`routing`→`docs/`(键名不变→`team.js` 不动)。

**不受影响**:`cc.sh`(读 hermes-home/profiles 运行态)· `gen-handoff-roles.py`(只读 roster)· eval(mirror routing,不读文件)· `team.js`(API 键名不变)。
**文档地图更新**:`README.md` `roster.yaml` 注释 `harness/cc/README.md` `catalog/engines.yaml` config.source。**历史 ADR/docs 不回改**(点时记录;本 ADR 即新布局真相)。

## 回归手段(★ 删任何东西之前先建安全网)

1. **生成器等价证明**:写 `gen_materialization(role)`(从 roster+catalog+SOUL 生成 config/distribution)。**在
   `profiles/` 仍在时**,逐角色对比 `生成结果` vs `现有手写文件`,**23 个空 diff = 生成器无损**——此后才敢删。
2. **selftest 全绿**:team / owns / multibrain / bridge(路径改后仍过)。
3. **gen-team.sh** 重生成 `TEAM.md` 内容不变(除头文本)。
4. **webui**:`node -c team.js` + `team_routes.py` 新路径可读到 5 文件。

## Consequences
- 好:source 端每角色一个 `.md`;核心三件套(roster/roles/catalog)一眼可见;净删 ~46 样板文件 + 23 空目录;
  mcp URL 去重(只存 toolhands)。
- 代价:install-team 生成逻辑重写;~6 路径消费方适配;一次性 git mv 大改动。
- 后续:`disabled_toolsets` 进 roster;扩 super-team 时只写 `roles/<role>.md` + roster 一行。

## Links
- depends_on: 0014(catalog/assignment 分离,本 ADR 的上游)
- related: 0007/0012/0013;参考 `team/reference/oh-my-codex`(MIT)
