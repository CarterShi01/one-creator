# 空间文件夹、Work 一级化与导航重组：交接

> 状态：已合入 master，交部署测试机全量路测与发布。
> 决策见 [ADR 0156](../adr/0156-work-is-a-first-class-concept.md)、[ADR 0157](../adr/0157-the-space-is-a-plain-folder.md)；
> 设计见 [设计与实施计划](space-folder-work-and-navigation-design-and-plan.md)。

## 现在的样子

- **导航**：`消息 · Agent · 项目 · 团队 · 工作 · 系统`。「空间」已拆掉；外部 Agent 是 Agent 的子项
  （`agent_view=providers`）；任务派发在工作页（`v=work&work_view=dispatch`）；文件与架构在系统下
  （`system=files`、`system=architecture`）。所有旧链接（`v=map…`、`v=chat`、`ptab=work`、`agent_view=dispatch`）
  都会跳到新位置，95 条路由样例覆盖每一种旧写法。
- **工作**：任务可以不属于项目。任务引用统一为 `work://task/{id}`，上下文在 `content/work/{id}/context`。
  `/v1/work/*` 与 MCP 工具的 `project` 全部可选；`project=none` 只看无项目任务；按任务 ID 的操作不再需要 project。
  无项目任务按租户范围授权。`none` 不能再作为项目 slug。
- **系统 › 文件**：一棵空间树 `projects/ team/ work/`。项目的 notes、resources 可在这里编辑；`project.md`、
  `documents/`、`team/`、`work/` 只读。每个文件和文件夹有历史面板：时间线、差异、按版本恢复。
  工具栏可整包导出（可选包含历史）和导入（先预览，再确认）。本地部署多一个「在文件管理器中打开」。
- **变更记录**：项目文件的每次写入、建目录、移动、删除、恢复都记在空间根下的 `.oc/history/`
  （每天一个 JSONL，旧内容按 SHA-256 存一份）。在 OC 之外改了文件，下次查看该文件历史时补记一条 `external`。
  团队的历史直接读图日志，不复制。
- **框架**：contexture-mcp 2.2.0 新增 `contexture.directory/v1`（目录编码、`select_nodes`、`overlay_directory`、
  `ManagedGraphHost.export_directory / import_directory / provenance`），不含任何 OC 概念。OC 只导出
  「可改且相对种子有变化」的节点；系统 Role 与产品默认内容不离开图。团队导入是一次普通 reconcile 事务，
  创始人确认即提交并发布，锁定节点照样拒绝。

## 数据与兼容

- 迁移 `work.planning.v2`、`work.tasks.v2` 以表重建方式把 project 改为可空，**保留全部行与 ID 计数器**，不删数据。
- 旧任务引用（`kanban://…`、`project://…/work/tasks/…`）不再被接受（clean-cut，现有任务按测试数据处理）。
  旧位置 `content/projects/{p}/work/tasks/` 下的上下文文件**没有搬迁也没有删除**，新代码不再读取它们。
- 本地部署新增环境变量 `OC_SPACE_FOLDER_LOCAL=1`（私有云为 `0`），只决定是否向客户端给出本机路径。

## 提交

| 仓库 | 提交 | 内容 |
|---|---|---|
| contexture-mcp | `56fcaa4` | 2.2.0：目录形态、选择器、overlay、provenance（R15） |
| one-creator | `deca50ac` | ADR 0156/0157 与设计 |
| | `261d6d5b` `af4176ea` `30fbdf5d` | Work 一级化：存储、迁移、授权、租约、MCP、文档 |
| | `d5522425` `13290180` | 空间模块：浏览、变更记录、恢复、导出导入、task.md |
| | `f80b1ff1` … `dcb0b510` | 前端：导航、工作页、文件页、共享历史组件、openPath |
| | `07f6556f` `cbebe630` | `project=none` 派发视图；桌面代理放宽空间归档上限；锁定 Contexture 2.2.0 |

## 本机已验证

- contexture 全量 `pytest`：2775 passed；ruff、pyright（除本机缺 starlette 的环境项）、porting 清单检查通过。
- OC 全部 `check_*`/`test_*`（137 个模块）：失败集合与未改动的 master 完全相同（9 个，均为既有：
  `check_resident_surface`、`check_single_facade_host` 路由计数、两个 expertcompose 外部冒烟、
  `test_architecture_instruction_reviews`、`test_graph_http`、两个 reconciliation、
  `test_runtime_instruction_reviews_native` 需 `OC_RUNTIME_REVIEW_NATIVE_STORAGE`），失败输出逐行一致。
- 新增：`check_space`（浏览、历史、外部修改、恢复、导出导入、HTTP）、`test_graph_managed` 团队文件夹用例、
  Work 无项目任务的 HTTP/MCP/授权/租约/迁移用例。
- `deployment.tests.test_native_runtime`、`check_product_staging`、`selftest_source_manager`、`uv lock --check` 通过。
- 前端：workspace/web/client `tsc -b`、单元测试、lint、web 与 client `vite build`、client host 测试全部通过；
  Playwright UI 合同（web 与 desktop 48/48）由实现 Agent 在本机跑过，只有需要外部证据目录的
  `managed-team-native.spec.ts` 未跑。

## 交测试机

1. 用最新 master 构建受保护包与客户端，升级测试实例；确认迁移 `work.tasks.v2` 后旧任务行仍在、ID 不复用。
2. 跑 `web/e2e-system` 全部旅程（本机无真实服务未跑；链接与断言已按新路由更新）和 `check-unified-entry.mjs`。
3. 真实浏览器走一遍：导航六项；工作页建无项目任务、派发、Agent 领取；系统 › 文件浏览、编辑 notes、
   看历史与差异、恢复旧版本；在文件管理器里改一个文件后看到 `external` 记录；导出 zip、在另一实例导入（先预览）。
4. 团队导入：在团队里新建一个 Skill → 导出 → 改 SKILL.md 正文 → 导入预览显示 1 处变化 → 确认后新版本生效。
5. 桌面客户端：本地实例显示「在文件管理器中打开」，私有云实例不显示；导出 zip 字节完整。
6. Windows / macOS 真机仍按受保护发行的既有清单验收。

## 已知限制与后续

- 不能把已有任务改挂到另一个项目或移出项目（ADR 0156 隐含需要，未实现）。
- 第一版 `team/` 在文件页只读；直接编辑与「待提交变更」界面放第二版。
- 文件变更记录只覆盖经 Project 写入链路的文件；任务上下文文件的写入不记历史。日志与旧内容暂无保留期清理。
- 导入不覆盖已有项目的元数据，只补建缺失项目、写入文件；`.oc/history` 不随导入恢复。
- 浏览器导入上限 64 MB；桌面经代理上限 96 MB 请求体、512 MB 响应。
- contexture TS/Go 移植需补 R15（已记入 decisions 的移植义务）。
