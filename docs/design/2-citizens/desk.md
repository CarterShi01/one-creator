---
doc: design
title: "Desk 与 Workspace — principal 私有文件和执行工作区"
status: current
domains: [desk]
canon_ref: citizens
owns: [desk]
summary: "Workspace Module 同时拥有 principal 私有 Desk 的文件生命周期和 Project Work Unit 的正文边界；两者都经 Storage Catalog 定位，并在 Application 做 principal/project 授权。"
last_reconciled: "2026-08-25"
---

# Desk 与 Workspace

术语：[Module](../glossary.md#module) · [Project](../glossary.md#project) ·
[Storage](../glossary.md#storage) · [Storage Catalog](../glossary.md#storage-catalog) ·
[Work Unit](../glossary.md#work-unit) · [WorkItem](../glossary.md#workitem) ·
[principal](../glossary.md#principal)

## 它解决什么问题

人需要一个不依附 Project 的私有文件树，WorkItem 又需要一个按 Project 隔离的单期工作目录。
Workspace Module 为两者提供统一的路径安全、并发控制和权限边界，但不会把普通文件内容塞进 Object DB。

## Desk

Desk 地址是 `desk://<principal>/<path>`，物理位置由 Storage Catalog 的 `desk.files` 决定。
`oc_app/modules/workspace/application/service.py:16` 总是从当前 principal 选择 Desk，调用者不能在参数里
指定另一个 owner。

公开操作是 list、stat、read、write、mkdir、move、trash、restore。write 可带 expected etag；move 和
trash 必须带 etag。删除进入 trash，restore 按 trash id 恢复。底层文件原子性与路径边界由
`storage/desk.py` 实现，Workspace adapter 只选择 principal root。

## Work Unit

Work Unit 地址是 `work://<project>/<unit>`。open/read/write/list/archive/harvest 都先验证 project scope；
写文档还校验 doc、tier、owner 和 workitem ref frontmatter。WorkItem、Memory 与 WorkPlan 通过
Workspace API 使用这些能力，不能直接拼本地路径；唯一的本地路径桥只供当前 Kanboard adapter 注入。

Desk 是 principal-owned，Work Unit 是 project/workitem-owned；二者共用文件机制不代表共用业务归属。

实现锚点：`oc_app/modules/workspace/api/facade.py:8`、
`oc_app/modules/workspace/application/service.py:16`、
`oc_app/modules/workspace/adapters/desk.py:9`、`oc_app/capabilities/workspace/role.py:1`。
