---
doc: plan
title: "Project Tree 核心模型瘦身实施计划"
status: complete
owner: architect
created: "2026-10-20"
summary: "按保护性基线、模型与迁移、Resource 能力、协议与 Agent、前端统一、旧代码删除、部署验收的顺序完成 Project Tree 收敛。"
design_ref: project-tree-core-model-detailed-design.md
related:
  - ../adr/0144-project-tree-is-the-single-content-model.md
  - ../runbooks/tenant-access-v2-cutover.md
  - ../runbooks/cockpit-next-system-e2e-review.md
---

# Project Tree 核心模型瘦身实施计划

## 0. 完成定义

完成不是“Project 加了 tags”，而是同时满足：

```text
Project parent/tags authority
+ Area/Goal/Memory data equivalence
+ one Project Resource API
+ one Project/Resource UI
+ Memory feature parity
+ Goal/Area/Memory old writers retired
+ Notebook unchanged
+ offline + deployed online verification
```

必须证明删除后代码量和概念入口下降，并证明以下能力没有丢失：长期 Memory list/search/read/append、ADR ingest、
Task Context list/read、Project 六文种、Knowledge Promotion、Goal/Area 原始内容、Project Workspace/Task/Intent、
Authorization 隔离、Notebook source/capture/agent。

## 1. 实施纪律

1. 先写决策、详细设计、迁移不变量与失败测试，再动运行权威。
2. 每一波独立通过 Gate；数据切换前必须有 dry-run、备份、digest 和幂等重跑。
3. `docs/design/` 只在代码已经达到终态后更新，不把计划冒充现状。
4. 兼容层只能只读且有删除波次；禁止永久双写。
5. parent 不是权限继承，所有安全负例在每一波保留。
6. 标签不绑定自动机制；只做规范化、筛选和显式 Team 建议。
7. Notebook 文件、Authority、Role、HTTP 与前端功能本轮不迁移。
8. 每波检查并保留其他机器的新提交；不覆盖无关工作。
9. 部署按最小服务集合滚动，先迁移验证再切 UI；失败回到上一 release 和未激活数据。
10. 线上验收必须读回真实数据和执行写后读，不能用健康 HTTP 200 代替功能测试。

## 2. Wave 总览

| Wave | 交付 | 退出 Gate |
|---|---|---|
| W0 | 决策、详细设计、基线与清单 | 文档验证；现有 Project/Goal/Memory/Notebook 基线有记录 |
| W1 | Project parent/tags 模型 | fresh/legacy DB、CAS、tag、父链与权限测试通过 |
| W2 | Area/Goal/Project migration | dry-run/apply/verify 幂等；逐字段和正文 digest 对账 |
| W3 | Project Resource API 与 Memory parity | list/search/read/append/ADR/Task Context 正负测试通过 |
| W4 | MCP/HTTP/Panel authority 切换 | 新入口等价；旧写口冻结；无跨 Project 泄漏 |
| W5 | Cockpit Project/Resource 统一 | Goal/Memory 专页退出；项目树、tag、正文与任务可用；Notebook 无回归 |
| W6 | 旧模型与代码删除 | Goal runtime/DTO/projection/导航删除；禁止旧 import/URI 新写入 |
| W7 | 全量验证、迁移演练与文档收口 | Python/TS/build/UI/E2E/docs/migration 全绿；净代码下降可审阅 |
| W8 | 生产部署与线上验收 | 备份、迁移、滚动发布、浏览器/API 实测、日志与回滚探针通过 |

## 3. W0：基线与保护性测试

- 记录当前 commit、worktree、远端状态和依赖物化方式。
- 跑 Project/Goal/Memory/Notebook/Authorization/HTTP/Application root 测试。
- 跑 Panel tests、Cockpit lint/build/UI contract 与相关 E2E contract。
- 盘点 Object DB 行数、Project Context/Goal Context/Memory 元数据和引用种类，不输出正文。
- 增加架构测试：新代码不能从 Project import Goal；Notebook diff 只能是导航引用的必要调整。

Gate：环境依赖失败与行为失败分开记录；所有现有行为有可复现基线。

## 4. W1：Project 模型

1. Project 增加 `parent`、`tags`，删除新写入对 Area/Goal API 的依赖。
2. 领域策略验证 tag 规范化、重复、非法字符、自父级；Application 验证父 Project 存在、非 archived、无环。
3. Repository 继续使用 JSON doc，无需破坏表结构；增加 parent/tag 查询所需索引仅在真实查询证明需要时创建。
4. Create/Update MCP 与 HTTP 接受 parent/tags，不再接受 area/goals/category/division/members。
5. Project list 返回稳定树所需 parent/tags，保持 CAS 与 Authorization。

Gate：纯领域、Repository、Application、父链循环、跨权限和 legacy decode 测试通过。

## 5. W2：显式迁移

新增 `oc_app/bootstrap/project_tree_cutover.py`：

```text
plan    read-only → counts/conflicts/digest
apply   exact approved digest → additive Project + Resource writes
verify  source/target field and content equivalence
activate freeze old writers + marker
status  receipt only, no content
```

迁移顺序：Area → Goal → existing Project metadata → Goal Context → Global Memory ref。Project Memory 不搬物理数据，
只验证新 Project Resource 路由能读到相同 bytes/etag。

Gate：fresh、真实结构副本、冲突、重复执行、故障中断、回滚演练全部通过。

## 6. W3：Project Resource 与 Memory 等价

- 将 memory adapter 的通用检索/追加能力移动到 Project owner 内。
- 新 API 返回规范 Project ref；旧 ref 只在兼容解析器进入，不再写出。
- Project resource search 先取授权 Project 集，再逐 scope 查询。
- Task Context 继续拒绝通过普通 Resource write 绕过 Work lifecycle。
- ADR ingest、去重、标题处理和项目选择行为保持。

等价矩阵：

| 能力 | 原入口 | 新入口 | 必测负例 |
|---|---|---|---|
| 索引 | memory/list | project-resources/list | 不枚举无权限 Project |
| 搜索 | memory/search | project-resources/search | 空查询/超限/跨权限 |
| 读取 | memory/read | project-resources/read | traversal/跨 Project/超预算 |
| 追加 | memory/append | project-resources/append | archived/空正文/ETag 冲突 |
| ADR | memory ingest MCP | project resource ingest | 重复 ADR/错误 Project |
| Task Context | memory task ref | project task resource | 普通写绕过被拒绝 |

## 7. W4：协议与 Agent surface

- Project Role 增加 Resource 子 Role；删除 Goal Role 与 Memory Role 的运行根。
- Application root resources 只公开 Project index/resource metadata。
- HTTP/Panel 切到 `/v1/project-resources/*`。
- `applyIntent(goal|area|memory)` 改为创建/修改 Project 与 Resource；不保留旧专用写口。
- public surface allowlist、MCP role map、capability descriptions 和 handbook 同步。

Gate：Application root、MCP schema、HTTP auth、public surface、Panel contract tests 全绿。

## 8. W5：Cockpit

- Space 导航只保留项目、团队、工作、架构。
- Knowledge 一级入口改为笔记，Notebook source/agent/capture 保持。
- Project 索引改为 parent 树；tag 提供轻量筛选与标识。
- Project 内容页统一展示 Resource collections；Memory、六文种和普通 resources 同树读取。
- Task records 从 Project/Work 进入，不再依赖 Memory 顶层页。
- 删除 GoalIndex/GoalObject/Area 专用布局和 Memory 顶层布局。

Gate：桌面/移动导航、深链恢复、空/错/不可达、键盘与可访问性、Notebook 非回归、旧 URL 重定向通过。

## 9. W6：删除

只有 W2–W5 全绿且线上迁移 rehearsal 通过后才删除：

```text
oc_app/modules/goal/**
oc_app/capabilities/goal/**
oc_app/capabilities/memory/**（通用实现已迁入 Project）
GoalHttpQuery 和旧写 routes
Panel Area/Goal/Memory DTO、reads、projection
Cockpit Goal/Memory 专用 components/styles/queries
Project legacy fields 与交叉 Goal validation
```

旧 `area/goal/focus` 表可先保留为只读迁移证据；物理 drop 另做带备份的维护版本，不为追求代码行数冒数据风险。

## 10. W7：最终验证

至少执行：

- Project/Resource/Work/Authorization/Notebook 全部 Python checks；
- Storage migration、backup/restore、transactions/selftests；
- Panel build + tests；
- Cockpit lint、unit、production build、Storybook、UI contract、a11y；
- E2E J02（Project tree/content）、J03（Work/Task Context）、Notebook、access negative journeys；
- ADR/design/index/schema validators；
- `rg` 禁止旧运行 import/route/nav，允许 migration/evidence/history；
- 变更前后 `cloc`/文件/route/DTO/导航数量对比。

## 11. W8：部署与线上验证

1. 部署前再次 fetch/rebase 审计、工作树审计、数据库与 content store 备份。
2. 在生产数据只读副本执行 `plan` 和 `verify-readability`，人工核对 counts/digest。
3. 暂停 Goal/Memory 旧 writer，执行 approved apply/verify/activate。
4. 先发布 OC App，再 Panel/Cockpit；逐服务探活并观察错误率。
5. 用 Founder 会话完成：Project 树、goal/area tag 项目、原 Memory 搜索与读、追加后读、Task Context、Project 文档、
   Team/Work/Architecture、Notebook source/capture/agent。
6. 检查无 `/v1/goals`、`/v1/areas`、Memory 顶层前端请求；兼容读命中应为零。
7. 记录 release revision、镜像 digest、迁移 receipt、E2E run id、体验 URL、回滚锚与遗留事项。

回滚先切回上一 UI/Panel 与旧只读入口，再恢复应用；数据只做 marker deactivation，不删除已经验证的迁移副本。

## 12. 进度记录

- W0–W6：完成。Project parent/tags、Project Resource、Memory 等价能力、单一 UI 与旧 writer 退役均已落地；
  Notebook 保持独立 authority 且功能合同无回归。
- W7：完成。最终串行 offline gate 68/68 通过，receipt 为
  `.oc/verification/20261022T002457Z-offline/receipt.json`；system E2E 13/13 通过，run 为
  `e2e-20261022002458-8ee1b21a`，清理后残留资源为 0。
- W8：完成。实施 revision `1efb2e9a` 已发布，Web release 为 `20261022T010206Z`；公网首页、
  Panel facade、MCP 401 负例、Handbook 404 负例及真实 Playwright Firefox 登录门验均通过。
- 生产数据复核：6 个 Project 中 4 个带 parent、6 个带 tags；API 返回中 `components` 与 `board`
  均为 0，旧行由 decoder 兼容吞掉并在下次写入清理。
