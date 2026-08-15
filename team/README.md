# team/ — 我的 agent 天团(team-as-code)

> 🧭 **架构/现状以设计文档为准**:[`../docs/design/team-layout.md`](../docs/design/team-layout.md)(顶层目录设计)+
> [`team-roster.md`](../docs/design/team-roster.md)/[`team-paradigm.md`](../docs/design/team-paradigm.md)(概念模型)。
> 本 README = 该子系统的**操作面**(目录/用法);架构真相不在这里复述(ADR-0030)。
<!-- design-ref: team-layout -->

一处声明 + 版本化 + 一眼看清整个团队的能力集,迁移环境一条命令重建。

## 组织公理(新文件先问它属于哪一层)

> **team/ = 一份声明源(core),被确定性编译器投影(materialize),被 team-builder 治理(team-ops),被验证(eval)。**
> 声明 → `core/` · Team 专属编译 → `materialize/` · team-builder 治理动作 → `team-ops/` · 交付物验证 → `eval/`。
> OC 客户端与 bundle 运输已归顶层 [`distribution/`](../distribution/README.md)；Team 只提供声明和编译输入。
> **答不出 = 不属于 team**:运行时(意图/squad/bridge worker/reflux 闭环)→ `brain-mcp/`;底座 → infra;外部件 → `reference/`。
> **永远不再有名叫 `scripts` 的筐。**

## 目录

```
team/
├── core/            ① 源:唯一手写真相源
│   ├── roster.yaml(+schema)   名册:有哪些角色 + 配装(labels/descriptor/bind)
│   ├── roles/<role>.md         角色身份 SOUL(物化成原生 profile 的 SOUL.md)
│   ├── skills/<name>.md         OC 自建 SKILL.md 本体
│   └── roster.example.yaml      roster v2 样例
├── materialize/     ② 确定性编译器:core → 运行的手(无 agent;机器/CI 跑)
│   ├── resolve/     解析:roster_resolver(selector/绑定/双渲染)+ oc_paths(brain-mcp 也 import)
│   ├── check/       校验闸:validate_roster + check_doc_drift(声明↔现实漂移即红)
│   ├── assemble/    组装平台无关 IR:manifest(+schema)
│   ├── render/      per-hand 后端(加手=加子目录):dispatch.sh + projector + hands.yaml + hooks.yaml +
│   │                  cc/ codex/ hermes/(gen-profiles)+ commands/(命令 spec)+ plugins.py
│   ├── install/     过渡期 Team/Hermes apply 实现:install-team.sh + oc-init.sh
│   └── views/       派生只读视图:gen-team / gen-portal-view / gen-roster-view / gen-handoff-roles
├── team-ops/        ③ 治理:team-builder agent 的 9 步生命链路 + 治理闭环(经 team-ops-mcp)
│   ├── pipeline/    discover→evaluate→vet→ingest→apply(ingest = 反向摄取 promote/reverse-import)
│   ├── measure/     路由遥测 / 混淆矩阵 / checkup / methodology
│   ├── recommend/   咨询/推荐引擎:equip(/team equip)+ resource_pk
│   └── mcp/         team-ops-mcp:把 pipeline 暴露成 typed 工具
├── eval/            ④ 验证:交付物独立真值核验(validators:dev/qa/security/mongolist)
├── reference/       外部 OSS(submodule,只挖不跑)
├── docs/            操作面文档(routing.md · HANDS.md)
└── .gen/            ★生成物(勿手编):TEAM.md · portal.json · roster.v1.json · profiles/ · agent-cards/
```

> 读法:`core → materialize → team-ops → eval`,即「声明 → 物化到手 → 治理演化 → 验证」。
> materialize 内部是一条流水线:`resolve → check → assemble → render → install`(+views 旁路)。

## 用法

```bash
# 重建/同步团队到运行时(容器内;-u hermes 免 chown):
docker compose exec -u hermes hermes-agent bash /one-creator/team/materialize/install/install-team.sh        # 默认 core tier
docker compose exec -u hermes hermes-agent bash /one-creator/team/materialize/install/install-team.sh --all  # 含 optional

# 改完 roles/<role>.md 或 roster.yaml 后重生成全景:
bash team/materialize/views/gen-team.sh        # → .gen/TEAM.md(+ roster.v1.json + portal.json)
```

## 加一个新角色(source 端就两处)

```bash
# 1) 写人格:core/roles/<role>.md(就一个文件 = SOUL/身份)。可拷相近角色起步:
cp team/core/roles/dev.md team/core/roles/<role>.md && $EDITOR team/core/roles/<role>.md

# 2) core/roster.yaml 的 roles: 下加一行(labels 硬轴 hand/project 必显式;description=唯一路由面):
#    - name: <role>
#      labels: { hand: claude-code, project: "*", division: <div>, tier: optional, autonomy: autonomous }
#      description: "干什么;【交付物】… ;【不做】…"
#      bind: [ { skill: <skill> }, { cc-plugin: <plugin> } ]

# 3) 装 + 重生成全景:
docker compose exec -u hermes hermes-agent bash /one-creator/team/materialize/install/install-team.sh --all
bash team/materialize/views/gen-team.sh
```

`config.overrides`/`distribution`/分发样板**不用手写** —— `install-team.sh` 先跑 `materialize/render/hermes/gen-profiles.py`
(经 `materialize/assemble/manifest.py` IR)从 core 展开成 `.gen/profiles/<role>/`,再单向 git→机器。

## 边界(与 brain-mcp / capability 的缝)

- **team/** = 设计时 as-code(声明 + 编译 + 治理 + 验证)。
- **能力目录** = `team/core/catalog.yaml` 登记 skill/mcp/cc-plugin/command/hook(122 条),
  Team 只通过 roster bindings 选择和分发这些能力。
- **brain-mcp/** = 运行时:手经 MCP 调的意图(work/team/squad/learn/recall)+ 运行态(squad/projects/bridge worker)+ **学习闭环本体(reflux)**。
- **共享缝**:brain-mcp `import materialize/resolve/roster_resolver` 读 `core/roster.yaml` —— team 是源、brain 是消费者。

## 迁移新机
`git clone` → `git submodule update --init team/reference/*` → `materialize/install/install-team.sh` → 能力齐活;
记忆/sessions 从 0 或从 oc-brain-bus 备份恢复。**能力(team/,可复现)与记忆(notebook,累积态)解耦、各自一个 git 仓。**

面向用户的 `curl | sh`、`oc join/sync` 与 bundle 构建入口以顶层 `distribution/` 为准；上面的
`install-team.sh` 是尚未抽离的 Team/Hermes apply 实现，不再承载产品入口所有权。
