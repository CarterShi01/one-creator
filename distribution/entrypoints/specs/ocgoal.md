---
description: "OC 目标域入口:查看 area/goal/focus,审查 Project 与目标链,起草或更新 Goal/Area 声明"
argument-hint: "[areas | goals | focus | goal <slug> | area <slug> | new <目标> | area new <领域> | review | check]"
oc:
  schema: oc.entrypoint/1
  ref: entrypoint://oc/ocgoal
  requirements:
    profiles: []
    operations:
    - domain://goal/operation/upsert
    - domain://goal/operation/area-upsert
    resources:
    - domain://goal/resource/focus
    - domain://goal/resource/areas
    - domain://goal/resource/goals
    - domain://goal/resource/goal
    - domain://goal/resource/area
    - domain://project/resource/index
# surfaces 退役(flat-artifact-kinds):投哪些手 = capability catalog hand label + capability-matrix。注意:这里的 ocgoal 不是 Codex thread goal。
---

> `/ocgoal` 管 OC 自己的 Area/Goal 声明与焦点,不是当前聊天线程的 goal。
> 普通执行目标仍走 `/do`;业务项验收走 `/work` / `/result`。

# /ocgoal — OC 目标一等对象

Area 是注意力预算的分母;Goal 是一个周期内要拿下的结果;Focus 是当前主线与不做什么。
按 `$ARGUMENTS` 分派:

- **`/ocgoal` / `/ocgoal focus`** → 看当前焦点 + active area/goal(A)
- **`/ocgoal areas`** → 看领域与预算(B)
- **`/ocgoal goals`** → 看目标名册(C)
- **`/ocgoal goal <slug>` / `/ocgoal area <slug>`** → 看单个声明(D)
- **`/ocgoal new <描述>`** → 起草或更新 Goal(E)
- **`/ocgoal area new <描述>`** → 起草或更新 Area(F)
- **`/ocgoal review`** → 审查 Project→Area→Goal 链(G)
- **`/ocgoal check`** → 跑声明校验(H)

## 先加载目标真相

1. 优先读 MCP Resources:`goal://focus`、`area://index`、`goal://index`、`project://index`。
2. 需要写 Goal 才调用 `goal_upsert`;需要写 Area 才调用 `area_upsert`。
3. 只有资源/tool 不可用且当前目录是 one-creator repo 时,才读 `oc_app/domains/goal/infrastructure/declaration_data/*.yaml` 与
   `goal/.gen/views/goals.v1.json` 与 `project/.gen/views/projects.v1.json`。

不要调用 Codex 的 `create_goal` / `update_goal` 来改 OC Goal。那两个只管当前对话线程。

## A. `/ocgoal` / `/ocgoal focus`

先读 `goal://focus`,再读 `area://index` 和 `goal://index`:

- 用三行以内说当前 `main_thread`、`week_top`、`not_doing`。
- 列 active areas 的 `budget` 与 `standard`。
- 列 active goals 的 `horizon` 与 `success`。
- 发现 `goal://focus` 不可读时,降级为只展示 areas/goals,并说明 focus 是 founder-only 或未配置。

## B. `/ocgoal areas`

读 `area://index`,按 `status` 分组。每个 area 显示:

- `slug` / `title` / `budget` / `status`
- `why` 一句话
- `standard`
- `objects`

预算总和不是 100 或 active area budget 为 0 时,只提示风险,不要自动改。

## C. `/ocgoal goals`

读 `goal://index`,按 `area` 分组。每个 goal 显示:

- `slug` / `title` / `horizon` / `status`
- `why` 一句话
- `success`

目标过期、无 active project 引用、或 active goal 挂到 archived/paused area 时,标为需要审查。

## D. 单项查看

`/ocgoal goal <slug>` 先读 `goal://{slug}`;确认 subject 存在后再读 `goal://{slug}/session`,
将返回的 `SessionEnvelope` 作为本命令余下流程的 active session context。按 inventory 按需读取,
不要在命令侧复制或重拼 guide/instructions/inventory。`/ocgoal area <slug>` 只读 `area://{slug}`:
Area 不是 Context-enabled host,不得创建假 Context。
找不到时先读 index 给候选,不要自动新建。

## E. `/ocgoal new <描述>` — 起草并写 Goal

从描述中起草:

- `slug`、`title`、`area`、`why`、`horizon`、`success`

红线:

- 新 goal 必须挂到已有 area;推不出就问一个问题。
- `horizon` 必须是 `YYYY-QN` 或 `YYYY-MM-DD`。
- `success` 必须是可判定列表。
- `status` 不可由 `goal_upsert` 写;新 goal 默认 active。要 done/dropped,需要创始人改声明。

流程:先展示草案,等用户明确点头后调用
`approval_prepare(source="command:/ocgoal", confirmation_prefix="goal-<slug>", draft_payload=<将传给 goal_upsert 的参数对象, 去掉 approval_*>, target_refs=["goal://<slug>"])`,
再把返回的三元组传给 `goal_upsert(..., approval_ref=..., approval_choice="once", approval_source="command:/ocgoal")`,
最后回读 `goal://{slug}`。用户改过草案就重新准备 approval。
`approval_prepare` 会对 `draft_payload` 做稳定归一化并返回 `confirmation_id`。

## F. `/ocgoal area new <描述>` — 起草并写 Area

从描述中起草:

- `slug`、`title`、`why`、`standard`、`objects`

红线:

- `budget` 和 `status` 不可由 `area_upsert` 写。新 area 会以 `budget: 0`、`status: paused` 落地。
- 要调整预算或启停 area,必须由创始人在 `oc_app/domains/goal/infrastructure/declaration_data/areas.yaml` 显式改。

流程同 Goal:草案 → 用户确认 →
`approval_prepare(source="command:/ocgoal", confirmation_prefix="area-<slug>", draft_payload=<将传给 area_upsert 的参数对象, 去掉 approval_*>, target_refs=["area://<slug>"])`
→ `area_upsert(..., approval_ref=..., approval_choice="once", approval_source="command:/ocgoal")`
→ 回读 `area://{slug}`。
`approval_prepare` 会对 `draft_payload` 做稳定归一化并返回 `confirmation_id`。

## G. `/ocgoal review`

读 `project://index` + `area://index` + `goal://index`,做四项审查:

- Project 是否都有 area
- Project 的 goals 是否存在且 active
- Active goal 是否至少被一个 active/public-facing project 支撑
- Area budget 与实际项目分布是否明显错位

输出按严重度排:断链 / 过期 / 无承载 / 预算错位。只给建议,不自动写。

## H. `/ocgoal check`

如果在 one-creator repo 内,运行:

```bash
uv run python oc_app/domains/goal/ops/validate_declarations.py
uv run python oc_app/domains/goal/ops/generate_declaration_view.py
python3 oc_app/domains/project/ops/generate_declaration_view.py
python3 oc_app/domains/project/ops/validate_declarations.py
```

不在 repo 或没有 shell 权限时,用资源做轻量检查并说明覆盖范围。
