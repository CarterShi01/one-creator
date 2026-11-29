---
doc: plan
title: "共享上下文空间：分批实施、迁移与验收计划"
status: draft
owner: architect
workitem_ref: "workitem://one-creator/wi_20261127"
summary: "以八个里程碑、二十八个有依赖的工作包交付共享上下文闭环；先证明价值，再调整模型，逐项验证兼容、迁移、失败与回退。"
---

# 共享上下文空间：实施计划

## 0. 怎样使用这份计划

方向见[产品意图](../../../briefs/shared-context-space-product-intent.md)，合同见[详细设计](spec.md)。
基线为 `cbe73d284`，包含新私有分享、类型管理、专家市场与变更历史。
同时承接[前项交接](../../wi_20261126-product-evolution/reports/report-handoff.md)及原 47 项/L01-L04；
本计划不重复造其功能，也不把尚需 Linux、真实身份或正式发行验证的项目视为已经通过。

实施交接：[Project 内容 owner 冻结报告](../reports/report-project-content.md)
记录 W12-W15 切片的精确接口、元数据/提升幂等及组合层接线；不替代发布 Gate。

**本次交付是文档，不表示已经开始下面的业务实现，也不表示生产数据迁移已获批准。**
所有工作包当前均未实施。不得把文档写完、夹具通过或一个页面完成标成整项 done。

这是一项跨模型、协议、存储、前端与交付的改动，不按“连续运行十小时”组织：

- 先完成一个很小但真实的纵向闭环，检查产品收益，再承担大迁移成本。
- 每包有边界、真实前置、输出和验证；完成一包即留下可重读证据。
- 代码变更遵循现有门禁，遇到部分写入、过期批准或迁移歧义就停在明确位置。
- 不预设必须使用多个 Agent；有独立上下文和文件边界时才并行，公共生成物严格串行。
- 如果所有者明确说“按推荐方案实施”，视为签收设计中的推荐方向，不反复询问相同产品决定；
  真实数据迁移、丢弃新写入的回退、发送分享、发布和对外操作仍需相应授权。

## 1. 为什么按这个顺序

不能先把三个 Tab 各自重写，再最后“接上上下文”：

1. 没有一条可用的组合旅程，无法证明新模型带来价值。
2. 没有稳定事项身份，Work UI、接力与结果来源都可能随依赖变化。
3. 没有源版本与预算合同，目录变自由后可能只是把更多无关正文喂给 Agent。
4. 没有同步 portability，资料和方法能在本机用，却不能正确分享和导入。
5. 没有真实快照预演，干净测试库成功也不能证明旧数据能升级。

推荐发布顺序是：**基线与合同 → 单事项纵向证明 → 三个 owner 演进 → 统一体验 →
兼容/迁移演练 → 实机验收**。
R2/R3/R4 可在 G1 后有边界地并行开发，但不是先后无关的三个产品。

## 2. 八个里程碑

| 阶段 | 工作包 | 可交付结果 | 放行门 |
|---|---|---|---|
| R0 基线与合同 | W01-W03 | 可重跑基线、模型样例、明确推荐决策和夹具 | G0：合同签收 |
| R1 最小纵向闭环 | W04-W07 | 现有主题/方法/单 Task 的精选输入、续做与成果回流 | G1：证明无需新平台也能完成核心价值 |
| R2 稳定 Work | W08-W11 | 稳定事项、两类依赖、整体状态和执行门 | G2：归属/执行/迁移不变量 |
| R3 通用 Project | W12-W15 | 自由内容树、元数据、文件迁移、兼容包与页面 | G3：正文与历史无损 |
| R4 方法型 Team | W16-W18 | 无 Hand 的业务职责、方法索引、草案与市场/分享 | G4：原生图与版本一致 |
| R5 联合体验 | W19-W21 | 统一事项体验、来源解释、跨 owner 成果保留 | G5：完整旅程无额外核心概念 |
| R6 兼容与迁移 | W22-W24 | 新旧客户端/包、备份、正式迁移预演和生成物 | G6：可升级、可对账、可处置中断 |
| R7 实机与交付 | W25-W28 | 真实人机接力、故障演练、现行文档和交接 | G7：用户结果验收 |

工作量以 R0 实测和 G1 反馈校准。R2/R3 属高风险大包，R4/R5 属中高风险，
R6/R7 的实机和数据验证不可按“剩下一点测试”压缩。
本计划预计需要多轮长时间实施，不能把某个模型连续工作时长当成工期或完成证据。
第一批只批准 R0/R1 也有价值，不要求为了看见收益先吞下全部重构。

## 3. 工作包与真实依赖

表中的路径均相对仓库根；它们是要改动的范围，不表示新文件已经存在。
R0 先确认路径仍存在。公共文件和生成物的落地在第 6 节串行处理。

| 包 | 前置 | 实施内容与主要落点 | 必须产出与验证 |
|---|---|---|---|
| W01 | 无 | 冻结 HEAD/源钉子/迁移身份/路由与动作；确认 Python、Node、锁定依赖、fixture 与保护发布链 | `reports/baseline.json`；记录真实失败名称，不只记失败数量 |
| W02 | W01 | 对照 spec D02-D08，确认 Work 边界与作用域、路径迁移、无 Hand Role、版本/信任与旧包拒绝策略 | 决策表、协议样例、最小反例；G0 前不写生产迁移 |
| W03 | W02 | 建立旧数据、旧包、旧图与 UI 合同夹具；验证基线能复现 | 活动/归档/多义图/进行中租约、中文路径、外来包与旧草稿均有样本 |
| W04 | W03 | 在 Project/Team 公开读取与 Work 应用端口上提供候选；增加有界输入绑定与 metadata 白名单 | 不读全部正文；只有引用/用途/版本被保存；无权限和空分开 |
| W05 | W04 | 精选读取、UTF-8 预算、版本变化与 Project 历史读取；bootstrap 仅接线 | A13-A17；32/33 来源、1 byte 边界、必需项超预算的精确断言 |
| W06 | W05 | 用现有 Project 资料、现有 Team 方法和单 Task 完成开工与换 Agent 续做 | 不依赖新 Work 边界或新 Role；同 Task、同来源证据与真实续做 |
| W07 | W06 | 复用 Agent 归档三分流，从此单 Task 保留项目材料/Team 草案/后续工作 | 一入口、各 owner 回执；重试不重复；G1 以真实旅程签收 |
| W08 | W07 | Work domain 最小模型原型：显式归属、task/affair 边、有效图与整体摘要 | A05-A10 的纯领域反例；不靠多造 WorkItem/第二状态机过关 |
| W09 | W08 | WorkStore/facade/投影与尾部 SQL 迁移；只读迁移预演及歧义清单 | 外键、ID/高水位/旧数据不丢；NULL 不被当成已迁移；旧身份 checksum 不变 |
| W10 | W09 | 修订 validate/commit、保持原 Root 的 split、幂等发布门、事项控制与租约 | 逐步故障注入；manual/automatic 都不能领取半成品计划 |
| W11 | W10 | Work 查询/看板分页/HTTP/MCP/Task TS 合同、整体状态与旧客户端边界 | Root 与成员执行状态不混；归属不随依赖改变；G2 |
| W12 | W07 | Project 通用内容合同、元数据、任意合法相对路径与实际操作能力 | 类别不再影响路径/权限；二进制、归档、CAS、Type 门不回归 |
| W13 | W12 | Project 文件布局预演/应用、旧规范 URI 保持、历史/移动/回收/恢复 | 数据摘要逐项一致；中断后续做；未知布局与冲突显式阻断 |
| W14 | W13 | Project portability/Space 布局与导入导出适配、包内类别/来源和明确旧接收者拒绝 | 旧包受限导入；新包不丢元数据；旧 Send 草稿 bytes 不变 |
| W15 | W14 | Project 树/正文/目录状态、轻量创建过程、分类与来源展示 | A01-A03；无第二棵完整树；类型管理/选择分享路径仍有效；G3 |
| W16 | W07 | Team accepted graph 业务 Role 与方法投影，保留原 Profile 子集 | 管理节点不成成员；没有第二 Skill 库；来源与受保护核心不混 |
| W17 | W16,W05 | 最小 typed draft/2、无 Hand Role、Type 解析、方法版本绑定 | 精确审批/发布；通用 Role 不能冒充可派发 Profile；A11-A12 |
| W18 | W17 | Team 方法查找/职责正文、原生目录包、市场通用包、专家/朋友导入 | 旧 Profile/专用包继续可用；旧接收者明确拒绝新合同；G4 |
| W19 | W11,W05 | Work 看板与事项/步骤详情、依赖图边界节点、控制范围及轻量创建 | Root 一卡不漂移；简单用户不需要学编排词汇；键盘与 URL 恢复 |
| W20 | W11,W14,W17,W07 | 从事项/步骤/无项目结果保留成果；扩展 Project 来源合同，组合 Team/Work | 源读与目标写分离；源/目标过期重审；不靠改项目/伪造 Root 绕旧限制 |
| W21 | W15,W18,W19,W20 | 在现有对象内展示本次依据、方法版本、成果去向与部分成功 | 三个入口能完成同一组合旅程；不新增全局上下文表/第四个管理页；G5 |
| W22 | W21 | 全链路兼容：类型、市场、私有分享、官网链接/只读解析/目标OC接入、历史 diff、ResourceChange、手机只读边界 | A20-A23；L01-L04 不回归；生成草稿不 Send；accepted/received/imported/active 仍有区别 |
| W23 | W21 | 完整备份恢复、升级预演、异常数据裁决、文件/SQL/图对账与迁移停写演练 | A24；真实数据副本或经确认脱敏副本，不能只用空库 |
| W24 | W22,W23 | 最终指令审阅、seed/role map、动作与路由夹具、SQL 资源登记、发行白名单 | 先审正文再更新指纹；无丢身份/漏打包；G6 |
| W25 | W24 | 桌面/轻量端、Windows/私有云与两个实际 Agent 的纵向验收 | A01-A24 可核对；模拟、实机、递延逐项标明 |
| W26 | W24 | 断网、并发、租约中断、提交后回执失败、迁移崩溃与回退演练 | 证明能对账/续做；新语义出现后不宣称旧二进制直接可退 |
| W27 | W25,W26 | 对照实际结果更新 README/Product/Handbook/Design、词表与新 ADR | 当前文档不夹带未完成愿景；旧约束修订关系与支持条件明确 |
| W28 | W27 | 所有者验收、受控启用、执行交接与残余清单 | G7；已完成/未验证/后续事项分开，未获授权不推送或发布 |

## 4. 每个阶段怎样做，何时必须停

### R0：不要带着未知基线开始大改

W01 输出至少包含：

- 精确 Git SHA、dirty 状态、Contexture 源 revision、Python/Node 版本。
- 当前入口/路由/动作与规范资源引用的机器快照，不把历史文档中的固定数量当断言。
- 迁移身份尾链、SQL 数据集、图种子与受保护绑定列表。
- 定向测试结果、基线失败的全名与原因；开发环境缺依赖与业务失败分开。
- 原型数据和测试数据实际存储位置，确认不使用生产 `OC_STORAGE_ROOT`。

W02 的必答反例：

1. 两个事项等待同一前置，三个事项身份都不变。
2. 同事项并行步骤最终集成，而外部事项不是成员。
3. 整件事前置限制全部成员，步骤前置不误锁整件事。
4. 主题只有目录与文件；方法没有 Hand；工作没有 Project/Team。
5. 旧包/旧草稿在迁移后不变 bytes，新包被旧接收者安全拒绝。

如不能用最小数据关系把上述例子讲清楚，停止 W09 之后的生产实现。
G0 记录同意的合同版本，不让不同工作树各自选择一个业务语义。

### R1：先拿到一个真实收益

刻意限制范围：一个现有主题、一种现有方法、一个 Task、不做新布局和复杂 DAG。
这样可以在未承担大迁移前验证“共享上下文”而不是只验证新表设计。

旅程：

1. 选择主题和明确问题，返回候选与可读来源。
2. Agent 选择少量资料和一个方法，记录来源版本。
3. 创建/准备 Task，写约定和续做笔记。
4. 原 Agent 交还或结束租约；另一个 Agent 读取同一任务继续。
5. 输出结果与验收证据，用户看到真实产物。
6. 同一次保留意图分别写项目资料、提交方法草案、生成必要后续工作。

R1 不允许：

- 为演示顺畅临时绕过授权或版本检查。
- 假装恢复了另一 Agent 的本地文件/完整会话。
- 自动发送分享或为了有产出强制生成三类内容。
- 因为尚未实现通用 Role，就先把所有新方法绑成一个假 Agent。

G1 要看实际输入、输出与用户决定次数，而不是只看 API 都返回 200。
若仍需要用户手工搬同一份材料，先修组合合同，不进入大规模页面重写。

### R2：最危险的是“模型变了，执行规则没全跟上”

Work 至少联动：

- WorkStore、Task 投影、领域图、query/board/dag 与分页。
- validate/commit/split、材料发布、直接状态变更和自动完成。
- 租约领取/控制/回收、Root 汇总、Context prepare 与结果发布。
- HTTP/MCP、TypeScript 合同、工作树/依赖图、导出与变更投影。

不要只改 `dag_membership` 或加一个字段就宣布完成。
所有“Task 是否 Root”的判断都要搜索并改成同一个规范来源。
原有 `shared` 异常图只作为迁移修复输入，不留新旧两套归属算法长期并存。

先在隔离快照中预演；活动/历史归属有歧义、存在未静默的租约、遗漏旧版本读取时停止。
G2 未通过，不把新 Work 写模式开放给真实实例。

### R3：自由目录不能以丢历史或松门禁为代价

先做 API/元数据，再做物理布局，再让 UI 用新能力；不要相反。
每一步都维护同一个 Project 规范 URI，物理整理不是用户资源改名。

重点样本：

- 旧文种、notes/resources、中文、大小写冲突、空目录、二进制与大文件。
- 正在等待批准的知识提升，已经生成的私有分享草稿。
- 文件移动/回收/恢复，历史链接、ETag、来源与提升后的再次编辑。

未知路径不能被静默跳过，导出预算也不能套在迁移上导致旧大文件丢失。
历史日志只读保留；新路径解析通过迁移映射解释，不能把旧证据内容重写成“看起来一致”。
G3 要有逐文件摘要对账，不只比较文件数。

### R4：通用方法不等于任意可执行能力

先扩原生 accepted graph 的业务投影，后接草案与页面。
保留老 Profile，新增无 Hand Role 的识别；Work 可分配集合仍严格收窄。

方法索引是当前授权图投影，不是静态 marketplace 数据或独立 SQL 真相。
新增 draft/2 只开放本轮需要的最小操作，原生精确 review/commit/release 不能省。
旧执行专用专家包不被批量“通用化”，部署绑定也不因为没有 Hand 而免验。

G4 核对 Project Type 依赖、在途/新领工作的版本、市场包与朋友导入。
动态成员被种子覆盖、业务 key 随显示名改变、旧接收端能静默吃掉新语义时停止。

### R5：把系统复杂度留在实现，不留给用户

沿用现有 ResourcePage 和动作登记，把“当前对象是谁”与“动作改哪里”始终对齐。
Project、Team、Work 的细节可以不同，但返回、选择、Review、Activity 和错误心智一致。

Work 简单创建允许先记事项，进入 Agent 执行前再补齐合同与验收。
方法复用和资料整理不强制走 Task。
成果保留统一入口，但各 owner 的审核、生效与失败分别回执，不伪装跨域全成功。

G5 选一个非软件场景和一个软件场景验证，同一套概念都能说清楚；
不能只用熟悉 Root/lease 的开发人员证明普通用户已理解。

### R6：交付物与数据也必须是同一个产品

确认资源登记、种子/角色图、指令审阅、界面夹具、原生发行白名单都包含新能力。
数据库、正文、原生图与分享附件分别有备份和摘要；恢复后再跑同一旅程。

至少覆盖：

- 旧客户端读新服务端；旧调用试图写新语义时是否明确阻断。
- 新客户端遇到未升级服务端；不能显示假的通用目录/方法/事项能力。
- 新旧 Project 包、Team 包和已冻结的分享草稿。
- 官网官方链接、账号权限查看、有界包解析、选定 OC 后核对实例并人工导入的 L01-L04 链路。
- 代码存在但发行物缺少新模块的情况。

实际支持的兼容组合写进回执；测试没覆盖的不承诺。
G6 不以清空测试数据、重建生产库或放宽 schema 换取通过。

### R7：模拟通过之后还要实机验证

至少一个 Windows 桌面、一个私有实例、两个真实接入的 Agent。
私有分享仅用非敏感合成样本，经人确认后测试；不自动上传真实项目资料、代码或凭据。
没有账号/设备/权限的项目标为递延，不能用 fixture 截图顶替。

故障演练只操作明确隔离的测试目录、数据副本和本轮启动的具体进程。
每轮启动的临时服务检查 readiness 并在用完后清理，不按进程名批量终止。
G7 包含用户看见的结果、稳定引用、恢复步骤与未验证限制，而不是一句“测试全绿”。
正式交付必须分配新版本并由受控发布机重新构建、签名和验收，不覆盖已发布 0.5.12 的任何字节或签名。

## 5. 验证矩阵与命令

### 5.1 使用原则

- 下列是已核对存在的入口；未来新增测试名在工作包实现时确定，不把不存在的脚本当计划依据。
- 仓库 CI 使用 `uv run contexture check`；没有当前有效的 `run_checks.py`，不要照旧文档执行假命令。
- 定向文件先跑，相关用例合并一次运行；只有定向结果要求或里程碑 Gate 才升级全套。
- 依赖只在环境初始化或命令明确缺包时恢复；用锁定清单，不盲目升级包。
- Windows 路径使用反斜杠；Linux-only 存储套件在对应 CI/隔离 Linux 环境跑，不在 Windows 假称完成。

以下命令从仓库根执行，Python 依赖/Contexture 钉子按当前 CI 和 source manager 准备。

```powershell
# Work 基础、规划、Context 与租约
uv run python -m oc_app.tests.check_work
uv run python -m oc_app.tests.check_work_planning
uv run python -m oc_app.tests.check_work_context
uv run python -m oc_app.tests.check_work_leases
uv run python -m unittest oc_app.tests.test_work_objectdb_store -v

# 私有资源包、各 owner 与分享边界
uv run python -m unittest oc_app.tests.test_resource_package oc_app.tests.test_project_portability oc_app.tests.test_team_portability oc_app.tests.test_account_sharing oc_app.tests.test_sharing_http oc_app.tests.test_account_sharing_mcp -v

# 架构、动作与持久化护栏
uv run python tools\verification\check_domain_layout.py
uv run python -m oc_app.tests.check_actions
uv run python storage\storage-ops\selftest_relational.py
uv run python storage\storage-ops\selftest_oc_owned_preflight.py
uv run contexture check

# 当前文档与生成物的只读检查
uv run python docs\adr\scripts\validate-adr.py docs\adr
uv run python docs\adr\scripts\check_current_system_docs.py
uv run python tools\architecture\generate_graph_seed.py --check
uv run python tools\architecture\generate_mcp_role_map.py --check

# 共享前端与原生客户端
npm --prefix frontend\workspace run typecheck
npm --prefix frontend\workspace run lint
npm --prefix frontend\workspace test
npm --prefix frontend\client run typecheck
npm --prefix frontend\client run build
```

界面合同在对应包目录内使用已配置 runner，按同批相关文件一起选择：

```powershell
Set-Location frontend\web
npx playwright test --config playwright.ui-contract.config.ts ui-contract\object-anatomy.spec.ts ui-contract\actions.spec.ts ui-contract\layout.spec.ts ui-contract\managed-team-native.spec.ts ui-contract\sharing-postcommit.spec.ts ui-contract\sharing-local-receipts.spec.ts
```

```powershell
Set-Location frontend\client
npx playwright test --config playwright.ui-contract.config.ts ui-contract\desktop-workspace.spec.ts ui-contract\navigation-sharing.spec.ts ui-contract\workspace-history.spec.ts ui-contract\sharing-postcommit.spec.ts ui-contract\sharing-local-receipts.spec.ts
```

精确命令与机器状态记入实际回执，不能只复制以上清单后标通过。
后续改动 runner/测试路径时，先更新计划，不反复重试过期入口。

### 5.2 各层验证什么

| 层 | 要证明的东西 | 不能替代什么 |
|---|---|---|
| 纯领域 | 事项身份、作用域依赖、有效环、摘要、类别/预算规则 | 实际 SQL 约束与文件操作 |
| 存储 | CAS、并发、迁移尾链、外键、高水位、幂等与恢复 | HTTP/MCP 授权与公开 shape |
| owner 用例 | 源读/目标写、版本、材料门、精确审批与部分失败 | 客户端真的能完成任务 |
| 协议/原生图 | 入站 shape、能力披露、旧合同拒绝与真实 accepted graph | 真正 Agent 已按方法执行 |
| UI 合同 | 范围、返回、树/正文、错误、可访问性、分享/diff 不回归 | 两个实际 Agent 交接 |
| 实机旅程 | 同一事项跨 Agent 连续推进，结果、来源与回执可重读 | 全平台发布成功 |
| 发行/恢复 | 模块被打包、已有数据可升级、备份能恢复 | 官方下载与用户通道现场可用 |

A01-A24 是 spec 的唯一端到端验收编号，包回执引用这些编号，不另写一份含义漂移的总表。
另记录 I/O 次数、正文读取量、UI 首次可用和同机同数据 P95。
性能目标先由 W01 定基线；读看板不新增正文扇出，精选正文不得超预算。
若同机同数据 P95 回退超过 20%，阻断 Gate 并解释；没有可比基线就写未验证，不报“更快”。

## 6. 并行、集成与变更纪律

| 可并行边界 | 条件 |
|---|---|
| W12-W15 与 W16-W18 | G1 已过，公开端口已冻结；各自在独立工作区 |
| R2 与 Project/Team 领域内实现 | 新旧合同已经明确；不得各自写一份共享 schema |
| W25 与 W26 | 使用不同测试数据/进程，不共用真实账户变更 |

以下作为单写者集成队列：

- `oc_app/bootstrap/services.py`、`storage.py`、跨 owner 组装。
- `frontend/contract` 与路由/动作条件的公共协议。
- SQL 迁移注册尾链与冻结身份清单。
- Contexture seed、role map、审阅指纹、动作目录/UI 夹具。
- 公共资源包合同、Space 布局、Account 分享与发行清单。

不把同一个公共生成物分给多个工作区各自重写。
先集成 owner API，再接组合根，再更新消费者，最后生成与对账；不靠临时静态数据撑住页面。
每个改动 MCP 节点、动作正文或协议的包，都必须当包完成指令审阅、seed/role map、
夹具与发行范围的必要同步；W24 是最终全量对账，不能把前面各包的可运行性拖到 W24 才修。
每包只改所列范围及直接耦合处；发现基线缺陷先区分是否由本包引入。
未经授权不提交/推送；获准提交时按包保留可定位历史，不夹带原工作区改动。

## 7. 生产迁移操作单

以下是执行合同，不是可直接粘贴到生产的命令。具体 CLI 在 W09/W13 实现并通过故障测试后登记。

### 7.1 预演

1. 固定应用、客户端、SQL、文件布局与图版本。
2. 完整备份，并在隔离位置完成恢复校验。
3. 在恢复副本上扫描 Work 活动/历史图、进行中租约、Project 路径/ETag、Team 接受版本。
4. 输出不可变 manifest：范围、版本、数量、摘要、推荐映射、冲突、所需空间与回退点。
5. 对每项歧义给出人工决定，形成更新后的精确 manifest；不能“默认选一个”。
6. 演练成功后重新读取真实源版本，确认未漂移，再申请切换窗口。

### 7.2 应用

1. 关闭相关写门、停止新增领取；既有租约结束/交还并确认静默。
2. 再做切换点备份和摘要。
3. 追加 SQL 迁移；Work 按批准映射回填，不重新编号。
4. Project 按清单搬迁与回填元数据，逐项确认正文摘要、旧规范 URI 与历史读取。
5. 必要的原生图变更经 preview/commit/release，记录 accepted 与 active 状态。
6. 在写门关闭时跑不变量与代表旅程，确认没有 pending 的半份计划。
7. 逐步开放新客户端、新写入和领取；观察冲突、失败与回执。
8. 保留 manifest、备份和结果，在验收窗口结束前不清理旧迁移材料。

### 7.3 中断与回退

| 中断点 | 处置 |
|---|---|
| 预演失败 | 源不改，报告冲突；重新决定后重新生成 manifest |
| SQL 新字段已加但未回填 | Work 保持维护写门；同 manifest 继续，不把空关系解释成新事项 |
| 文件部分搬完 | 校验检查点、源/目标 hash 后继续；出现双边不同内容立即停止 |
| 图已 commit 未 active | 依据原生状态重试发布/前向修复，不再提交另一份候选 |
| 业务已写而回执失败 | 查原操作、补证/恢复可读性，不重新执行所有项 |
| 新语义已启用后故障 | 优先前向修复；旧二进制不能直接解释的新状态须停写并作专门处置 |
| 必须恢复整套备份 | 明确切换后哪些新写入会丢，另获批准，再恢复匹配的 SQL/文件/图 |

不会通过删新表、清空任务、批量撤销用户方法、覆盖草稿或 `git reset --hard` 完成回退。

## 8. 长时间执行与换会话接续

每包结束更新同一工作单元，使用结构化回执而不是在各处散落便签：

```json
{
  "package": "W05",
  "base_commit": "exact-sha",
  "contract_version": "reviewed-version",
  "status": "verified",
  "changed_paths": [],
  "tests": [{"command": "exact command", "result": "pass", "evidence": "path"}],
  "acceptance": ["A13", "A14", "A15", "A16", "A17"],
  "data_mutations": "isolated fixtures only",
  "risks": [],
  "next_ready_packages": ["W06"]
}
```

实际回执不能用上面的空数组模板冒充已验证。
`status` 区分未开始、进行中、实现未验、已验、阻塞；pending 不是成功。
每个里程碑另留一份短交接，写实际 Gate、偏差、测试失败、迁移状态和下一批可执行包。

换会话时：

1. 先读产品意图、spec 决策表与最近 Gate。
2. 核对 Git/worktree、最新集成基线、已有未提交修改和上包回执。
3. 重验与下一包直接相关的最小合同，不从零重读全仓库，也不跳过未完成的失败。
4. 只领取前置已完成的包，不因列表排在后面就假定已解锁。
5. 使用当前真实运行状态，不恢复旧聊天中的“我应该已经做过”。

本计划不要求启动一个无人看守十小时的 shell。长命服务只在后续工作确实需要时启动，
检查 ready、记录精确进程/会话身份，完成依赖后清理；测试与构建使用可追踪的有界命令。

## 9. 发布前文档与生成物清单

每包同步直接相关的当前说明；W27 做最终全链路核对：

- README 与 P-0001：共享上下文定位、已实现边界、真实支持条件。
- Handbook：主题、工作、团队、信息知识、交互 Agent、账号分享、恢复与 Owner 管理。
- Design：模块地图、Project/知识、Work/规划/Context、Team/协作、HTTP/MCP、词表。
- ADR：事项归属与依赖拆分、内容类别/布局、无 Hand Role；明确替代旧决策的哪部分。
- 能力正文及 `runtime_instruction_reviews.py`：先人审语义，再更新精确指纹。
- graph seed/role map/manifest、动作夹具、TypeScript 解析器、API/public surface 夹具。
- 追加 SQL 身份、资源登记、发行源白名单、备份与恢复合同。
- 本工作单元的验收回执与残余去向；不能只更新前端 README。

## 10. 最终完成定义

只有同时满足以下条件，才向所有者报告本次大改动完成：

1. spec A01-A24 在约定支持矩阵内有证据，未验证项目没有被写成通过。
2. 高层护栏未漂移；没有恢复被明确排除的运行器、模型代理或平行事实内核。
3. 三者可以独立使用；高级旅程不要求额外学习第四种核心对象。
4. 数据、引用、来源、方法版本、历史与分享边界都可解释。
5. 新旧数据迁移与失败恢复经过演练，真实切换经过批准。
6. 代码确实进入交付物，实际客户端与两种 Agent 能完成约定旅程。
7. 当前文档符合真实状态，后续事项有明确归属与原因。

建议真正开工时，第一条指令是：**按产品意图和 spec 的推荐合同执行 R0/R1，先交 G1，
不要同时重写三个 Tab，也不要触碰生产数据。** 再依据证据进入后续模型与迁移阶段。

## 11. 本次文档交付校验

以下只证明规划文件可使用，不等于上述工作包已经执行：

- 三份新文档的本地链接通过；两个工作文档 frontmatter 通过现有 JSON Schema。
- W01-W28 共 28 包，前置存在且无环；八个里程碑恰好覆盖一次；A01-A24 编号完整。
- 工作面索引由现有生成器更新，重复生成无变化。生成器也同步了前项原本滞后的 L01-L04 摘要，
  没有修改前项正文、状态或授权。
- 当前系统四层文档检查通过：69 份文档。
- 全库 ADR/生命周期检查仍有 **7 个基线问题**：一处已有 delivery 文档的失效代码锚点，
  以及既有 Agent control tools 调研中的六处缺少去锚定 banner；均不在本次修改文件中。
  没有修改无关文件、放宽 validator 或把全库检查描述成全绿。
- 本机默认 `python` 是 3.8，当前系统链接检查不支持它；使用已安装的 Python 3.12 后通过。
  后续按 W01 准备仓库锁定环境，不能把工具链不满足要求当业务失败修补。
- 本次没有运行产品构建、业务迁移或真实 Agent/官网分享测试，也没有声称已部署或已发布。

## 12. 实施接续与验收范围

上节记录的是先前文档交付，不是后续开发的最终结果。本次授权实施的真实源码基线、工具链、
工作包状态、逐项测试与测试部署接棒，统一维护在：

- [机器可读基线](../reports/baseline.json)。
- [实施记录与接棒](../reports/report-implementation.md)。
- [Project owner 精确合同](../reports/report-project-content.md)。
- [Team 原生方法精确合同](../reports/report-team-methods.md)。
- [正式架构决策 0176](../../../adr/0176-shared-context-space-stable-affairs-and-owner-methods.md)。

本机可验证的实现与合同测试不替代 G1/G6/G7 的真实接力、正式数据副本迁移/备份和所有者验收。
不以运行时长或模拟成功把这些门提前标为完成。
