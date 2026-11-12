---
doc: design
title: "项目绑定与工作目录生命周期"
status: current
summary: "Binding 授权精确目录操作，WorkspaceInstance 记录机器上的目录，ProjectWorkspace 指向项目当前确认的执行位置。"
canon_ref: modules
last_reconciled: "2026-11-12"
---

# 项目绑定与工作目录生命周期

目录不是项目，项目也不是机器。[principal](../glossary.md#principal) 的权限、
机器归属、应用回执和当前目录可用性必须分别成立。
本页细化 [工作系统](work.md) 认领的 workspace 责任。

## 1. 三个模型

| 模型 | 保存的事实 | 不证明什么 |
|---|---|---|
| Project Binding Ticket / Manifest / Receipt | 授权的 Project、Machine、root fingerprint、允许路径和精确应用结果 | 不自动选为执行位置 |
| WorkspaceInstance | 某台机器上的显式观察目录及绑定证据 | 不等于 Project 或 Account |
| ProjectWorkspace | Project 当前选择的机器与目录指针 | 不等于机器当前在线 |

`workspace://<32hex>` 由 machine ref 和规范化路径导出，不把原始路径放进引用。
当前 domain 路径要求以 `/` 开始，禁止 NUL、双斜线和点段；
不能把该合同描述为支持 Windows `C:\...` 工作目录。

## 2. 独立状态轴

WorkspaceInstance：
`verification=observed/bound`，`lifecycle_state=active/revoked`。
bound 必须有 Project；revoked 必须有时间、操作者与原因。

ProjectWorkspace：
`verification=unverified/confirmed`，`lifecycle_state=active/retired`。
confirmed 必须有 root fingerprint；retired 同样要求完整证据。
验证状态、生命周期和机器当前可用性不是一个布尔开关。

## 3. 观察、选择与确认

Client Device 经 `/v1/workspaces/observe` 上报机器目录，使用专用准入。
观察不自动取得项目写权限，也不自动成为项目执行目标。
`set_workspace` 写未确认指针；
`select_workspace` 只接受同项目、bound 且当前 eligible 的实例；
`confirm_workspace` 要求相同 Project、Machine 和 fingerprint 的 applied binding receipt。

`resolve_confirmed` 再次检查 confirmed、active 和当前实例 eligibility。
因此“配置存在”“曾应用绑定”“现在可执行”是三种不同证据。

## 4. 撤销与并发

变更有 expected_revision/CAS 与审计，不能拿过时 UI 快照覆盖目标。
撤销保留可解释的证据，而非删除目录；撤销实例和退役项目指针应分别回读。
项目 administer、infrastructure 管理能力与机器归属都参与服务端检查，
不能只检查当前用户能否看到项目。

## 代码证据

- `oc_app/modules/project/domain/binding.py:1`：精确授权和回执。
- `oc_app/modules/project/domain/workspace.py:1`：状态轴、路径和引用约束。
- `oc_app/modules/project/application/workspace.py:1`：选择、确认、撤销和 eligibility。
- `oc_app/http_api/routes.py:1`：观察与人类工作目录路由。
- `oc_app/tests/check_project_workspace.py:1`：生命周期和授权验证。
