---
doc: design
title: "项目内容、知识提升与文件视图"
status: current
summary: "Project 拥有通用材料树及分类来源，Work 管独立 Task Context，Space 提供回 owner 的文件视图而非另一份知识权威。"
canon_ref: modules
last_reconciled: "2026-11-27"
owns: [project-content, notebook]
---

# 项目内容、知识提升与文件视图

术语索引：[Project](../glossary.md#project)、[Team](../glossary.md#team)、[Resource](../glossary.md#resource)。

内容先按业务归属分类，再由 Storage 保管。
[Task Context](../glossary.md#task-context) 属 Work，项目内容属 Project；
[authority](../glossary.md#authority) 不由页面名称或文件浏览器决定。

## 1. Project 内容

Project 公开一个通用相对路径命名空间，普通目录不会因此变成子 Project：

```text
project://<slug>/context/<relative-path>
```

`ProjectContextStorage` 统一做授权和 readiness gate。内容适配器复用 ProjectFiles 的
锁、配额、ETag、Operation 与历史；不按目录名判断文本/二进制，也不靠后缀把附件误作可编辑文本。
正文必须是完整、无 NUL 的 UTF-8 才能文本编辑；二进制走 upload，在任意合法目录均适用。
内部 metadata 和保留控制名不可公开写入。

Project 自有元数据是可扩展 `doc_type`、标签、来源、精确正文 curation 收据和独立 revision；
当前实现在同一 Store 的 `.oc-meta/resources.json` 中，不复制正文，也没有新增通用 Resource 数据库。
普通分类不改变路径或授权，不能制造提升收据。可信提升只对收据绑定的正文 ETag 成立；
再次编辑显示「提升后已修改」。移动携带分类和来源，回收保留 tombstone 和逐文件历史，
`restore_resource_history` 经同一 owner 恢复正文、空目录和相应元数据，不让 Space 成为第二写方。
目录历史在既有 FileHistory 保存明确的目录清单与文件版本 digest，不把目录清单冒充文本正文；
缺少完整旧版本时明确不可用。中断需用原恢复键对账，不能盲目重复写入。

Space 等 peer 经 Project 的 `read_resource_bytes` / `export_resource_tree` 取得原始字节、
规范相对路径与 Project 元数据，不跨读私有文件布局，也不借 Space 管理员权限。
这些内部接口不是 HTTP/MCP 正文 Tool，不受其 1 MiB 正文预算限制；仍有明确文件/条目及总预算，
不以截断的正文完成导出。外来元数据经 `import_resource_metadata` 核对目标正文 ETag，
按预先批准的 `expected_revisions` 执行 metadata CAS；没有显式修订批准时不覆盖已有不同元数据。
导入保留来源 lineage，不导入本地 curation 权威。

当前 `content_store_from_env` 选择 local provider。
仓中存在其他 provider 的源码不代表此组合可通过环境配置启用它，更不是当前实例的必需依赖。
搜索返回命中不转移正文权限，按命中读取时仍进入 Project owner。

## 2. 兼容文种与显式知识提升

旧文种只作为兼容分类保留，不限定新目标；所有材料都由项目内容 owner 保管，没有「项目 Git」目标。

知识提升仍显式给出目标。兼容入口的 `genre/path` 对应

```text
project://<slug>/context/<genre>/<path>
```

该 URI 不因物理整理改变：旧 `documents/<genre>` 布局由唯一 owner 适配，
新材料用普通内容根；存在两份对应同一 URI 的正文时拒绝读取/覆盖，不选一份冒充权威。
目标已存在时，提议须带 `expected_target_etag`，否则批准会被拒绝。
通用材料树不等于任意保存都自动经过或完成知识提升；提升的来源/审核门禁由其独立 owner 用例决定。
通用目标的 `doc_type` 不参与目录拼接，也不是六值闭集；来源可读性、审核与正文应用状态
由知识提升用例负责，不从普通内容保存推导。

Knowledge Promotion 保存任务来源、草稿、目标、审核与应用收据。分类可空，也可为其他安全名称，
普通目标不必按旧 genre 分目录。默认来源仍为同项目事项；
显式 `source_policy="explicit-task"` 可选无项目、步骤或归档结果，分别检查源读取与目标写权。
草稿属于目标 owner 的提议 JSON，不要求回写源任务；相同幂等键不能换正文、来源或目标。
批准前重验来源版本与权限，正文应用后保存精确目标 ETag 和 `applied` 收据；
拒绝变为 `rejected`。proposal 本身不能替代 applied 状态。目标位置为 `project-git` 的旧候选
只能读取或拒绝，批准时要求重新提出。正文或收据已提交而 curation 绑定未完整时显式返回
`committed`/恢复线索；重试同一批准只核对/补齐绑定，不重写正文或把后续编辑重新认可。

受信的提升用例可调用 `ProjectContextStorage.record_curation(slug, path, *, receipt_ref,
etag, expected_revision, provenance=None, doc_type=None)`，在一次独立 metadata CAS 中绑定正文版本、
来源和类别；普通 metadata Tool 没有这个写口。调用方需在真正批准后使用，并绑定已有 Operation
才能把正文和收据归入同一组。来源包内的旧收据保留为 lineage 证据，导入后本地 `curation` 仍为空。

### 2.1 显式物理转换与历史

`preview_resource_layout_migration` 给出每项源/目标、大小、SHA-256、旧链接映射与阻断项；
`apply_resource_layout_migration` 只接受该精确预演，并按同一摘要恢复中断。
旧历史不改写。未知/隐藏布局、大小写冲突、符号链接、目标已有内容、历史容量或 Operation
变更数超限均阻断，不套用分享包预算来跳过大文件。空的旧 `documents` 容器保留，不递归删除未批准附件。

物理转换是独立管理操作：必须事前备份，在维护窗口逐文件核对并保留回退材料；
目录 ZIP、完整业务备份和跨账号分享不是同一合同。

## 3. Task Context 独立于项目

`work://task/<id>/context/<document>` 在 Content Store 内落在 `content/work/<id>/context`。
当前默认内容根为 `OC_STORAGE_ROOT/content`，所以默认完整正文路径为
`OC_STORAGE_ROOT/content/content/work/<id>/context`；可用 `OC_LOCAL_CONTENT_ROOT` 指定内容根。
无 Project 的 Task 仍有自己的执行材料；只有显式知识提升才把结果沉淀进项目文档。
受管 brief/spec/inherited、结果 findings 和 acceptance 的规则见
[上下文合同](../10-application/context.md)。

## 4. Notebook 责任在当前文件公开面中的落点

当前应用没有独立 Notebook 模块、Notebook MCP 根或外部 Vault/Git 同步 API。
人的文件浏览、版本、恢复和导入导出由 Space 提供，
根视图是 `projects`、`team`、`work`。
项目卡片是 SQL 项目的可读投影，Team 文件是图节点表达；写入必须回对应 owner。
Space 的版本记录不能等同于外部 Notebook Vault 的 Git 同步承诺。

## 代码证据

- `oc_app/modules/project/context_storage.py:1`：通用内容与权限路由。
- `oc_app/modules/project/adapters/resource_layout.py:1`：唯一规范路径与旧布局适配。
- `oc_app/modules/project/adapters/resource_migration.py:1`：显式预演、摘要对账及续做。
- `oc_app/modules/project/domain/resource_metadata.py:1`：分类、来源与 curation 合同。
- `oc_app/modules/project/api/facade.py:1`：Project 公开面及内部 peer 读取/导入合同。
- `oc_app/modules/project/policies/knowledge_promotion.py:1`：提升目标与来源规则。
- `oc_app/modules/project/adapters/content_storage.py:1`：共享 Store 适配。
- `oc_app/modules/project/application/knowledge_promotion.py:1`：提升状态与应用。
- `oc_app/modules/work/adapters/task_context_storage.py:1`：独立任务内容目录。
- `oc_app/modules/space/application/service.py:1`：实际文件公开面。
- `storage/api.py:1`：当前内容 provider 选择。
