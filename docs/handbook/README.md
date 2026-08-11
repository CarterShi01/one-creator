# OC 语义说明书

这里是 `one-creator` 面向人的语义说明书入口。机器承重的核心语义投影归
`brain-mcp/app/semantic/`；业务真相仍属于 current design、五域声明、代码契约与运行时 authority。

## 目录

```text
brain-mcp/app/semantic/cards/      精选核心语义投影源
brain-mcp/app/semantic/schema/     卡片结构
brain-mcp/app/semantic/compiler/   确定性编译器
brain-mcp/app/semantic/dist/       消毒 core export 与报告
```

## 命令

```bash
python brain-mcp/app/semantic/compiler/build.py
python brain-mcp/app/semantic/compiler/build.py --check
python brain-mcp/app/semantic/compiler/validate.py
python brain-mcp/app/semantic/compiler/inventory.py --cockpit-root ../oc-cockpit
```

## 写卡纪律

- 文件名必须等于 `<card-id>.yaml`；稳定 ID 人工评审，不让 LLM 自动命名。
- 一个事实只在 authority 里维护；卡片用 `source_refs` 指回，不复制整章。
- `implementation_status` 与 `deployment_status` 分开；没有部署证据就是 `unknown`。
- 动态 Memory/runlog/Artifact 正文不写进卡片，运行时按稳定 ref 和 principal scope 读取。
- `exposure: private` 的卡不能声明 `partner` audience。
- 可执行 Action 不写卡：Schema、权限、executor 与 authorization 归 ToolDescriptor/MCP 工具契约。

<!-- HANDBOOK-INDEX:START -->
| ID | 类型 | 摘要 | 实现 | 部署 |
|---|---|---|---|---|
| `concept.cockpit.snapshot` | concept | 多个私域 authority 经白名单与人分辨率投影后的实时 metadata read-model；null、空数组与零保留不同含义。 | verified | deployed |
| `concept.context.carrier` | concept | 一条 carrier 是「真实存在、有地址的东西」，exposure 说它怎么到 LLM 手里(injected/documented/flowed/none)；domain.yaml 的 carriers[] 是出生控制，context/domain.yaml 的 resources.read 是 context_read 合法 scheme 的单一真相源。 | implemented | deployed |
| `concept.context.context-plane` | concept | 上下文的横切面：五域回答“工作怎么分配”，Context 回答“每一层的上下文用什么承载、按什么规矩流动”；它与五域正交，不是第六个域。 | implemented | not_deployed |
| `concept.context.records` | concept | 住 git、经 repo:// 读的文档条目；tier 2 长期档记“系统的状态”(6 文种)，tier 1 单期档记“一次改变的状态”(3 文种)，两档共用一台生命周期机器。 | implemented | partial |
| `concept.goal.area` | concept | 永不结束的长期领域；持有注意力配额、健康标准和一等对象语汇，不会进入 done。 | verified | deployed |
| `concept.goal.goal` | concept | 有 horizon 和可验证 success 的阶段性成果；属于一个 Area，可完成、放弃或到期复盘。 | verified | deployed |
| `concept.infra.component` | concept | Infra 中非 Machine/Hand 的机制、硬件或账号能力原子；声明提供什么、依赖什么、健康和恢复方式。 | verified | deployed |
| `concept.infra.hand` | concept | 某个 Engine 在某台 Machine 上可实际执行的具体席位；Role 的 Engine/Hand 绑定说明工作由哪个席位完成。 | verified | deployed |
| `concept.infra.infra` | concept | 系统可调动的产能和运行资源声明域；回答“靠什么跑”，并提供 Machine、Hand、Component 的唯一读门。 | verified | deployed |
| `concept.infra.machine` | concept | 可承载 Engine、服务与数据的计算节点；描述平台、位置、健康和恢复方式，不是 Task 的执行身份。 | verified | deployed |
| `concept.memory.artifact` | concept | WorkItem 正式接受的逻辑交付物；Artifact Index 只保存 refs 与生产/验证元数据，正文留在原 authority。 | verified | unknown |
| `concept.memory.memory` | concept | 为未来上下文编译保留的精选、累积知识；全局层跟人走，项目层随项目作用域隔离。 | verified | deployed |
| `concept.memory.runlog` | concept | 对话和运行细节的项目级流水层；用于追溯与后续筛选上浮，不应全部灌入有界长期 Memory。 | designed | not_deployed |
| `concept.project.project` | concept | 有终点的多步交付与唯一归属容器；单值属于 Area，可同时服务多个 Goal，但不保存快变 Card 列表。 | verified | deployed |
| `concept.system.brain-mcp` | concept | OC 的中央协议、身份、权限、WorkItem、Context、Command、Event 与投影控制内核；它不是中央规划 Agent，也不持本地 Task runtime。 | verified | deployed |
| `concept.system.cockpit` | concept | 系统在人的吸收上限上的生命周期投影；把无界底层压成收件箱、运行、记录、地图和常驻意图入口。 | verified | deployed |
| `concept.system.one-creator` | concept | 超级个体的上下文操作系统；在人与 Agent 的边界上把上下文编译到接收者恰好能吸收、又不丢核心意图的分辨率。 | verified | deployed |
| `concept.system.semantic-catalog` | concept | 当前系统真相面向 Cockpit Bot 的有界语义投影；按问题检索少量概念、页面、动作和后台 trace 卡片。 | verified | not_deployed |
| `concept.task.card` | concept | Storage Work Unit 内的细粒度执行节点；Backlog markdown 持有状态、依赖边、评论与结果。 | verified | deployed |
| `concept.task.record` | concept | metadata-only 的持久回执索引；保存发生了什么、谁做、结果、证据引用和 domain mutation approval receipt，不复制源正文或草案 payload。 | verified | deployed |
| `concept.task.run` | concept | Backlog Card 的一次具体执行尝试；由 principal oc.db 的 lease/run-event 持有并发与事件事实。 | verified | deployed |
| `concept.task.task` | concept | OC 的本地执行单元；物理形态是 Storage Work Unit 内的 Backlog Card，依赖关系也落在 Backlog markdown。 | verified | deployed |
| `concept.task.work-item` | concept | 一次完整业务改变及其 Project 级共享 Context、执行约束、正式 Artifact 与整体验收对象。 | verified | unknown |
| `concept.team.agent` | concept | 可被 Backlog Card 分配职责的逻辑身份；通过 Team Role/AgentCard 表达，与具体 Engine、Hand 和 Machine 解耦。 | verified | deployed |
| `concept.team.engine` | concept | 执行 Agent 的软件类型，例如 Hermes、Claude Code 或 Codex；可替换，不等于逻辑 Agent 或具体运行席位。 | verified | deployed |
| `concept.team.profile` | concept | Agent 身份在某平台上的配置包；组合 SOUL、模型、记忆、skills、工具和凭据，但不是文件系统安全沙箱。 | verified | deployed |
| `concept.team.team` | concept | 管理 Agent 身份、角色路由和可分发能力资源的声明域；回答“谁能做、缺什么本事”。 | verified | deployed |
| `surface.system.cockpit` | surface | 面向人的统一入口；读取生命周期页和对象页，并从右侧意图栏发起问、定、派、控、记。 | verified | deployed |
| `trace.system.dynamic-context` | trace | Panel 认证终端用户并委派范围，Cockpit-only 核心读面再按 exposure、对象 authority 与预算收窄正文。 | verified | not_deployed |
<!-- HANDBOOK-INDEX:END -->
