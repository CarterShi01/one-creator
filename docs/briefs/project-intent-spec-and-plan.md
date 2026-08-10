# Project Intent · 规格与实施计划

> 权威设计：[`project-intent.md`](../design/project-intent.md)；架构裁决：
> [ADR 0109](../adr/0109-project-intent-is-project-internal-normative-graph.md)。
> 本计划只留存储适配器为空，其余层做到可测试、可注册、可被未来适配器直接驱动。

## 0. Done-when

1. `project-intent/` 满足 ADR 0103 一级公民目录规约，并生成 `domain.yaml`。
2. 五类节点、五类边、生命周期、CAS、跨节点规则有构造式测试。
3. Brain MCP 暴露读、验证、Ask context、Dream 和完整受控 mutation；未注入存储时返回稳定错误。
4. `/ask` 把 Project Intent 放在项目内部上下文首位，Goal 保持业务上游且 `/ask` 零存储。
5. Hermes 有专用 role/skill 和可安装的夜间 propose-only job；存储缺席时安装 fail closed。
6. domain/architecture/team 的生成物无漂移，相关 Brain MCP selftests 全绿。

## 1. 明确不做

- 不实现 Markdown、Backlog 或 SQLite store，不修改 WorkItem 当前存储迁移。
- 不部署会在生产循环报错的 cron；只在 readiness 通过后安装。
- 不让 Dream 自动调用 mutation，不新增第二套 Goal/Task/Decision authority。
- 不把 body 中的普通 wikilink 当成 typed edge。

## 2. 分阶段实施

### P1 · 设计与声明骨架

- ADR 0109、design canon、本 brief。
- 新增一级公民目录及 `core/protocol.yaml`、生成器登记、architecture declaration axis。
- 验收：domain manifest 可生成，protocol-only validator 通过。

### P2 · 领域核

- `model.py`：节点契约、ref/ID、字段不变量、纯图视图。
- `manager.py`：create/patch/link-internal/accept/reject/archive/supersede/read/query/validate/
  ask-context/dream；存储、时钟、allocator、project authority 均为端口。
- 验收：内存 fake store 证明 CAS、状态迁移、边类型、环检测和派生视图；生产无 store。

### P3 · Brain MCP 与 Ask

- `brain-mcp/app/project_intent_api.py` 注册反射工具与 custom `project_intent_link` façade。
- scoped resource provider、稳定错误映射、persona surface 与 server wiring。
- 更新 `/ask` 命令和 design：Project Intent first，Goal upstream，缺失显式降级。
- 验收：tools/resources schema、surface 相等闸、未接 store fail-closed。

### P4 · Dream / Hermes

- `project-intent-governance` skill、`project-intent-manager` role/profile。
- `project-intent-ops/dream.py` 输出/校验 DreamPacket；cron prompt 与安装器只在 readiness
  通过时创建夜间任务。
- 验收：Dream 不写 store；输出包含 fingerprint、findings 与 proposals；安装器 dry-run 可检查。

### P5 · 生成与回归

- 生成 `project-intent/domain.yaml`、domain capabilities、architecture model、team profiles/bundles、
  design/ADR index。
- 运行 project-intent、domain manifests、persona/layering、mount、team 与 architecture 校验，
  修复所有本次引入的回归。

## 3. 后续存储接点（不在本轮）

未来适配器只需实现 `rows()`、`get_row(ref)`、`put_row(ref,row,expected)`、`lock(ref)`，并注入
ordinal allocator。Markdown serializer 负责 frontmatter typed links 与原子写；DB 负责索引、排序、
CAS 和切图加速。领域核与 MCP 协议不因选择 Backlog/Markdown/DB 而改写。
