# 空间文件夹、Work 一级化与导航重组：设计与实施计划

Date: 2026-11-10
Status: merged to master 2026-11-10; handoff in [交接](space-folder-work-and-navigation-handoff.md)
Related: [ADR 0156](../adr/0156-work-is-a-first-class-concept.md) ·
[ADR 0157](../adr/0157-the-space-is-a-plain-folder.md) ·
[ADR 0145](../adr/0145-space-is-three-trees-and-two-lenses.md)（部分被取代）

## 0. 一句话

OC 是中心化、可私有部署的共享上下文空间，自身没有模型能力。它的核心资产就是一个用户看得懂、
随时能带走的普通文件夹。本轮做三件事：

1. **框架**：contexture-mcp 2.2.0 给托管图增加通用的目录编码（导出成文件夹、从文件夹导入），
   不认识任何 OC 业务概念。
2. **OC**：把 Project、Team、Work 拼成一个空间文件夹，提供浏览、导出、导入和文件变更记录。
3. **前端**：拆掉「空间」，导航改为 `消息 · Agent · 项目 · 团队 · 工作 · 系统`；文件与架构进入系统。

## 1. 已定结论

| # | 结论 |
|---|---|
| 1 | 框架只提供通用抽象，不知道上层业务。业务自己选择怎么用。 |
| 2 | 导出范围 = 实际可改（`mutable`）范围，再减去「产品默认、用户未改」的内容。不新增导出字段；规范预留一个只能收窄的覆盖项，暂不实现。 |
| 3 | 系统模块的 Role / prompt 不导出。不导出不等于保密，运行时指令仍会发给接入的 Agent。 |
| 4 | Work 是一级概念，任务可以不属于任何项目；任务上下文文件移到空间根下的 `work/`。 |
| 5 | 第一版 `team/` 在文件视图中只读，可导出、可导入；直接编辑放第二版。 |
| 6 | Project 在磁盘上按 slug 平铺，父子关系写在 `project.md` 里。 |
| 7 | 导航：`消息 · Agent · 项目 · 团队 · 工作 · 系统`。外部 Agent 并入 Agent；任务派发移到工作；文件、架构进入系统。 |
| 8 | 版本记录统一体验、两份日志：Team 用框架的图日志；Project 文件用 OC 新增的文件变更日志。 |
| 9 | 现有 Task / Session 是测试数据，按 clean-cut 处理，不做兼容；但不删除数据，表结构迁移保留行。 |

## 2. 空间文件夹

逻辑结构（导出包与「系统 › 文件」看到的是同一棵树）：

```text
<空间>/
├── .oc/manifest.json          格式版本、导出时间、OC 版本、图标识与基准版本
├── .oc/history/               可选：文件变更日志与旧内容（导出时勾选「包含历史」）
├── projects/<slug>/
│   ├── project.md             头部：title、parent、types、tags、status；正文：description
│   ├── notes/  resources/  documents/
├── team/                      由 contexture 目录编码生成，只含用户新建和改过的可改节点
└── work/<task-id>/
    ├── task.md                头部：id、title、project（可空）、status、依赖；只读导出
    └── context/               任务上下文文件
```

物理位置：Project 与 Work 正文在本地内容根下的 `content/` 子目录（即
`<OC_LOCAL_CONTENT_ROOT>/content/projects/...` 与 `.../content/work/...`）；Team 在图日志里，
文件形态按需由编码生成，不在磁盘上常驻。

### 2.1 文件即真相的范围

| 部分 | 第一版 | 说明 |
|---|---|---|
| `projects/**` 正文 | 可浏览、可编辑、有变更记录 | 复用现有 project-resources 写入链路 |
| `projects/*/project.md` | 导出时生成，导入时读取 | 元数据仍存 SQLite；文件是它的可读形态 |
| `team/**` | 只读浏览、导出、导入 | 导入走图的 preview → commit，需要创始人权限 |
| `work/**` | 只读浏览、导出 | 导入时报告「已跳过」 |

## 3. 框架：contexture-mcp 2.2.0 目录编码

新模块 `contexture.core.graph.directory`，纯函数，不依赖文件系统或 OC：

- `encode_directory(definition, *, node_ids=None, base=None) -> DirectoryExport`：把选中的节点编码成
  `{相对路径: bytes}`。`node_ids` 为空时取整图。
- `select_nodes(definition, *, mutable_only=False, changed_since=None) -> list[str]`：两个通用选择器，
  由应用组合。`changed_since` 传一个旧的 `GraphDefinition`，结果是新增或自身内容变化的节点；
  只是增减了成员的父节点不算变化，所以父节点的默认内容不会因为用户在它下面加了 Skill 而被导出。
- `overlay_directory(definition, files, *, id_factory=None) -> DirectoryOverlay`：把目录覆盖到当前图上，
  得到完整的候选 `GraphDefinition` 和变更摘要。之后由宿主走现有的 merge / reconcile 事务，
  即 preview → admit → commit，治理规则不变。
- `ManagedHost.export_directory(...)`、`ManagedHost.import_directory(files, *, reason, preview)`：宿主层的薄封装。
- 历史记录补出 `actor_ref` 与 `written_at`（日志里本来就有，只是没对外暴露）。

目录格式（`contexture.directory/v1`）：

```text
<root>/
├── .contexture/directory.json   schema、graph_id、导出时的 revision、本次导出的节点 ID、占位目录
└── <role name>/
    ├── ROLE.md                    头部 + 正文 = instructions
    ├── roles/<child name>/ROLE.md 子 Role（pre/post process 用头部 slot 区分）
    ├── skills/<skill name>/SKILL.md
    └── tools/<tool name>.json     Tool 卡片（完整 NodeSpec JSON，只按 binding ID 引用，不含代码）
```

- **头部**：`---` 包围，每行 `key: value`，value 是 JSON 值或一行纯文本。这是 YAML 的子集，
  所以 `SKILL.md` 与通用的 Agent Skill 约定兼容；框架不新增 YAML 依赖。
- **身份**：带 `id` 的文件是已有节点；没带的是新建，ID 由 `id_factory` 生成。导出清单里有、目录里
  消失的节点视为删除。改目录名就是改名。
- **名字**：目录名是节点名经百分号转义后的结果（处理 Windows 非法字符、保留名、末尾点或空格）；
  大小写冲突时目录名加后缀，并在头部写出真实 `name`。
- **模板指令**：头部写 `template: true`，正文中用 `{{node:<id>|<label>}}` 表示 NodeRef；
  正文无法无损表示时（回车符、相邻文本段等），改为在头部写 JSON 形式的 `instruction_template`，正文留空。
  头部已有 JSON 指令而正文又不为空时，导入直接报错，绝不静默忽略用户的修改。
- **祖先占位**：被选节点的祖先如果不在导出范围（例如锁定的系统 Role），只建空目录，ID 记在
  `directory.json` 的 `placeholders` 里，不写它的任何内容。

## 4. OC：空间 API

所有路径都是空间相对路径，例如 `projects/demo/notes/a.md`、`team/...`、`work/42/context/notes.md`。

| 方法 | 路由 | 说明 | 权限 |
|---|---|---|---|
| GET | `/v1/space/tree?path=` | 列出一层：`{path, entries:[{name, path, kind:"dir"\|"file", size, modified_at, editable, area}]}` | 按项目读权限过滤；team/work 需空间读权限 |
| GET | `/v1/space/file?path=` | `{path, area, editable, media_type, etag, text \| content_base64, size, truncated}`；`etag` 与 project-resources 一致（SHA-256 十六进制，无前缀） | 同上 |
| GET | `/v1/space/history?path=&limit=&cursor=` | 合并时间线：`{entries:[{id, source:"files"\|"team", at, actor, op, path, size, before, after, revision?}], next_cursor}` | 空间读权限 |
| GET | `/v1/space/history/version?id=` | 某条记录之后的文件内容 | 同上 |
| POST | `/v1/space/restore` `{id}` | 把旧内容作为一次新写入恢复（仅 projects） | 项目写权限 |
| GET | `/v1/space/export?history=0\|1` | 下载 `application/zip` | 空间管理（创始人 / 租户管理员） |
| POST | `/v1/space/import/preview` `{archive_base64}` | 返回 `{import_id, projects:{create, update, unchanged, refused}, team:{changes, refused, receipt}, work:{skipped}}` | 空间管理 |
| POST | `/v1/space/import/commit` `{import_id}` | 执行；Team 部分走图提交 | 空间管理；Team 需图 EDIT |

`projects/**` 的增删改仍走现有 `/v1/project-resources/*`，前端在文件视图里直接复用，不新增写接口。

### 4.1 文件变更记录

- 位置：`<内容根>/content/.oc/history/`。`log/<YYYY-MM>.jsonl` 每行一条记录；
  `objects/<sha256 前两位>/<sha256>` 存旧内容。
- 记录点：`ProjectFiles` 已有但未接线的审计钩子。写入、建目录、移动、删除、恢复都会记一条，
  带已验证的 principal。
- 外部修改：读取某个文件的历史时，如果当前内容指纹与最后一条记录不同，补出一条
  `op:"external"`、`actor:"external"` 的记录。
- Team 历史不复制，直接读取图日志。

## 5. Work 一级化（后端）

- `work_task.project` 改为可空；以表重建迁移保留行。无项目的任务按租户范围授权。
- 任务引用统一为 `work://task/{id}`（ID 全局唯一）；租约、消息、回执随之改用。
- 任务上下文从 `content/projects/{p}/work/tasks/{t}/context` 移到 `content/work/{t}/context`，
  引用为 `work://task/{t}/context`。
- `/v1/work/*` 与 MCP 工具的 `project` 参数改为可选；列表不带 project 时返回调用者可见的全部任务，
  `project=none` 只返回无项目的任务。
- 指令文本里「任务属于项目」的表述改为「任务可选关联项目」，并重新固定审阅哈希。

## 6. 前端

导航：

| 顶层 | 路由 | 子项 |
|---|---|---|
| 消息 | `/cockpit` | — |
| Agent | `v=agent` | 运行、Agent 与连接、外部 Agent（`agent_view=providers`）、自动驾驶、知识同步、自动化 |
| 项目 | `v=projects` | 项目树与内容（概览、内容） |
| 团队 | `v=team` | 角色与能力、能力建设、治理、能力优化 |
| 工作 | `v=work` | 看板、依赖图、任务派发 |
| 系统 | `v=onboarding` | 接入与权限、信息集成、健康、基础设施、文件（`system=files`）、架构（`system=architecture`） |

- 旧链接（`v=map&kind=...`、`v=chat`、`ptab=work`）在 `migrateAliases` 中跳转到新位置。
- **工作页**：跨项目任务列表，按项目筛选（含「无项目」）；看板、依赖图、任务详情、派发。
- **文件页**：左侧空间树，右侧文件夹列表或文件内容；顶部真实路径面包屑；Markdown 渲染查看、
  文本框编辑；历史面板（时间线、差异、恢复）；工具栏导出、导入（先预览再提交）。
  `team/`、`work/` 只读并带锁标记。
- **团队 › 治理** 的版本界面与文件页历史面板共用组件。
- 本地桌面形态：「在文件管理器中打开」，经平台桥接层新增 `openPath`；服务器在远端时隐藏。

## 7. 实施顺序

| 步骤 | 内容 | 验证 |
|---|---|---|
| 1 | 文档：本设计、ADR 0156、ADR 0157 | 文档检查 |
| 2 | contexture 2.2.0：目录编码、选择器、overlay、宿主封装、历史 actor；发布并推送 | 框架全量 pytest、pyright、ruff |
| 3 | OC 锁定新版 contexture | 图相关检查 |
| 4 | Work 一级化（后端） | work 相关检查与全量 OC 检查 |
| 5 | 空间 API、导出导入、文件变更记录 | 新增检查与全量 OC 检查 |
| 6 | 前端导航重组、工作页、文件页 | typecheck、单元测试、ui-contract、构建 |
| 7 | 合并到 master 并推送；交测试机全量路测 | 交接清单 |

## 8. 不在本轮

- `team/` 在文件视图中直接编辑及其「待提交变更、差异、提交」界面。
- 本地文件夹的实时双向同步和文件监听（第一版只做读取历史时的外部修改检测）。
- 「可改但不可导出」的收窄字段。
- 文件变更日志的保留期与清理。
- TS / Go 移植（在框架 decisions 中记录移植义务）。
