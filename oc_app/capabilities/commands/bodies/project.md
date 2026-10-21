---
description: "管理 Project 树、Tag、Resource 与可选 Workspace 绑定"
argument-hint: "[list | <project> | new <描述> | update <project> <变更> | bind <project> | sync | check]"
oc:
  schema: oc.entrypoint/1
  ref: entrypoint://oc/project
  requirements:
    profiles: []
    operations:
    - oc-app://tool/project/create-project
    - oc-app://tool/project/update-project
    - oc-app://tool/project/issue-project-binding
    resources: [project://index]
---

> Project 是唯一的嵌套内容/工作容器。Resource 是 Project 树中的页面或文件；Tag 是惰性分类。Task 仍由 `/work` 管理。

# /project — Project 树入口

- `/project`、`/project list`：按 `parent` 展示 Project 树，可按 Tag 过滤。
- `/project <slug>`：查看身份、父 Project、Tag、状态、Resource 和可选 Workspace。
- `/project new <描述>`：创建 Project；不强制绑定本地目录。
- `/project update <slug> <变更>`：按 revision 更新 `title`、`description`、`parent` 或 `tags`。
- `/project bind <slug>`：确实需要本地代码/自动执行时绑定 Workspace。
- `/project sync`：刷新当前目录已有绑定。
- `/project check`：检查父引用、循环、归档父项、Tag 格式和不可读 Resource。

## 创建或更新

先读 `project://index`，起草 `slug`、`title`、`description`、可选 `parent` 与排序去重的 `tags`。Tag 不产生自动行为；不要借 Tag 隐式绑定 Skill、Team、Policy 或定时任务。

展示完整草案并等用户确认。新建调用 `project/create-project`；更新先回读 revision，再调用 `project/update-project`。`exposure` 不通过这两个工具随意修改。

Goal、Area、Memory 或 Knowledge 需求都不要创建平行对象：需要结构时用父 Project，需要分类时用 Tag，需要正文和约束时写 Project Resource。Notebook 本轮仍是独立的人类阅读与思考入口。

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

在 one-creator repo 内运行 Project domain、repository、resource 与 tree-cutover 检查；其他目录只做 `project://index` 的轻量一致性检查并说明覆盖范围。
