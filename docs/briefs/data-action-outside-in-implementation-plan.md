# 数据 + 动作：第一轮（由外而内）实施计划

> 状态：已实施（2026-11-22），分支 `feat/data-action-round1`，见[交接](data-action-round1-handoff.md)。本文保留为计划原文。日期：2026-11-22。基线：master `45637975e`。
> 设计：[由外而内的统一设计](data-action-outside-in-design.md)。事实依据：[代码级盘点](oc-data-action-inventory/README.md)。
> 之后的第二轮：[第二轮待办](data-action-round2-backlog.md)。
> 本文中的文件路径来自盘点和对当前代码的查看；动手前每一步仍需对照当时的代码，行号和文件可能已经变化。

## 〇、开始前已确认的事项（2026-11-22）

- 被删功能的现有数据全部按测试数据处理，不保留、不迁移。
- 内置成员 `team/mcp-canary` 随外部工具转发一起删除（包 D9）。
- 在独立分支上实施，全部完成并验证后再合入 master；不直接在 master 上做。
- 建议拆成三个目标依次进行：S0 + S1（基线与删除）；S2 至 S4（动作登记、后端补齐、新动作）；S5 + S6（前端）。
  第一个目标的前提已齐备。后两个目标开始前还需要：定下会话记录、自述、沉淀目标位置的存放方式；
  核实 `/v1/workspaces/observe` 的调用方和团队草案通不过批准的原因；15 个新动作的措辞过一遍；重画第 3 版示意图。
- 尚未答复、按默认处理的一项：工作 › 项目自动化页本轮只删其中「机器上的定时」一块，整页去留留给第二轮。
- 第一个目标的完成标准：开发机上的检查不比 S0 基线差、生成物已重新生成、交接文档写好；真机验证交给测试机。

## 一、这一轮做什么，不做什么

**做**：Agent、项目、工作、团队四个资源，按设计稿统一成「数据 + 动作」和一个页面模板；执行设计稿第八节的删除。

**不做**：

- 自动化页签（中控、消息、执行与托管、定时）不改。
- 连接与身份（登录、认领、设备授权、Agent 接入流程、凭证、成员）不改。
- 系统页签不改。
- 工作和项目里页面上看不出来的后端问题（负责人的四套表达、状态词、多种读法、Root 任务规则、两套回收机制等）不改，留给第二轮。

**这一轮对不做范围的两处必要触碰**：

1. 自动化页签之外的定时相关全部删除（知识同步排程、团队例行任务、工作 › 项目自动化页里的「机器上的定时」一块）。自动化 › 定时页本身不动。
2. 右栏 Review 读取自动化已有的「等你」数据，只读，不改它的计算。

## 二、原则

1. **先删后建。** 先把确定要删的拿掉，再扩展动作登记，最后换页面。删完之后每一步面对的代码都更少。
2. **每个阶段可以单独合入、单独回退。** 阶段内再按「包」拆成独立提交。
3. **页面和它的后端一起删。** 不留只有后端没有入口、或只有入口没有后端的半截功能。
4. **现有数据按测试数据处理（已确认）。** 被删功能的数据不做保留和迁移。
5. **动作登记只做加法。** `GET /v1/actions` 新增字段，不改旧字段的含义，已安装的旧客户端仍能显示原来的按钮。
6. **不为验证去触发 CI。** 提交带 `[skip ci]`；真实机器上的验证交给测试机，见第九节。

## 三、阶段总览

| 阶段 | 内容 | 依赖 | 用户可见的变化 |
|---|---|---|---|
| S0 | 记录基线 | 无 | 无 |
| S1 | 删除：十个包 | S0 | 一批页面和入口消失 |
| S2 | 扩展动作登记 | S1 | 无（接口多了字段） |
| S3 | 后端补齐：会话、自述、变更通知、项目归档、团队草案 | S2 | 无 |
| S4 | 新增动作 | S2、S3 | 现有「交给 Agent」按钮变多 |
| S5 | 前端通用部件：模板、功能区、Review、Activity | S2 | 无（部件未接入） |
| S6 | 四个资源迁到模板，删旧页面 | S4、S5 | 四个页签换成新版式 |
| S7 | 文档、决策记录、交接 | S6 | 无 |

S5 可以和 S3、S4 并行。S6 内四个资源按 项目 → 工作 → Agent → 团队 的顺序，一个一个换。

## 四、S0：记录基线

目的是让后面每一步都能分清「我弄坏的」和「原来就坏的」。

- 在主检出目录用 `.venv/bin/python` 跑一遍后端检查，记下当前已知失败的清单（开发机上有若干项因环境原因本来就不过）。
- 记下当前节点数：Runtime MCP 440（Role 77、Skill 67、Tool 296），以及几处测试里写死的计数。
- 前端：`frontend/workspace` 的单元测试、`frontend/web` 与 `frontend/client` 的界面合同测试，记下基线结果。
- 在预览分支上已有第 2 版示意图；按设计稿重画第 3 版作为 S6 的验收对照。

## 五、S1：删除

每个包是一次独立提交。每个包都包含：后端模块与能力声明、HTTP 路由、表的删除迁移、前端页面与查询层、相关测试、
受影响的文档，以及第十节的「改动节点后的固定清单」。

表的删除沿用现有做法：追加一条删除迁移（参照 Work 的 `retired.drop.v1` 和 Account 的 `account.v4`），不改历史迁移。

| 包 | 删什么 | 主要位置 | 注意 |
|---|---|---|---|
| D1 | 意图图 | `oc_app/modules/project_intent/`、`oc_app/capabilities/project_intent/`、表 `project_intent_node`、路由 `/v1/project-intent/*`；前端项目页的「意图」页签、`query/views/intents.ts`、`frontend/contract/intent.ts` | 根模块 `project-intent` 整个从图里消失；Architecture MCP 里对应的业务域节点也要去掉 |
| D2 | 执行工作区 | `oc_app/modules/project/domain/workspace.py`、`application/workspace.py`、`adapters/objectdb_workspace_repository.py`、`objectdb_binding_repository.py`；Tool `project/list-project-workspaces`、`select-…`、`revoke-…`；路由 `/v1/project-workspace*`、`/v1/workspaces*`；表 `workspace_instance`、`project_execution_workspace`、`project_binding_ticket` | `/v1/workspaces/observe` 是桌面客户端上报用的公开路由：先确认客户端主进程是否还在调用，在调用就同时删客户端那一侧；文档位置为「项目 Git」的保存位置和 `record-knowledge-receipt` 依赖它，一并处理 |
| D3 | 项目的重复接口与残留表 | `/v1/project-context/list`、`/read`；表 `project_adoption_run`、`_checkpoint`、`_receipt`、`project_member` | 删表前确认没有读取方（盘点结论是只有建表语句或只有一处读取） |
| D4 | 长期文档保存规则、项目 Git 说明 | `project/resource/document-policy`、`resolve-document`、`update-document-policy`；`/v1/project-documents/*`；前端「长期文档保存规则」面板和「项目 Git」状态页 | 沉淀（knowledge promotion）还在用「目标位置」的解析：改成固定写入项目资料目录，再删规则 |
| D5 | 知识同步的绑定、排程、覆盖记录 | 表 `reconcile_binding`、`reconcile_coverage`；Tool `list-sync-bindings`、`put-sync-binding`、`set-sync-binding-state`；路由 `/v1/reconciliation/bindings`、`/binding`、`/binding/state`、`/binding/trigger`；前端知识同步页的绑定与排程表单 | 运行、方案、批准这条线保留，S3 把它收成会话记录；这个包只删空转部分 |
| D6 | Agent 能力页 | 只删前端 `surfaces/agent/provider-surface.tsx`、`provider-observation-surface.tsx` 和导航入口 | **常驻上报的后端整体不动**：Provider、定时任务、运行记录是自动化 › 定时页的数据来源；「外部连接」还被系统 › 信息集成和手机端读取。后端的去留放到第二轮 |
| D7 | 团队：能力优化 | SkillOpt、评测任务集、演化运行、例行任务：`oc_app/modules/team/providers/skillopt_sleep/`、`adapters/learning_filesystem.py`、`team/ops/develop` 与 `team/ops/operate` 里对应的 Tool、路由 `/v1/team/ops/tasksets`、`/runs`、`/run*`、`/routines`、`/routine/*`；前端「能力优化」页和「能力建设」页底部的 SkillOpt 面板；`pyproject.toml` 里的 SkillOpt 依赖 | 例行任务会在主机上装定时条目：删除前说明已有条目需要手工清理 |
| D8 | 团队：能力建设流水线与治理页 | `application/acquisition.py`、`adapters/acquisition_filesystem.py`、`capabilities/team/acquisition_tools.py`、`providers/discovery/`；路由 `/v1/team/ops/acquisition*`；前端 `team-acquisition.tsx`、治理页（含结构体检）、「能力建设」页 | 草案的创建、列表、审查、决定保留；版本与回滚保留为接口，S6 接到成员对象的「历史版本」 |
| D9 | 团队：外部工具转发 | `oc_app/capabilities/team/external_mcp/`、`tools/docs.py`、`tools/browser.py`、`tools/github.py`，以及声明里的 7 个外部绑定；116 个 Tool 节点；`team/windows-vps-operation` 的三个子角色（它们只是工具容器） | 内置成员本身保留。`team/area`、`team/goal` 被项目类型引用，不能动。`team/mcp-canary` 的职责就是验证外部接线，随本包一起删除（已确认） |
| D10 | 零散残留与两个动作 | 表 `work_board`、`oc_usage_event`、`oc_usage_cursor`、`oc_usage_status`、`oc_usage_authority`；团队记录里无调用方的 4 种类型；Work 里只有 5 个实现的 13 个上下文 Tool 节点中的重复项、走不到的完成规则分支、无前端调用的路由；动作 `work/next`、`agent/overview`；工作 › 项目自动化页里的「机器上的定时」一块；打不开的 Skill / Tool 对象页；外壳里到不了的「已隐藏」页 | 用量表由主机上的定时脚本和遥测服务写入：一并停掉写入方，否则会报错 |

**S1 的完成标准**

- 被删页面的旧地址跳到最近的新位置，不出现空白页或报错页。
- 后端检查的失败清单不多于 S0 的基线。
- 生成物（图种子、角色图谱、能力清单）已重新生成，节点数与测试里的计数一致。
- 自动化 › 定时页的行为与删除前一致。

## 六、S2：扩展动作登记

位置：`oc_app/capabilities/actions.py`（`Action`）、`action_catalog.py`、各模块的 `actions.py`、`frontend/contract/actions.ts`。

| 字段 | 取值 | 说明 |
|---|---|---|
| `target` | 空 = 集合；`project`、`task`、`agent`、`member` = 对象 | 现有语义本来就是「空表示整个模块」，只需增加 `agent`、`member` 两种对象 |
| `kind` | `agent`、`direct` | `agent` 复制一句话；`direct` 由页面执行 |
| `group` | `new`、`use`、`organize`、`review` | 只决定在功能区的位置 |
| `hint` | 中文一两句 | 悬停时显示。现有英文 `description` 是给 Agent 路由用的，保留不变 |
| `command` | 稳定的标识，如 `project.archive` | 只有 `direct` 动作有；前端按这个标识找到对应的处理（可能要弹表单或确认框）。前端不认识的标识不显示 |
| `order` | 整数 | 同组内的顺序 |

规则：

- `direct` 动作只进目录，不生成 Skill，不增加 MCP 节点。
- `agent` 动作的校验沿用现有三条（那句话里必须出现动作名、`uses` 不跨模块、有 `target` 才能用 `{target}`）。
- `GET /v1/actions` 的旧字段不变，新字段附加；可以按 `module` 和 `target` 筛选。
- 自动化模块现有的一个动作（`automation/review`）补上新字段的默认值，行为不变。

完成标准：新旧客户端都能读目录；目录里每个 `direct` 动作的 `command` 在前端有对应处理的清单（先列清单，S6 实现）。

## 七、S3：后端补齐

| 项 | 做什么 | 说明 |
|---|---|---|
| 会话记录 | 在知识同步保留下来的「运行 + 方案 + 批准」上收窄成会话记录：标题、会话时间、归属项目、一句概括、产出清单、状态（待批准、已归档、不归档）。提供按 Agent 列出的读接口 | 只存概括和提炼结果，不接收对话全文；上传入口对正文长度设上限。是否改名（现在叫 reconciliation）放到第二轮，这一轮只改对外的中文叫法 |
| 自述 | Agent 自己报告的「会什么、连着什么」的存放与读写 | 建议存成空间文件夹里的一页，用户能直接打开。需要一个写 Tool 和一个读接口。定时任务不写在这里 |
| `agent/inventory` 改写 | 盘点结果写自述；定时任务照旧走常驻上报 | 现在的过程文档后半段在默认安装里做不成 |
| Agent 的变更通知 | 会话归档完成、盘点完成时发一条变更 | 现有通知只有 `project.change`、`team.change`、`work.change`；Activity 需要 Agent 这一类 |
| 项目归档给页面 | 增加页面可调用的归档（以及暂停、恢复）接口 | 现在只有 Agent 能做 |
| 团队草案统一 | 只保留一处批准规则：批准前做完整审查并带上摘要。`team/capture` 与新动作「招新成员」产出的草案正文必须是审查能接受的格式；过程文档里写明 | 盘点结论：多数草案现在通不过批准；手机端和一处页面绕过了审查。手机端改为调用同一条路径 |
| 候选成员状态 | 草案对应的候选在成员列表里以「培养中」出现 | 由草案列表在读取时合成，不新建表 |

完成标准：每项有后端检查；会话、自述各有一条从 Agent 写入到页面读出的完整用例。

## 八、S4：新增动作

每个动作 = 一条登记 + 一份过程文档（`actions/<name>.md`）。名称和那句话是暂定的，实施时可改。

| 动作（暂定名） | 资源 | 作用于 | 分组 | 用到的现有 Tool | 依赖 |
|---|---|---|---|---|---|
| 带上开工 `project/use` | 项目 | 对象 | Use | `project/get-project`、`project/resource/list`、`read` | 无 |
| 新建子项目 `project/create`（带上级） | 项目 | 对象 | New | 现有 `project/create` 的过程加一个上级参数 | 无 |
| 整理全部 `project/organize-all` | 项目 | 集合 | Organize | `project/list-projects` 加逐个整理 | 无 |
| 拆成任务 | 项目 | 对象 | Use | 现有 `work/plan`，那句话带上项目名 | 无 |
| 去领任务 `work/take` | 工作 | 集合 | Use | `work/claim/*` | 无 |
| 领这个任务 `work/take`（带任务） | 工作 | 对象 | Use | `work/claim/claim-task` 等 | 无 |
| 拆成子任务 `work/split` | 工作 | 对象 | New | `work/planning/*` | 无 |
| 归档这次会话 `agent/archive-session` | Agent | 对象 | New | 会话记录的写入、项目资料的读 | S3 会话记录 |
| 整理会话 `agent/organize-sessions` | Agent | 对象 | Organize | 同上，带范围（项目、时间段） | S3 会话记录 |
| 接着上次干 `agent/resume` | Agent | 对象 | Use | 会话记录的读、项目资料的读 | S3 会话记录 |
| 全部盘点 | Agent | 集合 | Organize | 现有 `agent/inventory`，那句话改为对每个 Agent 说一遍的提示 | S3 自述 |
| 招新成员 `team/hire` | 团队 | 集合 | New | `team/ops/inspect/*`、`team/ops/govern/create-draft` | S3 草案统一 |
| 让它来做 `team/assign` | 团队 | 对象 | Use | `team/ops/inspect/get-role` | 无 |
| 整理团队 `team/organize` | 团队 | 集合 | Organize | `team/ops/inspect/*`、`create-draft` | S3 草案统一 |
| 盘点缺什么 `team/gaps` | 团队 | 集合 | Organize | `team/ops/inspect/*`（只读） | 无 |

约束沿用现有规定：一个动作的 `uses` 只能绑定本模块的节点，跨模块的步骤写在过程文字里由 Agent 自己打开。
「归档这次会话」要读项目资料，属于跨模块，按这个约定处理。

每新增或改动一个动作正文，都要走第十节的固定清单。

完成标准：每个新动作在一个真实 Agent 里从头到尾执行过一次（这一步在测试机上做，见第九节）。

## 九、S5 与 S6：前端

### 9.1 S5：通用部件（位置在 `frontend/workspace/src`）

| 部件 | 说明 | 取代 |
|---|---|---|
| 资源页模板 | 新增一个版式：功能区、集合、对象、右栏；两种状态 | 四个资源现在用的六七种版式 |
| 功能区 | 读动作目录，按 `module` 加 `target` 取出动作，按 `group` 分块；圆点区分两种动作 | `surfaces/actions/module-actions.tsx` |
| 悬停浮层 | 命令名、`hint`、那句话 | 现在的 `title` 提示 |
| 已复制提示条 | 点击后出现在功能区下方 | 现在的弹出气泡 |
| Review 栏 | 读「等你」数据，按资源和对象筛选；四种卡片各自调用现有的决定接口 | 沉淀审核页、治理的人工审核、知识同步的批准、任务详情里的回答 |
| Activity 栏 | 读变更记录，按资源和对象筛选；回执置顶 | 无（新增） |
| 命令面板接入 | 把动作目录接进现有命令面板 | 现有面板只有导航命令 |
| 直接执行动作的处理表 | `command` 标识到处理函数的映射；每个处理沿用现有的表单、确认框和接口 | 散落在各页面里的按钮 |

版式约束沿用现有视觉规范：从基础控件和令牌出发，不写死颜色，界面文字用普通中文，不出现内部术语。

### 9.2 S6：四个资源迁移

每个资源一次提交：接入模板 → 核对功能不少 → 删除旧页面文件与路由 → 旧地址跳转。

| 资源 | 集合 | 对象 | 二级页签 | 删掉的旧文件（主要） |
|---|---|---|---|---|
| 项目 | 项目树 | 概况；内容（目录树加正文，就地编辑） | 无 | `surfaces/space/space-surface.tsx` 里的概况、意图、长期文档、沉淀审核各视图 |
| 工作 | 看板、依赖图 | 概况；内容（协作材料六份）；进展 | 看板 · 依赖图 | `surfaces/work/` 里任务详情与执行详情的两套分栏、内嵌新建表单的旧入口 |
| Agent | 已连接卡片 | 概况；会话；自述 | 已连接 · 接入新 Agent | `surfaces/agent/agent-knowledge.tsx`、能力页两个文件、接入抽屉（内容搬进二级页签，文字不改） |
| 团队 | 成员列表（我沉淀的、内置、培养中） | 概况；正文与能力 | 无 | `surfaces/operations/team-operations.tsx`、`team-panorama.tsx`、`team-graph.tsx`、`team-acquisition.tsx`、`team-object.tsx` 的大部分 |

同时更新：导航模型（`app/navigation/navigation.model.ts` 去掉已删的二级入口）、界面登记表（`frontend/web/surfaces.yaml`）、路由解析里的旧地址跳转。

**手机端**：这一轮只做两件事——团队草案的批准改走统一路径；被删页面对应的手机入口去掉。手机端版式不重做。

**完成标准（逐个资源核对）**

- 设计稿第五节该资源的每个动作都在功能区里，悬停能看到那句话，点击能复制。
- 没选对象和选了对象时，功能区内容不同，且没有变灰的命令。
- 原来在这个页签里能做、且没有列入删除的每一件事，现在仍能做到。
- 让一个 Agent 执行一个动作后，Activity 出现回执；需要决定的改动出现在 Review，就地处理后消失。
- 没有英文内部术语外露。

## 十、改动 MCP 节点后的固定清单

每次增删改 Role、Skill、Tool 或动作正文后都要做，否则检查会失败：

1. `oc_app/bootstrap/runtime_instruction_reviews.py` 里的指令审阅钉和导航表（Architecture 一侧的文字在 `oc_app/architecture/instruction_reviews.py`）。
2. `tools/architecture/generate_graph_seed.py --write`。
3. `tools/architecture/generate_mcp_role_map.py`。
4. `tools/distribution/compile_capability_manifest.py`。
5. `tools/architecture/contracts/oc_app/capabilities.yaml` 及其中的 Tool 总数。
6. `tools/verification/deployment_contract/wire-baseline.json`。
7. 几处写死计数的测试：`test_runtime_instruction_reviews*.py`、`test_graph_managed.py`、`check_routing_surface.py`、`check_application_root.py`、`check_single_facade_host.py`（路由数）。
8. 已有实例的升级：被删的种子节点要进 `graph_admin compatibility` 报告的 `core_nodes_retired`，这样已有实例通过正常的核心升级去掉它们。
9. 相关的四层文档：产品说明、手册、设计章节、生成的角色图谱页。

## 十一、兼容与数据

- **旧客户端**：已安装的桌面客户端自带界面。动作目录只做加法，旧客户端继续显示原有按钮；被删的接口在旧客户端上表现为该页读取失败。
  因此 S1 的服务端删除和客户端新版本要一起发布，或者先发客户端再升级服务端。发布顺序由测试机一侧决定。
- **已有实例**：删表通过迁移完成；被删的图节点通过核心升级去掉。
- **旧地址**：所有被删页面的地址跳转到最近的新位置，写进路由解析的旧地址表。
- **主机上的残留**：团队例行任务在主机上装过定时条目的，需要手工清理；用量采集的定时脚本同理。

## 十二、验收清单（面向使用者）

1. 四个页签的版式完全一致：功能区、集合、对象、右栏。
2. 在任意一个页签里选中一样东西，功能区只显示它的动作。
3. 鼠标放到带圆点的命令上能看到那句话，点击后复制成功，粘贴到 Agent 里能执行。
4. Agent 做完后回到 OC，不刷新就能在 Activity 看到回执。
5. 沉淀、归档方案、团队草案、任务提问，都能在右栏就地处理。
6. 知识同步、Agent 能力、意图、长期文档保存规则、能力建设、能力优化、治理这些页面不再出现，访问旧地址会被带到新位置。
7. 自动化、系统两个页签和连接流程与之前一致。
8. 自动化 › 定时页与之前一致；其它页面上不再有任何定时相关内容。

## 十三、交给测试机的事项

开发机上没有真实 Agent、真实部署和桌面客户端运行环境。以下在测试机上完成，并记录结果：

- 每个新动作在真实 Agent（至少 Claude Code 和 Codex）里完整执行一次。
- 桌面客户端里四个页签的新版式和复制行为（剪贴板在桌面与网页上的实现不同）。
- 已有实例从旧版本升级：删表迁移和图节点退役是否顺利。
- 旧客户端连接新服务端、新客户端连接旧服务端的表现。
- 手机端团队草案批准。

## 十四、风险与未决

| 项 | 说明 |
|---|---|
| 团队草案格式 | 现有草案为什么通不过批准，盘点是按代码读出来的，没有实际运行验证。S3 开始前先在测试实例上复现 |
| `/v1/workspaces/observe` | 是否仍被客户端调用未核实，D2 开始前确认 |
| 沉淀的目标位置 | D4 删保存规则后，沉淀写到哪里需要一个固定规则 |
| 会话记录与自述的存放 | 本计划给了建议，实施时定 |
| 「Agent 已开始执行」的中间状态 | OC 能否感知未核实；本轮不做 |
| 断开单个 Agent、改名 | 依赖连接范围内的能力，本轮只留命令位置或不显示，实施时定 |
| 新动作的名称与措辞 | 全部暂定 |
| 工作 › 项目自动化页 | 本轮只删其中「机器上的定时」一块；整页是否搬到自动化页签，留给第二轮 |

## 十五、这一轮结束时要留下的东西

第二轮要能冷启动，所以这一轮结束时必须落到文档里：

1. 一份交接：每个阶段实际做了什么、与本计划的出入、哪些检查没有跑、测试机上各项的结果。
2. 更新[第二轮待办](data-action-round2-backlog.md)：把本轮实际解决的条目标成已解决，把本轮新发现的问题加进去。
3. 一条决策记录（ADR）：「数据 + 动作」作为统一抽象、功能区由动作登记生成、手工操作登记为动作、删除了哪些能力及理由。
4. 重新生成盘点里的三份机器骨架（路由、建表语句、MCP 节点），让第二轮从准确的现状出发。
