---
doc: plan
title: "Context Role + Storage 简化重构规格与执行计划"
status: completed
owner: architect
summary: "退役 ContextConfig/ContextPack，把 Context 收成 Goal、Project、WorkItem 的派生 child Role，并接入各自长期或协作 Storage。"
design_refs: [application, data, work]
last_reconciled: "2026-08-26"
---

# Context Role + Storage 简化重构

## 0. 目标

把现有 `ContextConfig → per-domain compiler → ContextPack → context child Role` 四层收成一个对象：
`ContextRole`。Role 的惰性打开就是渐进披露；派生 instruction 定义方法策略；四个工具直接操作明确的
Storage。Project 多文种归 ProjectContext，WorkItemContext 绑定中心 Work Unit。

完成后必须成立：

1. Goal/Project/WorkItem 业务模型不含 `ContextConfig`。
2. 新 Object DB schema 不含 `context_json`；旧库列只作迁移兼容，不参与业务读写。
3. 全仓运行路径不 import `context_pack.py` 或调用 `compile_*_context`。
4. 三个 `context` child Role 均只有 `list/read/write/append` 四个稳定工具。
5. ProjectContext 持有六文种注册表并操作 project docs/memory/notes/resources。
6. WorkItem 从 ref/id 确定唯一 Work Unit，不经 ContextBinding 间接寻址。
7. Contexture application 可无生产 Storage 编译；实际工具调用才触碰 Storage。
8. 旧数据无破坏迁移，未跟踪报告和无关工作区改动不被触碰。

## 1. 最终接口

三个派生 Role 使用同一调用形状：

```python
list(subject_ref: str, path: str = "", limit: int = 200) -> dict
read(subject_ref: str, ref: str, byte_budget: int = 262144) -> dict
write(subject_ref: str, ref: str, body: str, expected_etag: str | None = None) -> dict
append(subject_ref: str, destination: str, body: str, title: str | None = None) -> dict
```

`subject_ref` 绑定宿主和授权，`ref`/`destination` 绑定正文。write 是 replace/CAS，append 是天然追加；
不提供万能 delete。宿主 terminal 后由派生 API 拒绝写入。

## 2. ProjectContext 文种注册表

注册表至少声明：`id/path/purpose/mode`。闭集为
`product/design/adr/research/runbook/reference`。schema/template/validator 可渐进迁入，但任何新文种必须先
注册。Memory/Notes/Resources 是 ProjectContext destination，不冒充正式文种。

## 3. 数据迁移

### Object DB

- 新 DDL 删除三个 `context_json`。
- Repository decode 同时接受新旧 row。
- Repository encode 遇到旧表 `context_json NOT NULL` 时写 `{}` 兼容占位，不再解释内容。
- 提供显式 migration/doctor 后再物理 drop 生产旧列；本轮不原地重建未知生产 DB。

### WorkItem

Work Unit ref 在新 WorkItem 创建时按 id 与初始 title 生成，并作为明确的 `work_unit_ref` 业务绑定保存在
WorkItem 文档中；title 后续变化不会改动它。它不再被包在 required ContextBinding 中。

### Project Context

不搬现有字节。ProjectContextStorage 在当前 `project.docs/project.memory/project.notes/project.resources`
上建立一个逻辑 facade。文种规则从 Project component/config 迁到 ProjectContext 注册表。

## 4. 阶段与门

### P0 文档和合同

- 重写 current Context 设计。
- 建本计划和新 contract tests。
- 门：文档锚点存在；测试先红且只红新合同。

### P1 ContextRole 与 Storage

- 新建共享四 Tool。
- GoalContextStorage、ProjectContextStorage；WorkItem 直接复用 Workspace 的 Work Unit 操作，不增加一层对象。
- 新增 `goal.context` store；Project/Work Unit 复用现有 store。
- 门：路径逃逸、非法 ref、越权、terminal 写、etag 冲突测试通过。

### P2 三域接线

- 派生 Role 只挂四工具。
- API 暴露统一 list/read/write/append。
- 父 Role instructions 写清打开时机。
- 门：Contexture 应用树和工具 schema 通过。

### P3 业务模型简化

- Goal/Project/WorkItem 删除 ContextConfig 字段。
- Project 删除 document/memory component；多文种归 ProjectContext。
- WorkItem 直接派生 Work Unit ref。
- 门：三域 domain/application/repository tests 通过。

### P4 旧协议退役

- 删除 context update 工具、compile 方法、ContextPack/compiler/kernel 类型。
- 新 DDL 删除 context_json；旧表兼容。
- 更新 domain manifests、architecture axes、commands 与 docs。
- 门：`rg` 无活运行路径残留，历史 ADR/brief 可保留原文。

### P5 验证

- Context/Storage/三域 targeted tests。
- Contexture application compile。
- `oc_app/tests` 全量 checks。
- Storage selftests 与必要 integration tests。
- 对失败按 owner 边界修复，不跳过或放宽断言。

## 5. 回滚与风险

- Storage 字节不搬，回滚 Role/API 不影响正文。
- 旧 context_json 不立即 destructive drop，避免无法恢复的中心库改变。
- 新旧工具不长期双轨；代码 cutover 完成后旧工具立即从 capability tree 移除。
- Project 正式文档 write 必须经过文种注册和路径校验；Context instruction 不替代授权。
- Work Unit archive/harvest 继续由 Workspace/WorkItem lifecycle 驱动，Context Role 不建立第二状态机。

## 6. 落地结果（2026-08-26）

P0—P5 已全部完成：

- 三个 child Role 都只暴露 `list/read/write/append`，父 Role instruction 已改为按业务时机进入。
- GoalContext 使用 `storage://goal.context` 的正式 goal scope；ProjectContext 通过六文种注册表路由既有
  docs/memory/notes/resources；WorkItemContext 直接读写中心 Work Unit，并在归档后保持稳定 ref 可读。
- Goal、Project、WorkItem 已删除 `ContextConfig`；WorkItem 保存明确 `work_unit_ref`；Project components
  v2 只保留 workitem/intent，多文种和 memory 不再属于 Project 本体。
- `ContextPack`、三个 compiler、context update tools 和 kernel context 类型已删除；新 DDL 不含
  `context_json`。旧表列由 Repository 兼容，且有 fresh/legacy 双路径测试。
- Storage 写入具备路径边界、文本类型、字节上限、etag CAS、进程锁与原子替换；terminal 宿主拒绝写。

验证证据：Storage layout/selftest 通过，Context/Goal/Project/WorkItem targeted checks 通过，Contexture
application tree 通过，69 个原有 `oc_app/tests/check_*.py` 在重构后全绿；新增 legacy compatibility check
随后一并纳入全量检查。
