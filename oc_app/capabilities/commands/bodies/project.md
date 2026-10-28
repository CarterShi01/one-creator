---
description: "管理 Project 树、Type、Tag、Resource 与可选 Workspace 绑定"
argument-hint: "[list | <project> | new <描述> | update <project> <变更> | bind <project> | sync | check]"
oc:
  schema: oc.entrypoint/1
  ref: entrypoint://oc/project
  requirements:
    profiles: []
    operations:
    - oc-app://tool/project/types/resolve
    - oc-app://tool/project/create-project
    - oc-app://tool/project/update-project
    - oc-app://tool/project/issue-project-binding
    resources: [project://index]
---

> Project 是唯一的嵌套内容/工作容器。Type 是必须经过对应 Team Role 的行为契约；Tag 只是惰性分类。Task 仍由 `/work` 管理。

# /project — Project 树与 Type Role 入口

- `/project`、`/project list`：按 `parent` 展示 Project 树，可按 Tag 过滤。
- `/project <slug>`：查看身份、父 Project、Type、Tag、状态、Resource 和可选 Workspace。
- `/project new <描述>`：创建 Project；不强制绑定本地目录。
- `/project update <slug> <变更>`：按 revision 更新 `title`、`description`、`parent`、`types` 或 `tags`。
- `/project bind <slug>`：确实需要本地代码/自动执行时绑定 Workspace。
- `/project sync`：刷新当前目录已有绑定。
- `/project check`：检查父引用、循环、归档父项、Type Role 完整性、Tag 格式和不可读 Resource。

## 创建或更新

先读 `project://index`，起草 `slug`、`title`、`description`、可选 `parent`、排序去重的 `types` 与 `tags`。

Type 与 Tag 不同：

- `types` 是强制行为契约。调用 `project/types/resolve` 解析完整 Type 集；缺一个 Role 就停止写入并报告。
- 对每个 `required_roles[].role_ref` 调用 `contexture_open`，再打开与任务匹配的 Skill。多个 Type 必须全部参与，Agent 不能任选。
- `tags` 只用于筛选和关系描述，不解析 Role、不触发 Skill、Policy、定时任务或隐式写入。
- 解析 Type 也不会自动执行；只有用户要求的动作经确认后才调用 Project owner Tool。

完整执行所打开 Type Skill 的创建/修改方法，展示 Project 与相应 Resource 草案并等用户确认。新建调用 `project/create-project`；更新先回读 revision，再调用 `project/update-project`。`exposure` 不通过这两个工具随意修改。

Goal 与 Area 使用 `types: [goal]` / `types: [area]`，其方法来自 `team/goal` / `team/area`；不要创建平行对象或另找专用命令。Memory、Knowledge 等纯分类仍可使用 Tag；正文和约束写 Project Resource。Notebook 本轮仍是独立的人类阅读与思考入口。

## 可选 Workspace 绑定

只有 Project 需要本地代码目录或自动执行时才绑定：

1. 运行 `~/.local/bin/oc project inspect --root "<选定目录>"`，目录身份字段不得猜测。
2. 展示 Project、canonical root 和完整 BIND 预演，等明确确认。
3. 以确认内容的 canonical JSON sha256 作为 `request_digest` 调 `project/issue-project-binding`。
4. 立即运行 `~/.local/bin/oc project apply --ticket <opaque-ticket> --target <target_id> --root "<选定目录>"`，
   `target_id` 与第 3 步签发时相同；ticket 不显示、不落项目文件。
5. 回读 Project Workspace。结果不确定时复用同一 ticket 恢复，不重新签发。

`apply` 输出 `{"binding", "workspace"}`：

- 退出码 0：按 `workspace.route.state` 说明自动化在哪里跑；带 `proposal` 表示现有自动化目录已不可用，
  问用户是否切换，同意后才按 `proposal` 调 `project/select-project-workspace`。
- 退出码 3：binding 已生效、Workspace 登记失败；按 `workspace.error` 修复后用同一 ticket 重跑。
- `OC gateway does not forward …`：网关落后于 Client，需重新部署网关，Agent 无法自行修复。

`sync` 只用于已有锚；不得直接写 `.oc/project`、`.oc/project.json`、`CLAUDE.md`、`AGENTS.md` 或 `SOUL.md`。

## 校验

在 one-creator repo 内运行 Project domain、repository、resource、Type Role 与 tree-cutover 检查；其他目录只做 `project://index` 和 Type 解析的轻量一致性检查并说明覆盖范围。
