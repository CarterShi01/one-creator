---
description: "OC 项目域入口:看项目身份/归属/成员/路由面，起草、更新或绑定 Project"
argument-hint: "[list | <project> | new <描述> | upsert <project> <变更> | check | bind <project> | sync]"
oc:
  schema: oc.entrypoint/1
  ref: entrypoint://oc/project
  requirements:
    profiles: []
    operations:
    - oc-app://tool/project/upsert-project
    resources: []
# surfaces 退役(flat-artifact-kinds):投哪些手 = capability catalog hand label + capability-matrix。写声明只走 project/upsert-project,且 exposure 不可由工具写。
---

> `/project` 是显式 Project 域入口。普通“我要做 X”仍进 `/do`;当前轮到我什么仍进 `/next`;
> Project Task 与依赖 DAG 操作进 `/work`。

# /project — 项目一等对象

Project 管的是“这件长期对象是谁、归哪个 area/goal、用哪块 board、哪些 hand/member 参与、能否出境”。
按 `$ARGUMENTS` 分派:

- **`/project` / `/project list`** → 看项目名册与当前项目身份(A)
- **`/project <slug>`** → 看一个项目的声明(B)
- **`/project new <描述>`** → 起草一个新 Project 声明(C)
- **`/project upsert <slug> <变更>`** → 更新既有 Project 声明(C)
- **`/project check`** → 校验 Project/Goal 声明一致性(D)
- **`/project bind <slug>`** → 把已存在 Project 绑定到当前目录(E)
- **`/project sync`** → 用中央最新 revision 刷新当前目录绑定(E)

## 先加载项目真相

1. 优先读 MCP Resources:`project://index`、`project://{project}`、`area://index`、`goal://index`。
2. 需要写 Project 声明时才调用 `contexture_invoke(ref="project/upsert-project", ...)`。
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
- 可行动建议:缺字段、goal/area 断链、是否需要绑定/刷新当前目录

如果找不到,先读 `project://index` 给最接近的 2-3 个候选;不要自动新建。
`list`、无 slug 的查看和新建草案阶段没有已选 Project subject,不得创建假 Context。

## C. `new` / `upsert` — 起草并写 Project 声明

先用 `area://index` 与 `goal://index` 校验可选值,再从用户描述起草:

- `slug`、`title`、`category`、`area`、`description`
- 可选:`division`、`goals`、`members`

红线:

- `area` 是新项目必填;推不出就问一个问题。
- `goals` 如填写,必须引用已存在 active goal;推不出可以先留空,但要明说。
- `exposure` 不能通过 `project/upsert-project` 写。用户要 public/private 时,解释这是单向门,
  需要创始人在声明文件里显式改并理解 public 后收不回已发布数据。
- 不要把 `local_workdir`、`git_remote`、`remote_host`、`note` 写进 Project 声明。

流程:

1. 摊出草案 YAML 形状,列“会写什么 / 不会写什么”。
2. 等用户明确点头。
3. 调 `contexture_invoke(ref="project/upsert-project", arguments={slug, description, title, category, division, area, goals, members, expected_revision})`。
   新建时不传 `expected_revision`，更新时必须传刚读到的 revision；确认由 Contexture 宿主边界统一处理，
   不另传 approval 参数。若网络结果不确定，先回读 Project 并与确认草案逐字段比较，不能盲目重放 upsert。
4. 回读 `project://{slug}` 或提示运行校验,报告最终声明。
5. 如果本轮预演包含“绑定当前目录”，继续走 E 的同一 ticket/manifest/applier 链；Project 创建成功不授权
   Agent 自己补写锚。未选择绑定时只创建中央 Project。

## D. `/project check`

如果在 one-creator repo 内,运行:

```bash
python3 tools/project/generate_declaration_view.py
uv run python oc_app/modules/goal/adapters/declarations/generate_view.py
python3 tools/project/validate_declarations.py
uv run python oc_app/modules/goal/adapters/declarations/validate.py
```

不在 repo 或没有 shell 权限时,用 `project://index` + `area://index` + `goal://index`
做只读一致性检查,并说明这是轻量检查。

## E. `/project bind <slug>` / `/project sync`

两者与 `/adopt` 共用唯一 Project Binding：`bind` 明确关联已有 Project，`sync` 从当前目录最近祖先锚
解析 Project 并刷新中央 revision。不得直接写 `.oc/project`、`.oc/project.json`，不得调用旧 materialize
脚本，也不得修改 `CLAUDE.md`、`AGENTS.md`、`SOUL.md`。

1. 通过已安装 OC Client 的绝对路径运行只读检查：

   ```bash
   ~/.local/bin/oc project inspect --root "$PWD"
   ```

2. 回读 `project/get-project`，展示将绑定的 Project ref/revision、canonical root、旧锚状态和文件 digest。
   `bind` 发现同名/已有不同锚时必须把冲突给用户选；`sync` 的锚不存在或中央 Project 不可读时 fail closed。
3. 展示完整 BIND 预演并等用户确认。确认后，以本轮 review 内容的 canonical digest 作为 `request_digest`，
   调 `project/issue-project-binding`；root fingerprint 与 expected state digest 必须来自第 1 步原样返回，
   machine ref/target id 必须来自已安装 Client descriptor，不能猜。
4. Agent 内部调用：

   ```bash
   ~/.local/bin/oc project apply --ticket <opaque-ticket> --root "$PWD"
   ```

   ticket 不打印给用户、不写项目文件。Client 直连 OC App 拉 immutable manifest、事务落盘并回传 receipt。
5. 回报最终 Project ref/revision。失败时保留 ticket/journal 供相同请求恢复，绝不能用裸 slug fallback。
