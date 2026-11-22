---
doc: design
title: "Project 与来源核对"
status: current
summary: "Project 组织长期上下文，Reconciliation 将有授权的来源证据转换为可审阅 owner 操作。"
canon_ref: modules
last_reconciled: "2026-11-22"
owns: [project, reconciliation]
---

# Project 与来源核对

Project 是业务组织容器，不是执行目录；
[authority](../glossary.md#authority) 由模块而不是文件或外部 Agent 决定。
[principal](../glossary.md#principal) 的当前授权决定可见项目及可写目标。

## 1. Project 的实际模型

`Project` 含 slug、title、description、parent、types、tags、exposure、status、
owner_ref、revision 和时间字段。
status 是 `active/paused/archived`，exposure 是 `private/public`；
parent 不能指向自己，types 和 tags 要唯一且排序稳定。
这些声明不绕过模块对父树、类型责任与权限的进一步校验。

`parent` 表达结构，Type 关联项目的行为责任，Tag 用于筛选。
创建或移除 Type 都要解析相应 Team Type [Role](../glossary.md#role)，
不能靠删标签式修改绕开项目操作规则。
导航 snapshot/review/commit 是显式公开合同；managed 导航未绑定时返回不可用。

Project 内容和知识提升通过同一公开面访问；
Workspace 绑定是独立的执行位置合同，不是 Project 身份。

项目的决策、约束和依据写在项目内容（资料与长期文档）里；
原「项目意图图」（Project Intent）已在 2026-11 的精简中删除，没有单独的规范图对象。

## 2. Reconciliation

来源只接受上传（selector `upload`）：OC 不读取 Agent 会话，范围有条目预算。
运行保存有界摘要、plan_digest、审阅决定和 owner 操作回执，
不建立第二份完整外部会话库，也不记录「哪些内容已处理过」；同一内容再传一次会得到相同的确定性操作，
批准时目标已存在相同内容即视为完成。

计划中的每项 operation 指向目标 owner；decide/resume 按精确计划应用，
而不是让来源文本直接修改项目或团队。
没有持续同步：同步绑定、覆盖记录和定时落点已在 2026-11 的精简中删除；需要定期更新时由 Agent 自己排程，
每次上传都生成一份待审计划。上传、受审计划和目标应用有各自门禁。

## 代码证据

- `oc_app/modules/project/domain/entities.py:1`：项目模型。
- `oc_app/modules/project/application/service.py:1`：授权、Type 和导航用例。
- `oc_app/modules/project/api/facade.py:1`：项目公开面。
- `oc_app/modules/reconciliation/domain/model.py:1`：来源、范围、计划和运行。
- `oc_app/modules/reconciliation/application/service.py:1`：审阅与应用。
