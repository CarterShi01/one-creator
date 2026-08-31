---
description: "团队统一前门：查看 Profile、咨询谁来做、议事与声明 DraftDecision"
argument-hint: "[<问题> | discuss <议题>]"
oc:
  schema: oc.entrypoint/1
  ref: entrypoint://oc/team
  requirements:
    profiles: []
    operations:
    - oc-app://tool/team/ops/inspect/scope-roster
    - oc-app://tool/team/ops/inspect/list-roster
    - oc-app://tool/team/ops/inspect/list-resources
    - oc-app://tool/team/ops/govern/list-drafts
    - oc-app://tool/team/ops/govern/get-draft
    - oc-app://tool/team/ops/govern/decide-draft
    resources: []
---

# /team — 团队声明与咨询

`/team` 管“谁来做、会什么、使用哪类 Hand”。Task、依赖图和 assignee 归 `/work`；自动 Task 的
selector、Lane 与 Agent 领取范围归 Cockpit 运行中心的 Project Automation Policy。

## 无参数：查看团队

调用 `team/ops/inspect/list-roster` 和 `team/ops/inspect/list-hands`，按 division 展示 Profile、首选 Hand、fallback Hand
与一句话职责。Profile 由 OC App live 提供，不需要按项目安装，也不存在 Squad enable/disable。

## 带问题：团队咨询

使用 `team/ops/inspect/scope-roster`、`list-roster` 和 `list-resources` 回答“谁适合做”“缺什么角色或能力”。
只读咨询不修改 Task 或自动化政策；用户要落工作时转 `/work`，要设置自动领取时指向运行中心。

## `discuss <议题>`：议事

召集多个 Profile 围绕开放问题讨论，收敛为“共识、分歧、建议”；不自动创建 Task。用户确认要执行后
再经 `/do` 或 `/work plan` 落地。

## Team draft

需要永久增加、修改或下线 Profile/Skill 时创建 Team draft。决策前用 `team/ops/govern/get-draft` 展示完整内容；
创始人确认后调用 `team/ops/govern/decide-draft`。批准只授权后续 PR，不在运行时直接改声明。

## 规则

- 普通目标优先 `/do`，显式团队问题才使用 `/team`。
- Team selector 是对 Profile 声明的查询/路由谓词；Automation Policy 可复用它，但 placement selector
  只选择 Host/workspace，两者不可混用。
- 不提供 `/team enable|disable`；旧 Squad 文件和本地缓存只作为退役数据，由卸载器清理。
