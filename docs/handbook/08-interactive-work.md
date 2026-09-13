# 使用交互式 Agent

交互式工作适合需要你持续判断、探索、编码或调试的场景。可以从本机原生 Agent 进入，也可以从 Cockpit 的执行现场进入；两者必须解析到同一 Project、Workspace 和可选 Task。

## 方式 A：直接在项目目录使用 Agent

1. 在已接入机器进入 Project 的已绑定仓库根目录。
2. 启动 Codex、Claude Code 或 Pi。
3. 先让 Agent 报告当前 Project、目录和 OC 连接状态。
4. 用自然语言说目标；需要跟踪时让它按[工作规划](07-plan-and-track-work.md)预览 Task。
5. 完成后把必要 findings/acceptance 写回 Task，再提交代码或文档到原本的权威系统。

如果当前目录没有 Project 锚，OC 能力应保持关闭或只提供接入提示，不得根据目录名猜 Project。

## 方式 B：从 Cockpit 进入执行现场

从 Project 或 Task 选择“开始工作”。理想入口自动继承：

- 当前 Project；
- 当前账号在该 Project 最近使用的已绑定 Workspace；
- 该 Workspace 所在机器上最近使用或唯一可用的 Agent；
- 从 Task 进入时的 Task Context；
- 从原页面返回的路径。

用户只在存在多个真实可用选项且最近使用事实不能消歧时选择机器、Workspace 或 Agent。Project 的共享自动执行路线不能代替当前账号的现场环境。进入后是上游原生响应式现场，terminal、chat、files、WebSocket/SSE 不经 Panel 复制；首次 Provider 登录需要在顶层页面完成。

## 三种 Session Context

| Context | 何时使用 | 必须关联什么 |
| --- | --- | --- |
| 临时现场 | 快速探索，不属于某个 Project | 机器、Agent，可选目录 |
| Project 现场 | 在项目中探索但尚未形成 Task | Project、已确认 Workspace |
| Task 现场 | 执行一张明确 Task | Project、Task、Workspace、Context activation |

从 Task 点击“开始工作”应直接创建 active collaboration。空白 Session 或事后关联默认只处于 pending；进入 Task 协作时，系统幂等投递 Task Context 并记录 activation receipt，不另建 Session。

## 恢复已有现场

“工作台 → 运行中心 → 全部现场”按需要处理、运行中、可继续、最近完成组织。恢复时核对机器、Agent、Workspace、Project 和 Task。Session 的实时状态以运行 Provider 为准；OC 只保存关联引用。

未绑定团队 Task 的 Session 只属于创建它的账号，包括已经带有 Project 上下文的直接现场；它只会出现在该账号已接入 Host 的候选列表和运行中心。绑定到团队 Task 后，它才成为团队工作现场，其他 active 成员可从同一 Task 查看和恢复；解除绑定后恢复为个人现场。不能把同事未绑定的 Session 附加到自己的 Task，也不能用未知 Host 归属绕过这条边界。

如果 Provider 暂不可达，页面应显示“现场暂不可用”，不能把 Session 当作不存在。稍后重试同一 ref，不新建替代现场。

## 结束工作

1. 若有关联 Task，确认 notes、findings 和 acceptance 已更新。
2. 检查 Task 状态是否符合证据；不要只根据终端退出码宣布完成。
3. 结束或归档 Session。解除 Task 关联不会删除 Provider 现场。
4. 回到 Project 任务页复核结果，刷新一次。
5. 对可复用结论按[知识生命周期](11-information-and-knowledge.md)沉淀。

## 可选命令入口

自然语言是默认入口。高级用户可使用：

- `/oc status|upgrade|repair|leave`：管理本机 OC Client；
- `/project`：查看、绑定或同步当前 Project；
- `/ask`：只分析，不写 Task；
- `/do`：从一句意图到直接完成或规划预览；
- `/next`：只看真正需要人的事项；
- `/work`、`/result`：查看 Task/DAG 和执行结果；
- `/learn`：经确认后把本次经验分流到正确落点。

Codex 等不支持 slash 的客户端通过本地命令规范提供同一语义，用户不应因换 Agent 学第二套业务流程。

## 完成标准

- 从项目目录和 Cockpit 进入时解析同一 Project/Workspace。
- 直接 Project 现场不制造 Task，能返回原 Project，并只对创建者可见。
- 从 Task 进入后能读取明确 Context，且结果回到同一 Task。
- Session 可恢复、可结束，Provider 不可达时不制造假终态。
- 代码和文件结果留在真实工作目录；OC 保存业务摘要与引用，不复制整个现场。

## 下一步

- **推荐**：完成后先回到原 Project/Task 验收，再按[信息与知识](11-information-and-knowledge.md)判断是否需要沉淀。
- 现场工作变成跨 Session、跨人或需正式验收时，从原 Session 升级为 Task，回到[规划与跟踪](07-plan-and-track-work.md)，不要另开一份工作。
- 没有新的沉淀或阻塞时，回到[“今天”](06-daily-loop.md)继续日循环。
