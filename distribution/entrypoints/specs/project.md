---
description: "OC 项目域入口:看项目身份/归属/成员/路由面,起草或更新 Project 声明,按需物化到当前手"
argument-hint: "[list | <project> | new <描述> | upsert <project> <变更> | check | materialize <project>]"
oc:
  schema: oc.entrypoint/1
  ref: entrypoint://oc/project
  requirements:
    profiles: []
    operations:
    - domain://project/operation/upsert
    resources:
    - domain://project/resource/index
    - domain://project/resource/project
    - domain://goal/resource/areas
    - domain://goal/resource/goals
# surfaces 退役(flat-artifact-kinds):投哪些手 = capability catalog hand label + capability-matrix。写声明只走 project_upsert,且 exposure 不可由工具写。
---

> `/project` 是显式 Project 域入口。普通“我要做 X”仍进 `/do`;当前轮到我什么仍进 `/next`;
> WorkItem/Card 域操作进 `/work`。

# /project — 项目一等对象

Project 管的是“这件长期对象是谁、归哪个 area/goal、用哪块 board、哪些 hand/member 参与、能否出境”。
按 `$ARGUMENTS` 分派:

- **`/project` / `/project list`** → 看项目名册与当前项目身份(A)
- **`/project <slug>`** → 看一个项目的声明(B)
- **`/project new <描述>`** → 起草一个新 Project 声明(C)
- **`/project upsert <slug> <变更>`** → 更新既有 Project 声明(C)
- **`/project check`** → 校验 Project/Goal 声明一致性(D)
- **`/project materialize <slug> ...`** → 把声明物化到当前手/目录(E)

## 先加载项目真相

1. 优先读 MCP Resources:`project://index`、`project://{project}`、`area://index`、`goal://index`。
2. 需要写 Project 声明时才调用 `project_upsert`。
3. 只有 MCP resource/tool 都不可用、且你确认当前目录就是 one-creator repo 时,才读
   `project/.gen/views/projects.v1.json`、`goal/.gen/views/goals.v1.json` 与对应 `core/*.yaml`。

不要从本地 `project/core` 猜运行态路径、remote、密钥或私域备注。Project 声明层不存这些。

## A. `/project` / `/project list`

读 `project://index`,按 `category → area → slug` 给一屏项目名册:

- 每项显示 `slug` / `title` / `category` / `area` / `goals` / `exposure`。
- 当前 cwd 能解析出项目时,先显示“当前项目 = X”;解析不出就说清楚。
- 同时读 `area://index` / `goal://index`,指出无 area、无 active goal、goal 不存在、项目没有 goal 的缺口。
- 只给下一步入口:`/project <slug>` 查看 · `/project new ...` 建项目 · `/project check` 校验。

## B. `/project <slug>`

读 `project://{slug}`;确认 subject 存在后再读 `project://{slug}/session`,将返回的
`SessionEnvelope` 作为本命令余下流程的 active session context。按 inventory 按需读取,不要在命令侧
复制或重拼 guide/instructions/inventory。然后渲染:

- 身份:`title` / `category` / `division` / `board` / `exposure`
- 注意力链:`area` + `goals`
- 参与面:`members`(如果资源返回了)
- 路由描述:`description`
- 可行动建议:缺字段、goal/area 断链、是否需要物化到当前手

如果找不到,先读 `project://index` 给最接近的 2-3 个候选;不要自动新建。
`list`、无 slug 的查看和新建草案阶段没有已选 Project subject,不得创建假 Context。

## C. `new` / `upsert` — 起草并写 Project 声明

先用 `area://index` 与 `goal://index` 校验可选值,再从用户描述起草:

- `slug`、`title`、`category`、`area`、`description`
- 可选:`division`、`goals`、`members`

红线:

- `area` 是新项目必填;推不出就问一个问题。
- `goals` 如填写,必须引用已存在 active goal;推不出可以先留空,但要明说。
- `exposure` 不能通过 `project_upsert` 写。用户要 public/private 时,解释这是单向门,
  需要创始人在声明文件里显式改并理解 public 后收不回已发布数据。
- 不要把 `local_workdir`、`git_remote`、`remote_host`、`note` 写进 Project 声明。

流程:

1. 摊出草案 YAML 形状,列“会写什么 / 不会写什么”。
2. 等用户明确点头。
3. 先调 `approval_prepare(source="command:/project", confirmation_prefix="project-<slug>", draft_payload=<将传给 project_upsert 的参数对象, 去掉 approval_*>, target_refs=["project://<slug>"])`。
4. 调 `project_upsert(slug=..., description=..., title=..., category=..., division=..., area=..., goals=..., members=..., approval_ref=<approval_prepare.approval_ref>, approval_choice="once", approval_source="command:/project")`。
5. 回读 `project://{slug}` 或提示运行校验,报告最终声明。

`approval_prepare` 会对 `draft_payload` 做稳定归一化并返回 `confirmation_id`。
同一次确认重试才复用同一个 approval;用户改过草案就重新准备 approval。

## D. `/project check`

如果在 one-creator repo 内,运行:

```bash
python3 oc_app/domains/project/ops/generate_declaration_view.py
uv run python oc_app/domains/goal/ops/generate_declaration_view.py
python3 oc_app/domains/project/ops/validate_declarations.py
uv run python oc_app/domains/goal/ops/validate_declarations.py
```

不在 repo 或没有 shell 权限时,用 `project://index` + `area://index` + `goal://index`
做只读一致性检查,并说明这是轻量检查。

## E. `/project materialize <slug>`

这是把 Project 声明投到某只手/某个 workdir 的操作,不是改 Project 身份。

优先在 one-creator repo 里执行:

```bash
python3 distribution/apply/project_context.py <slug> --hand <hand> --workdir <path>
```

如果要带规则,加 `--rules`。缺 hand/path 时按当前执行器和 cwd 推断;推不出就问一个问题。
物化失败不要改声明;把错误原文摘要给用户。
