---
doc: report
report_kind: handoff
title: "Project 通用内容 owner：冻结交接"
status: in-progress
owner: project-content
workitem_ref: "workitem://one-creator/wi_20261127"
summary: "冻结 Project 内容切片的元数据返回形状、提升幂等条件、Tool/迁移接线、恢复要求及实际验证边界。"
---

# Project 内容切片冻结交接

owner 源码与本报告中的 peer 合同现已冻结；包含随后明确授权补齐的 Space/Team 内部 API。
native/action 程序保持不变。
协调切片负责共享路由、ProjectSpacePort、分享 helper、ProposeKnowledge 与受保护 pins。
本报告不是当前 Design，也不是生产迁移批准。

## 1. 元数据的精确形状

`project_api.read_resource_metadata("project://demo", ref="notes/a.md")` **直接返回以下对象**，
没有外层 `metadata`，`revision` 在顶层：

```json
{
  "ref": "project://demo/context/notes/a.md",
  "history_path": "projects/demo/notes/a.md/project-resources.json",
  "revision": 0,
  "doc_type": null,
  "tags": [],
  "provenance": {
    "kind": "local",
    "source_refs": [],
    "source_version": null,
    "source_etag": null,
    "package_digest": null,
    "source_curation": null,
    "draft_edited": false,
    "lineage": []
  },
  "curation": null,
  "deleted": false,
  "curation_state": "not_curated"
}
```

- 已记录的 `curation` 是 `{"receipt_ref": "...", "etag": "<64 lowercase hex>"}`；
  `curation_state` 是 `not_curated / curated / modified_after_curation`，按当前正文计算。
- 元数据尚未持久化时 revision 为 0；写入后的首次 revision 为 1。正文 ETag 与此 revision 独立。
  普通新建/活跃正文保存不增加 metadata revision；复活 tombstone 才增加。此返回对象
  **不含当前正文 ETag**；取正文写回执或 owner read。
- 正文已回收但 owner 仍保留 tombstone 时，read_metadata 仍返回其真实 revision 和 `deleted:true`，
  可用于预览冻结版本。真正无正文也无 metadata 才返回不存在；不能把 retained tombstone 猜成 revision 0。
- `provenance.kind` 为 `local / imported / work_result`。lineage 是最多 16 个 Origin：
  字段同上，但每项没有递归的 `lineage`。旧提升收据可留作 `source_curation`，不会变成本地 curation。
- `read_resource`、当前版本的 `read_resource_version` 才把这个对象放在 `result["metadata"]`。
  列表条目的 `entry["metadata"]` 没有 `ref/history_path`，其余字段一致。
- `update_resource_metadata` 和受信 `record_curation` 的返回也是**顶层 revision**；
  它们不返回 `history_path`。历史版本正文不附会当前 metadata 为历史 metadata。

普通更新签名为 `update_resource_metadata(subject_ref, *, ref, expected_revision, **changes)`，
只接受 `doc_type/tags/provenance`，拒绝 curation；外来来源不能通过普通编辑抹成本地来源。
`history_path` 是现有 Operation/FileHistory 的结构化虚拟 facet，不是可写 Resource 文件。

## 2. approve 接入与幂等

受信、仅限 Project 内部提升用例的签名：

```python
project_context_storage.record_curation(
    slug, canonical_path, *,
    receipt_ref: str,
    etag: str,
    expected_revision: int,
    provenance: dict | None = None,
    doc_type: str | None = None,
) -> dict
```

建议调用形状（提升审批、源/草稿复核和正文 CAS 仍由协调切片拥有）：

```python
metadata = project_api.read_resource_metadata(subject_ref, ref=target_ref)
result = project_context_storage.record_curation(
    slug, canonical_path,
    receipt_ref=stable_promotion_receipt_ref,
    etag=applied_body_etag,
    expected_revision=metadata["revision"],
    provenance=frozen_provenance,
    doc_type=doc_type,
)
```

`applied_body_etag` 必须来自本次已确认应用的正文，不得为让重试成功而替换成任意“最新版”。
hook 实时经 Project 写授权，检查目标是文件，且 receipt ETag 等于当前正文 ETag；
接受 raw hex 或 `sha256:` 前缀并规范化。`provenance=None/doc_type=None` 均表示保留当前字段。
tags 不由此 hook 修改。

**精确幂等条件：**

1. 先检查 `expected_revision == current.revision`，再检查内容是否相同。
2. 相同 receipt、ETag 及所有传入字段，在**当前 revision** 下为 no-op：不增加 metadata revision，
   不新增 metadata mutation/history。独立 owner_call 仍可能留下空 Operation；不要把它说成绝无操作记录。
3. 重复使用旧 revision，即使 receipt 完全相同，仍抛 `ProjectResourceConflict`。
   重试须重新读取 metadata；若已是同一收据/字段，可确认完成，或携当前 revision 再调用。
4. 正文已变化时旧 receipt ETag 会冲突，即使 metadata revision 未变化。不能盲目自动重绑新正文。
5. 若实际需变更元数据，revision 加 1。绑定已有 Operation 才会与正文归为同一组；
   hook 本身不把先前独立 Operation 合并，也不审批 KnowledgePromotion。
6. 已提交但证据不全的异常有 `committed=True/retry_safe=False`，并尽量带
   `operation_id/recovery_id/resource_ref`。先查 `resource_recovery_status`，用原 actor/恢复键对账，
   不重放正文移动、删除或批准。

## 3. 公共 API 与迁移路由转发签名

以下都是 `ProjectAPI/ProjectApplication` 的真实签名；`subject_ref="project://<slug>"`：

```python
read_resource_version(subject_ref: str, *, ref: str,
                      expected_etag: str | None = None, byte_budget: int = 262144) -> dict
context_candidates(subject_ref: str, *, query: str = "", limit: int = 32) -> dict
read_resource_metadata(subject_ref: str, *, ref: str) -> dict
update_resource_metadata(subject_ref: str, *, ref: str,
                         expected_revision: int, **changes: object) -> dict
preview_resource_layout_migration(subject_ref: str) -> dict
apply_resource_layout_migration(subject_ref: str, *, plan: dict) -> dict
resource_recovery_status(subject_ref: str) -> dict
repair_resource_mutation(subject_ref: str, *, recovery_id: str) -> dict
```

本切片未新增 HTTP URL；由协调切片登记。迁移/恢复 route 需原样转发：

| handler | 方法/输入 | 要求 |
|---|---|---|
| `preview_resource_layout_migration` | GET，`subject_ref: str` | 只读授权；完整摘要、清单、链接映射及 blockers |
| `apply_resource_layout_migration` | POST，`{"subject_ref": "...", "plan": <完整预演对象>}` | 不裁剪 plan；原摘要首次应用/中断续做/重复确认 |
| `resource_recovery_status` | GET，`subject_ref: str` | `pending:false` 或带 kind/id 的资源/布局恢复状态 |
| `repair_resource_mutation` | POST，`{"subject_ref": "...", "recovery_id": "..."}` | 仅资源 metadata 对账；布局中断重交原 apply plan |

apply/repair 保留 Project 当前写授权、归档只读及 Type 校验；恢复须为原 actor。
无新增 SQL 迁移、bootstrap service 注入或文件引擎。旧历史不改写。
版本读取缺失抛 `ProjectResourceVersionUnavailable(FileNotFoundError)`，
`code="source_version_unavailable"`，不替换为最新内容；所有新读取均经 Project，不借 Space.admin。

## 4. MCP Resource Tools

从 `oc_app.capabilities.project.knowledge_tools` 导入并在 `ProjectResourceRole` 登记实例：

| 类 | 相对 Tool 名 |
|---|---|
| `ProjectContextCandidates` | `context-candidates` |
| `ReadProjectResourceVersion` | `read-version` |
| `ReadProjectResourceMetadata` | `read-metadata` |
| `UpdateProjectResourceMetadata` | `update-metadata` |
| `MakeProjectResourceDirectory` | `mkdir` |
| `MoveProjectResource` | `move` |
| `TrashProjectResource` | `trash` |
| `ProjectResourceRecoveryStatus` | `recovery-status` |
| `RepairProjectResourceMutation` | `repair-mutation` |
| `PreviewProjectResourceLayout` | `preview-layout-migration` |
| `ApplyProjectResourceLayout` | `apply-layout-migration` |

Tool 的 `project` 参数是 slug；metadata update Tool 的字段包装为
`(project, ref, expected_revision, changes: dict)`，与公开 API 的 `**changes` 不同。
`project/use` actions uses 增加 `project/resource/context-candidates`、
`project/resource/read-version`。ProposeKnowledge 类及受保护 pins 不在本切片继续修改范围。

## 5. 恢复、布局与分享接线

- 优先调用新公开 owner hook：
  `restore_resource_history(subject_ref: str, *, entry_id: str) -> dict`。
  它检查当前 Project 读/写授权、归档及 Type 门，再查本 Project 历史；Space 不直接写 metadata。
  返回 `ref/path/restored_from/changed/directories/files`，后两个是实际恢复计数。
  已经是目标版本且 metadata 已复活时 `changed=False`，不重写正文或 metadata。
- hook 内部取当前规范目标的真实 ETag，经同一个 ProjectFiles 锁/配额/写入引擎恢复，
  不因旧物理历史路径迁移而把现有目标误判为不存在，也不根据目录推断二进制。
  单文件恢复会经 owner mkdir 复活所有必要祖先目录的 metadata，而不是仅隐式创建物理父目录。
- 新目录 move/trash 历史有明确 `move-directory` / `trash-directory` 标记，版本为既有 FileHistory
  对象中的 `oc.project-directory-history/1` 路径/已有文件 digest 清单，不再复制正文或增加领域模型。
  因而一个目录 entry_id 可恢复子文件与空目录；legacy 文件 entry 仍兼容，
  未保存完整版本、也没有明确目录证据的旧 entry 显式不可用，不猜文件类型。
  目录清单不会作为 Project 文本正文返回。部分成功抛 committed 异常，重试跳过已恢复版本；
  绑定 Operation 时须覆盖 Project 根（包括必要祖先目录），并受既有 mutation/目录预算限制。
- 目录回收回执的 `directories` 是按深度排序的规范相对路径，`history` 仅保留文件历史 id。
  新增 `directory_history` 给出整体目录版本 id；旧提示条“先逐个 mkdir、再恢复文件”仍可用。
  无历史 port 的测试/本地存储不会伪造可恢复 entry_id；历史目录完全没有版本时仍需原回执或显式缺口。
- 若组合层只处理当前文件原始字节，使用 `read_resource_bytes(..., byte_budget=0)` 取真实 ETag，
  不要经 1 MiB 文本 Tool/base64 内容来猜。恢复路径优先交上述 hook，而不是在 Space 复制逻辑。
- 新物理正文为 Store 下 `content/projects/<slug>/<relative-path>`；旧存在的
  `documents/<genre>` 在显式转换前仍是对应 genre 的唯一物理写权威，规范 URI 不变。
  Space 编辑性/ZIP 不能继续依赖有限的 `PROJECT_EDITABLE_COLLECTIONS` 或另建写权威。
- 新包仍用 `oc.resource-package/1`，metadata 含
  `project.schema="oc.project-declaration/2"`、`layout="oc.project-layout/2"`、
  `resources` map、`directories` list，以及可选既有 `draft_edits`。
  新包文件/选择路径均是规范相对路径，分享 helper 不再添加 documents/。
  导入保留外来 lineage，目标 curation 为空。冻结草稿 bytes 不因布局整理改变。
- 文件/目录页的 **相关工作** 链接保留，地址为 `/cockpit?v=work&project=<slug>`；
  概况仍显示带计数的入口，不在每个文件上重复大块概况。

**允许/保留根的精确定义：**

- `documents` 是大小写不敏感的**保留根**，仅为旧物理兼容容器；新的普通
  `documents/...` Resource 一律拒绝，绝不会再解释成一份新的普通内容。
- 因而旧 Space `projects/<slug>/documents/design/a.md` 可明确翻译为 `design/a.md`；
  只认 `product/design/adr/research/runbook/reference` 六个旧 genre。未知旧布局阻断，不猜测。
- `notes/documents/...` 等非根位置的 documents 是普通目录，不做旧布局翻译。
- 根 `project.md`、`project.json` 保留；`project-resources.json` 在任意层级保留；
  隐藏路径的任意段均拒绝。其余合法根（含 notes/resources/六个旧 genre 名）是普通材料路径，
  不因名字获得权限或可信状态。
- 协调切片提出的 `SPACE-FORMAT` + `space-v2/` 外层 ZIP 命名空间应保留：
  不能只添一个被旧导入器忽略的 manifest 版本字段；旧导入器零写入仍需其独立回归验证。

## 6. 文件与验证边界

冻结文件：

```text
oc_app/modules/project/{context_storage.py,api/facade.py}
oc_app/modules/project/application/{service,navigation,portability}.py
oc_app/modules/project/adapters/{content_storage,project_files,resource_layout,resource_metadata,resource_migration}.py
oc_app/modules/project/domain/{resource_paths,resource_metadata}.py
oc_app/capabilities/project/knowledge_tools.py  [Resource Tools；ProposeKnowledge 由协调切片拥有]
oc_app/capabilities/project/actions/{create,create-sub,use}.md
frontend/contract/project-documents.ts
frontend/workspace/src/surfaces/space/{project-page,project-explorer}.tsx
frontend/workspace/src/surfaces/space/project-page.css
frontend/workspace/tests/views/project-resource.test.mjs
oc_app/tests/{test_project_universal_resources,check_project_official_package}.py
oc_app/tests/{check_project_resources,check_project_type_roles,test_project_portability}.py
docs/design/20-modules/{portfolio,knowledge}.md
docs/handbook/04-project.md
```

- 实跑通过：Project Python 两套 53 项（含后续内部 peer API/历史恢复/CAS/总预算与稳定冲突异常）；真实官方 Node resourcePreview→owner 导入检查；
  前端定向 9 项、workspace typecheck、两个 Project TSX 的定向 oxlint、scoped diff whitespace。
- 本切片的旧独立 resources/type-role/native-navigation 检查遇到 Windows SQLite 清理 WinError32，
  未包装成通过；协调切片后续修复/重跑结果以主报告为准。
- 未操作生产数据或执行生产转换；未独立证明 live Send、官网跳转全链、生产备份/回退。
- 预演限制：每目录 9999 项、总清单 100000 项；使用 Operation 时当前最多 1000 mutation，
  超出历史 provider 容量（当前 8 MiB）的旧正文显式阻断。大规模分组及真实符号链接现场演练未完成。
- metadata index/恢复计划受 provider 文件预算约束；历史读取最多核对 10000 条本项目证据，
  不承诺永久保留全部引用版本，也不承诺新数据可直接退回旧二进制继续写。

## 7. Space/Team 内部 peer API（不登记 HTTP/MCP）

```python
read_resource_bytes(subject_ref: str, *, ref: str, byte_budget: int = 2097152) -> dict
export_resource_tree(subject_ref: str, *, max_file_bytes: int = 8388608,
                     max_entries: int = 100000, max_total_bytes: int = 1073741824) -> dict
import_resource_metadata(subject_ref: str, *, resources: dict, source: dict,
                         expected_revisions: dict[str, int] | None = None) -> dict
restore_resource_history(subject_ref: str, *, entry_id: str) -> dict
type_role_impacts(role_keys: tuple[str, ...], *, limit: int = 128) -> dict
```

- bytes 返回精确 `{"data": bytes, "size": int, "etag": "<raw hex>", "truncated": bool}`；
  budget 为 0..8388608。原始字节不经 UTF-8/base64 推断，也不受 1 MiB Tool 正文上限限制。
- export 返回 `{"files": {canonical_path: bytes}, "directories": [path, ...],
  "resources": {path: ResourceMetadata}, "layout": "oc.project-layout/2"}`。
  resources 是 §1 对象去掉 `ref/history_path/curation_state` 的持久字段；仅当前可见文件/目录，
  不导出内部索引、历史 tombstone 或 SQL。layout 表示规范逻辑布局，不声称已物理迁移。
  锁定同一 Store 做有界清单和读取，拒绝碰撞、provider 的符号链接拒绝、超限/截断及不一致字节；
  不套分享包 2000 文件预算，不落第二份正文。每目录仍受 provider 的 9999 项明确上限。
  总正文预算默认且硬上限 **1 GiB**；`max_total_bytes` 可设为 0..1073741824，在读任何正文前
  对清单大小求和拒绝超限，不先聚合 100000×8 MiB 再交 ZIP writer 拦截。
- import 只写 metadata，不替调用方写正文/建目录。先经 owner 建好目标，再传 export 的
  resources。source 的**唯一接受字段**是：

  ```python
  {
      "ref": "space://export/<archive-digest>",  # 必填稳定来源 ref
      "version": "oc.space/2",                  # 可选，默认 None
      "digest": "<archive-digest>",             # 可选，默认 None
      "etags": {"file/path": "<raw-or-sha256-prefixed-body-etag>"}
  }
  ```

  etags 必须恰好覆盖 resources 中的所有文件，不含目录；须与目标当前正文一致。
  来自 ZIP manifest 的已核对摘要或上传回执即可供值。传入 `expected_revisions` 时，必须恰好覆盖
  resources 的全部路径，值为预览批准的非负整数。owner 在任何 metadata 写入和 no-op 判断前
  严格比对，过期即冲突，即使 payload 相同也不越过 CAS；不得临时读取最新值替换批准版本。
  该显式 CAS 允许已批准的目标 metadata 修订；不传映射则仍只允许 revision 0 新 metadata
  或完全相同重放，已有不同 metadata 一律冲突。外来 revision 不继承，
  新目标从 1 开始；源 curation 收据放入外来 lineage，目标 curation 清空且不获信任。
  一批先验证再以已有 metadata CAS/journal 提交，返回
  `{"ref":"project://slug","imported":n,"unchanged":n,"revisions":{path:int},"curation_imported":false}`。
  采用 Project 根 Operation 作用域和聚合结构化 facet；没有跨域原子事务承诺。
- write/upload/mkdir（append 同样）返回三项 **同一 owner Store 锁内** 捕获的字段：
  `metadata_before_revision`、`metadata_revision`、`metadata_changed`。
  Space 若因本次写入复活 tombstone 而推进批准版本，必须先验证 before 等于预览版本，
  再采用该次操作的 after；`metadata_changed:false` 不表示可接纳别人的新 revision。
  别人的并发 metadata 编辑可能不改变正文 ETag，before 不符必须保留冲突，不把 after 当新批准。
  后续 import 仍传冻结/可归因推进后的 expected_revisions，owner 不会替主控猜版本。
- impacts 匹配 **Project.types 中的原样、非 team/ 前缀业务 key**。返回
  `{"project_types":[{"ref":"project://slug","role":key,"version":{"revision":int}}],
  "complete":bool,"truncated":bool,"omissions":[...]}`。
  limit 为 1..1000；仅 owner 当前可读 Project。权限受限时 complete 为 false，
  omission 仅 `{"owner":"project","reason":"permission_limited"}`，不含隐藏 ID/标题/数量。
  可见命中超限另报 `entry_budget`；空 keys 返回完整空结果。只读 Project 自有仓储/公开授权，
  不碰 bootstrap、跨 owner 私有 SQL、正文或 Space.admin。

## 8. 冻结 action 程序语义证明

已按真正 native source 拼接（`ENTRY + CHANGE_OPERATION_GUIDANCE + strip(procedure)`）
复算并核对；下列不是 Markdown 文件原始 bytes 的哈希：

| 程序 | source SHA-256 |
|---|---|
| `project/create` | `62513f7a4c24c62e938777f7734ce5c9dd0bfbeba6bae2ac8fbab29127bf5274` |
| `project/create-sub` | `c81179c7c58fb4aad2142fa01e4aea465b3582313ef72ecc25601d10993debb8` |
| `project/use` | `9354c24d188dcc6f6c4b7e14f1e9457861b294786c9abf70b44aaac07060dc90` |

create/create-sub 只需名字与明确父级；描述/目标可后补，不强制仓库、截止时间或六文种，
不自动生成目录、Task、Role。保留用户最终同意和按需 Type resolve。
use 保持只读，先候选、按当前意图精选，再读取精确版本；缺失是缺口，不换成最新版，
不遍历全部正文或强制建工作。三者不增加 Send 授权，保留共享入口的权限/人工最终 Send 门。
本次 peer API 补齐未修改这三个程序、共享入口或任何受保护 pin。

## 9. Space 新建 Project 的既有 create-only 合同

```python
api.upsert_project(slug=slug, expected_revision=None, **changes)
```

严格只新建，不是“有则更新”：已存在时领域层拒绝；prepare 后被抢先新建时，
ObjectDbProjectRepository.put 在自己的写事务中再次检查 `expected_revision is None` 并拒绝，
不会 UPDATE 该卡片。changes 不应带入 expected_revision；不要为新建临时读取并补上当前 revision。
不需要再造 create 抽象或自行补一层 SQL。

## 10. 公共冲突与列表完整性

`ProjectResourceConflict` 同时是 storage `FileConflict`、kernel `RevisionConflict`、
`CodedBusinessFailure` 和 `RuntimeError`，稳定 `error_code="revision_conflict"`；
metadata/import 过期 CAS 因而可经统一边界返回 409，不作为未知 RuntimeError。
此窄修不改变任何 CAS/幂等条件。

`list_resources(subject_ref, *, path="", limit=1000)` 的 limit 接受 1..1000，返回当前层
`entries/count/truncated`。count 等于返回条数，不是总数；owner 实际多取一项判断完整性：
**恰好 1000 条时 truncated=false，超过时才为 true**，主控不必也不应按“满 1000”猜测。
没有分页游标；底层单目录超过 9999 项明确拒绝，不伪装成完整列表。整树导出使用既有
`export_resource_tree` 的条目/字节预算，不靠目录列表截断推算。
