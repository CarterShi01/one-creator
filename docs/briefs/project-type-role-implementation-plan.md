---
doc: execution-plan
title: "Project Type → Team Role 强制行为组合实施计划"
status: active
owner: architect
created: "2026-10-29"
design: project-type-role-detailed-design.md
---

# Project Type → Team Role 强制行为组合实施计划

## 0. 并行迁移与冲突策略

另一个 Session 正在迁移 Team/ExpertCompose。两边共享工作树，本计划遵守：

1. 不回滚、不格式化、不重写任何已有未提交改动。
2. 优先新增独立文件；修改 Team registry、composition root 等热点文件前后都复核 `git diff` 与 HEAD。
3. Type resolver 依赖 `TeamAPI`/catalog 协议，不依赖某个 Python Profile 存储实现。
4. Team 迁移若替换 Role 来源，只适配 resolver 的 catalog 端，不复制第二份 Role registry。
5. 每阶段单独测试；发生同文件并发变化时停在可合并补丁，不覆盖对方版本。
6. 不提交 Omnigent、部署 manifest、release tarball 等另一 Session 的改动。

## 1. Phase A — 决策和词汇

- [x] ADR 0146：Type 是强制行为契约。
- [x] 详细设计：区分 Type、Tag、bound Role、Agent-selected Role。
- [x] 明确“解析必须、自动执行禁止”。
- [x] 修正 ADR 0144/0145 和现行 handbook 的冲突表述。

Gate：当前文档不能再出现“goal/area 只是 Tag，Role 只是建议”作为终态规则。

## 2. Phase B — Project 模型

- [x] `Project` 增加 `types[]` 与验证：小写、无 namespace、去重、排序、最多 16。
- [x] create/update Tool 接受 `types`。
- [x] declaration catalog、validator、portfolio projection 和 Object DB adapter 保留 `types`。
- [x] 兼容读取把旧精确 `goal`/`area` Tag 移入 Type；`goal:<slug>` 保留。
- [x] 声明文件将 `tags: [goal|area]` 改为 `types: [...]`。
- [x] Project model/domain/repository/tree 测试覆盖。

Gate：新写不再把 `goal`/`area` 存回 tags；旧行可读，重写后只有新形状。

## 3. Phase C — Team Type Roles

- [x] 新增 `goal` Type Role 和 `manage-goal-project` Skill。
- [x] 新增 `area` Type Role 和 `manage-area-project` Skill。
- [x] Skill 的 `uses` 只引用 Project owner Tools。
- [x] 加入当前 Team declaration/catalog；不创建 Goal/Area owner module。
- [x] ExpertCompose source-pack v2 携带 name、instructions、skills 和 Skill `uses` 引用。

Gate：`contexture_open("team/goal")` 与 `team/area` 返回完整方法；Role 自身不持有 Project 写实现。

## 4. Phase D — Resolver 与 fail-closed

- [x] Team API 提供按 Type name 解析当前 Role catalog 的只读函数。
- [x] Project 下新增只读 Type resolver，支持现有 Project 和创建草案。
- [x] Project Application 注入 Team resolver；所有 typed Project mutation 前检查 complete。
- [x] 区分 catalog unavailable 与 Role unresolved。
- [x] 多 Type 唯一性、稳定结果、缺一阻断。
- [x] 增加自定义 Type 测试：只新增 Team Role fixture，不修改 Project 代码即可解析。

Gate：带未知 Type 的 Project 可读取最小身份，但 create/update/lifecycle/resource mutation 全部失败。

## 5. Phase E — 入口收敛

- [x] `/project` 改为先解析 Type，再打开全部 required Roles。
- [x] 删除 `/ocgoal` Prompt、Skill body、声明和当前 handbook/reference。
- [x] 不新增 `/ocarea` 或其他类型专用命令。
- [x] 更新 E2E Persona：自然语言或 `/project` 创建 Goal Type Project。
- [x] 当前 MCP Role Map 和 manifest 不再列 `ocgoal`。

Gate：用户可以从通用 Project 入口完成旧 `/ocgoal` 的全部合理行为；系统中没有 Goal 专用命令入口。

## 6. Phase F — Cockpit

- [x] Project contract 增加 `types[]`。
- [x] Project tree marker 改读 Type，不从 Tag 猜 Goal/Area。
- [x] 详情页分区展示“类型”和“标签”。
- [x] Type 链接到 Team Role。
- [x] unresolved Type 显示阻断。
- [x] 搜索同时索引 Type 与 Tag，筛选语义保持分离。

Gate：用户能一眼区分强制 Type 和无行为 Tag，不会把两者都看成 `#label`。

## 7. Phase G — 迁移与发布

- [x] 先通过 ExpertCompose 发布 Team Roles，并为 `project://one-creator` 建立启用的 ScopeBinding。
- [ ] 在明确的生产 Authority 上迁移 Project 数据，回读无误后再启用生产写门。
- [ ] 生成迁移 plan/receipt：源计数、目标计数、digest、冲突和幂等重跑。
- [x] 外部 ExpertCompose release 含 `goal`/`area` 和 Project Tool 宿主依赖。
- [x] 当前 Role Map、capability manifest 和命令声明已删除旧 `/ocgoal` 产物。
- [x] 完成 Project/Team/source-pack/Contexture 定向测试、生成物检查和 Cockpit 浏览器契约测试。

Gate：生产回读的 Goal/Area Project 使用 `types[]`，required Role 可解析，旧入口不可达。

### 7.1 本地治理发布凭据

2026-10-29 在独立 ExpertCompose 用户级 Workspace
`/home/claude-user/.local/share/expertcompose` 完成：

- one-creator 源提交：`b71c5c88`；ExpertCompose 导入器提交：`07a5e0c`；
- source-pack：`expertcompose.source-pack.v2`，digest
  `082194874aa5125f9e2f2d7f471ecbdf3d646432694187fce16be0759bdcdc03`；
- Blueprint：`bp_c189cf823ac7c143682311ee`，provider `source-pack-v2`；
- evaluation：静态治理项全部通过，Contexture 编译得到 137 个 canonical refs；
  本轮未提供 Host behavioral receipts，因此该可选项明确为 skipped；
- immutable release：`rel_4441479dab08e22423d18404`，artifact digest
  `2318349c6d54fd0d8ea6f4e68f11f72ceda2c1bb9ab0d9d0d5298727cda619c5`；
- enabled ScopeBinding：`bind_0e81abb3426dcc25e08939fc` →
  `project://one-creator`；
- Scope catalog 回读同时包含 `team/project/goal`、`team/project/area`，并保留
  `project/types/resolve` 等 11 个 Host-owned Project Tool 引用。

这份凭据证明本地治理发布和绑定，不声称已经修改生产数据库或部署远程
ExpertCompose 服务；生产数据 cutover 仍必须在明确目标上生成单独 plan/receipt。

## 8. 验证矩阵

| 场景 | 预期 |
|---|---|
| 普通 Project，`types=[]` | 保持现有通用行为 |
| `types=[goal]` 且 Role 存在 | resolver complete；必须打开 goal Role |
| `types=[missing]` | 读身份可用；所有语义写阻断 |
| `types=[experiment,goal]` | 两个 Role 都 required；结果稳定 |
| Goal Role 停用/未发布 | 生产切换阻断，不降级为 Tag |
| 只增加 `research-program` Role | Project 无代码变更即可使用该 Type |
| 添加普通 `focus` Tag | 不解析 Role、不触发行为 |
| 调用旧 `/ocgoal` | Prompt 不存在 |
| Type Role 试图放宽 archived 只读 | Project owner 拒绝 |

## 9. 本轮交付边界

本轮完成 A–F 的可执行纵切、Cockpit 产品呈现，以及 G 的独立 ExpertCompose 治理发布和 ScopeBinding。G 中真实生产
数据迁移仍需明确 Authority 目标，不能把本地发布凭据冒充生产 cutover receipt。未完成的可信 invocation provenance
明确留作 Contexture 能力，不能用客户端自报 `acting_role` 伪实现。
