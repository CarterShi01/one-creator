# OC 语义说明书

这里保存 `one-creator` 面向 Cockpit 的**核心语义投影**。业务真相仍属于 current design、五域声明、代码契约与运行时 authority；卡片只放有来源的摘要、关系、权限、成熟度和入口。

## 目录

```text
schema/       卡片结构
cards/        一张卡一个 YAML，按 owner domain 分目录
compiler/     纯加载/校验/编译与 CLI
.gen/         可重建的 Cockpit 核心包与覆盖报告
```

## 命令

```bash
python docs/handbook/compiler/build.py
python docs/handbook/compiler/build.py --check
python docs/handbook/compiler/validate.py
python docs/handbook/compiler/inventory.py --cockpit-root ../oc-cockpit
```

## 写卡纪律

- 文件名必须等于 `<card-id>.yaml`；稳定 ID 人工评审，不让 LLM 自动命名。
- 一个事实只在 authority 里维护；卡片用 `source_refs` 指回，不复制整章。
- `implementation_status` 与 `deployment_status` 分开；没有部署证据就是 `unknown`。
- 动态 Memory/runlog/Artifact 正文不写进卡片，运行时按稳定 ref 和 principal scope 读取。
- `exposure: private` 的卡不能声明 `partner` audience。

<!-- HANDBOOK-INDEX:START -->
| ID | 类型 | 摘要 | 实现 | 部署 |
|---|---|---|---|---|
| `action.cockpit.ask` | action | 依据本地语义目录与当前裁剪快照解释系统、页面、对象、状态和入口；需要正文或领域判断时再显式穿透。 | verified | not_deployed |
| `action.context.read` | action | 根据稳定引用读取 Panel 已鉴权接收者委派范围内的正文；核心再与项目 exposure、对象 authority 和本轮预算求交。 | verified | not_deployed |
| `concept.cockpit.snapshot` | concept | 多个私域 authority 经白名单与人分辨率投影后的实时 metadata read-model；null、空数组与零保留不同含义。 | verified | deployed |
| `concept.goal.area` | concept | 永不结束的长期领域；持有注意力配额、健康标准和一等对象语汇，不会进入 done。 | verified | deployed |
| `concept.goal.goal` | concept | 有 horizon 和可验证 success 的阶段性成果；属于一个 Area，可完成、放弃或到期复盘。 | verified | deployed |
| `concept.infra.component` | concept | Infra 中非 Machine/Hand 的机制、硬件或账号能力原子；声明提供什么、依赖什么、健康和恢复方式。 | verified | deployed |
| `concept.infra.hand` | concept | 某个 Engine 在某台 Machine 上可实际执行的具体席位；TaskAttempt 可记录 handRef 以说明工作在哪里完成。 | verified | deployed |
| `concept.infra.infra` | concept | 系统可调动的产能和运行资源声明域；回答“靠什么跑”，并提供 Machine、Hand、Component 的唯一读门。 | verified | deployed |
| `concept.infra.machine` | concept | 可承载 Engine、服务与数据的计算节点；描述平台、位置、健康和恢复方式，不是 Task 的执行身份。 | verified | deployed |
| `concept.memory.artifact` | concept | Task 交付的命名结果与证据集合；Task Store 默认保存 URL/ref Part，正文由引用指向的 authority 持有。 | verified | unknown |
| `concept.memory.memory` | concept | 为未来上下文编译保留的精选、累积知识；全局层跟人走，项目层随项目作用域隔离。 | verified | deployed |
| `concept.memory.runlog` | concept | 对话和运行细节的项目级流水层；用于追溯与后续筛选上浮，不应全部灌入有界长期 Memory。 | designed | not_deployed |
| `concept.project.project` | concept | 有终点的多步交付与唯一归属容器；单值属于 Area，可同时服务多个 Goal，但不保存快变 Task 列表。 | verified | deployed |
| `concept.system.brain-mcp` | concept | OC 的中央协议、身份、权限、Task、Context、Command、Event 与投影控制内核；它不是中央规划 Agent。 | verified | deployed |
| `concept.system.cockpit` | concept | 系统在人的吸收上限上的生命周期投影；把无界底层压成收件箱、运行、记录、地图和常驻意图入口。 | verified | deployed |
| `concept.system.one-creator` | concept | 超级个体的上下文操作系统；在人与 Agent 的边界上把上下文编译到接收者恰好能吸收、又不丢核心意图的分辨率。 | verified | deployed |
| `concept.system.semantic-catalog` | concept | 当前系统真相面向 Cockpit Bot 的有界语义投影；按问题检索少量概念、页面、动作和后台 trace 卡片。 | verified | not_deployed |
| `concept.task.attempt` | concept | Task 的一次带租约执行尝试；记录 executor、Hand、心跳、revision 和结果，用于并发与晚到写保护。 | verified | unknown |
| `concept.task.hermes-card` | concept | Hermes Kanban backend 内部的工作节点；可承载 DAG 和原生事件，但不等于全系统 Task。 | verified | deployed |
| `concept.task.record` | concept | metadata-only 的持久回执索引；保存发生了什么、谁做、结果和证据引用，不复制源正文。 | verified | deployed |
| `concept.task.run` | concept | backend 对工作的一次具体执行；现有 Cockpit RunProjection 主要表达 Hermes Card 的执行细节和兼容状态。 | verified | deployed |
| `concept.task.task` | concept | 跨会话可跟踪的 A2A-native 有状态工作单元；连接 Project/Goal 与 Team Agent、Infra Hand、Artifact 和 Record。 | verified | unknown |
| `concept.task.work-item` | concept | 人分辨率的粗粒度工作创建对象；在线协议表示是 Brain-owned A2A Task，不是新的 Store 或状态机。 | implemented | unknown |
| `concept.team.agent` | concept | 可被 Task 分配或选择为 coordinator 的逻辑身份；通过 AgentRef/AgentCard 表达，与具体模型进程和机器解耦。 | verified | deployed |
| `concept.team.engine` | concept | 执行 Agent 的软件类型，例如 Hermes、Claude Code 或 Codex；可替换，不等于逻辑 Agent 或具体运行席位。 | verified | deployed |
| `concept.team.profile` | concept | Agent 身份在某平台上的配置包；组合 SOUL、模型、记忆、skills、工具和凭据，但不是文件系统安全沙箱。 | verified | deployed |
| `concept.team.team` | concept | 管理 Agent 身份、角色路由和可分发能力资源的声明域；回答“谁能做、缺什么本事”。 | verified | deployed |
| `surface.system.cockpit` | surface | 面向人的统一入口；读取生命周期页和对象页，并从右侧意图栏发起问、定、派、控、记。 | verified | deployed |
| `trace.system.dynamic-context` | trace | Panel 认证终端用户并委派范围，Cockpit-only 核心读面再按 exposure、对象 authority 与预算收窄正文。 | verified | not_deployed |
<!-- HANDBOOK-INDEX:END -->
