---
doc: report
report_kind: handoff
title: "共享上下文空间实施记录与测试部署接棒"
status: in-progress
owner: architect
workitem_ref: "workitem://one-creator/wi_20261127"
summary: "记录按已确认产品意图自主实施的真实进展、合同取舍、开发机验证与测试部署边界；不以时长、模拟或部分成功替代交付。"
---

# 实施记录与接棒

## 授权与基线

2026-11-27 所有者授权按本单元设计与计划自主实施，期间不逐项询问；开发机尽力验证，
真实测试部署环境负责最终验收。不操作生产实例、真实分享、凭据或发布。
不空等凑时长，不宣称尚未实际运行的十小时。

- 最新远端基线：`ef4ab80c858201f0f814ce6586aa14e48981d377`。
- 独立分支：`feat/shared-context-space-20261127`；原有用户工作区不动。
- 推荐决策 D02-D08 按所有者本次授权签收为实施合同；实际数据转换仍需预演与单独操作批准。
- 原 47 项和 L01-L04、私有分享、市场、类型、Operation 与历史继续作为回归边界。

### 2026-11-29：master 集成与测试机接棒授权

所有者明确要求把本次成果合入远端 master，并带上测试/试部署交接。
主实现为 `5592465f4856c9aff6a5cfbacaf6612a0614afd6`；集成从最新远端
`0de0773c0415f2d975592e12e7f724e90bcabd8a` 开始，保留其发行、签名模块启动和宿主更新修复。
用户在本报告中的现有编辑一并保留；原用户工作区不切分支、不覆盖。

以下开发结果及失败清单记录 11 月 27 日的时点；合并后重新核对，不能把旧基线问题继续当作当前失败。
测试机按[接棒操作单](report-test-deployment.md)从合并后的 master 获取不可变提交，
先隔离验证、再真实数据副本、再独立实例试部署；这次源码合并不冒充生产验收或正式发布。

### 合并后的验证（2026-11-29）

| 集成检查 | 本次结果 |
|---|---|
| Work/inputs/ObjectDb/成果/Space 与 protected instruction review | 同批 67 项通过；Space ASGI 与 Work planning 入口通过 |
| 共享前端 | 215/215 单测通过，workspace/client 类型检查通过 |
| 桌面完整回归与六个共享上下文场景 | 50/50 通过，保留上游对离线提示的可访问语义修复 |
| 制品构建 | Desktop production build/独立 bundle 门通过；轻量 Web 与 18 页 Handbook 构建通过 |
| 上游 signed-module 启动合同 | 2 项 BundleEnvironmentTest 通过，不依赖启动目录、不执行任意 .pth 内容 |
| HTTP、owner 分层与动作 | HTTP API 入口通过；8 个四层 owner 和 2 个组件模块门通过；34 Agent + 26 direct 不漂移 |
| 原生生成物 | 290 节点 seed、双 MCP Role map、能力 manifest 检查通过 |
| 现行文档与生命周期 | 69 篇四层链接检查通过；154 份 ADR 全通过（3 条非阻塞历史调研建议） |

此前开发时的 49/50、7 项生命周期基线失败是历史记录，已由这次纳入的上游修复消除，
不再作为合并后 master 的当前失败。Windows managed HTTP 的跨线程 SQLite 清理限制、
Linux 完整存储/原生图验证、双真实 Agent、正式副本迁移/备份回退、跨机分享与签名发布仍按交接补验。
提交到 master 仅发布源码与交接，不表示已对生产数据执行转换或已部署新版。

## G0：工具链和已知基线

- Python 必须使用已安装的 3.12，默认 `python` 是 3.8。
- 系统可导入的 Contexture 原先指向另一工作区的旧 1.1.0，不能用于本轮验证。
  已用 source manager 在本工作区准备锁定的 `202b414d0318773d304e3b54724ff4e1ba46f077`。
- 验证显式把该源码和现有只读验证依赖缓存放入 `PYTHONPATH`，不改共享 Python 安装。
- 初始 `check_work` 通过。
- `test_work_objectdb_store` 基线 5 项：1 项通过、3 项因 Windows SQLite 临时目录退出
  WinError 32 报错、1 项旧迁移尾链断言遗漏 `account.sharing.v1` 失败。
  此时尚未改变 Work 实现，不能把这些失败归到新模型。
- 初始 workspace 类型检查因本工作区缺 `tsc` 失败；按锁恢复本工作区依赖后再验。

## 实施策略

先落 Work 输入精选、稳定引用和单事项接续；通用 Project 与 Team 各在 owner 内实现。
Work 的事项身份显式保存，依赖只表达执行前提；不恢复 WorkItem、Workflow 或 Context 业务内核。
公共组合根、HTTP/MCP、迁移尾链与生成物由主控统一集成。

## 后续记录

本报告随实际实现和检查更新；未记录通过的 Gate、生产迁移、真实 Agent 接力、官网分享或发行均未完成。

切片交接：[Project 内容 owner 冻结报告](report-project-content.md)；含精确 metadata 返回形状、
curation CAS/幂等条件、Resource Tools、迁移路由转发签名与恢复适配要求。
另见 [Team 方法 owner 报告](report-team-methods.md)、[机器可读基线](baseline.json)、
[测试部署操作单](report-test-deployment.md)。本文前部保留开发中的时点记录，以下为收口结果。

## 开发中的实际落点

- Work 输入已实现候选/精选读取、32 来源上限、UTF-8 字节预算、必需项缺口、
  版本固定、持有任务禁止 rebase；正文不复制进 Task metadata。
- Work 已实现显式 `affair_root_id`，`task/affair` 前置作用域、有效环检查、
  整体进展投影、原 Root 拆分和中断计划的精确幂等续交。
- 新增 `work.affairs.v1` 只追加结构，旧数据没有自动猜测归属。
  离线 owner 工具提供带摘要预演和显式接受；开放租约会阻断应用。
  （2026-11-30 更正：这一做法使升级后的实例整个 Work 不可读写，已由
  [ADR 0177](../../../adr/0177-upgrades-never-wait-for-an-operator-and-review-corrections.md) 改为存储自动落定。）
- 为守住原迁移 runner 的 PRAGMA 隔离，依赖表通过复制/重建增加 CHECK 字段，
  没有放宽 runner。旧迁移身份保持不变。
- 轻量事项可先记标题；Agent 执行前通过 `prepare-task` 补齐约定与验收。
- 页面已接入依据选择、版本/缺口说明、整体进展、作用范围与成果保留动作；
  Project/Team owner 的集成仍在进行，不把单独组件可编译写成整条旅程通过。
- Project 结果提议已支持显式保留无项目/步骤/归档结果，目标写权限与源读取分开；
  草稿留在目标 owner，不要求获得源 Task 写权；批准前复核来源版本与权限。
- 通用内容目录和原生方法组织分由两个独立 owner 切片实现，公共接线/迁移/生成物集中集成。

## 中间验证记录

- workspace 锁定依赖恢复后，初始类型检查、197 条既有单测通过。
- 新增 Work 与来源/成果回流定向测试首轮 36 项通过；持续增加边界用例，
  最终数量与结果在收尾验收表更新，不把旧轮次数字当最终门。
- Work 规划检查已按显式事项/计划 v4 通过；普通任务、Context 和存储用例持续回归。
- 模块分层检查通过。
- 完整前端 lint 的架构子门仍指出基线 `private-web` 与手机分享 UI 的既有依赖问题；
  未为通过此门修改与本轮无关的产品分工。
- Work fixture 显式关闭自己拥有的 pooled/sqlite 连接，解决本轮触达的 Windows 清理问题，
  不在生产存储层添加盲目重试。

## 开发交付的最终合同

| 方面 | 已落源码与接线 | 未作的承诺 |
|---|---|---|
| Project | 单一项目树；任意合法材料路径、附件与空目录；独立 doc_type/tags/provenance/curation revision；精确版本读取；移动、回收、目录历史恢复与中断 repair | 普通目录不自动升格为 Project；未在真实实例转换旧布局 |
| Team | 同一原生 Role/Skill 图支持无 Hand 职责；方法候选与精确读取；Profile 仍为执行子集；typed draft/2 单原生事务；通用市场/朋友包 v2 | 引用方法不授执行权；没有新增 SQL Skill 库，也没有自动执行/装插件 |
| Work | 单类 Task 的稳定事项归属与 task/affair 前置；共享前置；有效环、成员修订、Root 最终集成；精确规划重试；事项领取闸门与逐租约回执 | 未恢复 WorkItem 或第二状态机；外部执行没有 exactly-once/即时强杀保证 |
| 本次依据 | 先候选后精选，最多 32 来源，默认 262144/上限 1048576 UTF-8 bytes；固定版本与必需性；缺口显式、不换最新版 | 不复制整项目，不把不可读内容空白化，不把旧 generation 偷换当前版 |
| 成果保留 | 「留下成果」复用三个 owner；显式跨项目/无项目/步骤/归档结果；源读权与目标写权分开；草稿归目标；来源过期重审；curation 绑定实际目标 ETag | Task done 不是本地认可或已分享；没有通用 CurationRun |
| Space | 全部 Project 字节与 metadata 回 owner；删除第二条物理 Project 写链；v2 ZIP 包含分类/来源/空目录；预览固定正文、metadata、native Team 版本；部分成功准确展示 | ZIP 不恢复 Task/租约/完整执行现场，不替代正式备份 |
| 公共面 | 新 HTTP/MCP 与 accepted catalog pin；当前版本 ctxg URI；方法 URL 恢复；数据＋动作、纸框、Ribbon/Review/Activity 保持 | 未增加顶级导航、万能 Context/Node、服务端模型或外部工具网关 |

暂停与继续现在是两个明确动作，按事实互斥显示；不要求 Root 自己持租约。
恢复领取不清理业务 blocked、不重启已结束会话。动作实际总数为 **60 = 34 Agent + 26 direct**；
这里的 60 不是原生 Role 数。原生图仍为 **59 Role + 84 Skill + 147 Tool = 290 节点**。

### 与原推荐方案的明确取舍

1. Project metadata 采用同一 Content Store 的私有 JSON 索引，不采用原推荐的独立 SQL 资源表。
   正文仍只有一份；已有锁、CAS、Operation/FileHistory 与恢复键覆盖同一 owner 变更，
   避免文件与额外 SQL authority 的双写，公开 metadata revision 不变。
2. Space 不能只改 manifest 的版本：真实旧接收器会忽略它。
   因此使用根 `SPACE-FORMAT` 与 `space-v2/` 双根，旧接收器不剥载荷并对所有业务项明确拒绝。
   实际基线接收代码的零 Project/Team 写入已测试，不声称旧程序会识别新格式。
3. 原计划的 G1 真实外部 Agent 先行门，本机没有以模拟替代签收；
   按本次自主授权先冻结 owner 合同、实现并行切片，再做本机组合验证，G1/G6/G7 仍作为发布门。
4. 新术语 Project/Team 加入词表后，生命周期检查要求现行章节回链；
   已批量补首部术语链接并更新图谱生成模板，没有放宽 validator 或重写无关历史。
5. [ADR 0176](../../../adr/0176-shared-context-space-stable-affairs-and-owner-methods.md)
   明确取代 0139 的「依赖推导归属」，保留一类 Task、一套状态及原有分层


## 工作包状态，不以源码存在替代验收

| 工作包 | 开发机状态 | 还需什么 |
|---|---|---|
| W01-W05 | 基线、推荐合同、夹具、输入/版本/字节预算已实现并验证 | 测试机复跑锁定依赖 |
| W06-W07 | 单事项接续与三分流过程已实现；本机应用/浏览器合同通过 | 两个真实厂商 Agent 同一事项接力与成果逐项收据 |
| W08-W11 | 稳定归属、SQL 尾迁移、规划、查询、控制与租约通过定向验证 | 真实旧数据副本的接受清单和并发压力 |
| W12-W18 | Project/Team owner、包与页面通过定向验证；官方 Project preview 实际往返通过 | 真实私有实例、既有用户 Team 图受控启用 |
| W19-W21 | 六个新增桌面组合场景通过，包含三个概念、版本/缺口/部分成功 | 非 fixture 的端到端人机体验 |
| W22 | 本机包、私有分享、MCP/HTTP、公开面与只读官方解码回归通过 | 官网真实账号/链接与跨机目标接收，人工 Send 仍未执行 |
| W23 | 迁移/恢复合同及故障样例已实现，未操作生产 | 正式副本全量备份、SQL/文件/图对账、停写和回退演练 |
| W24 | 指令审阅、seed、Role map、能力 manifest、迁移身份与动作夹具校验通过 | 发布机打包白名单、签名、新版本与升级候选验证 |
| W25-W26 | 浏览器与本机执行/故障合同已验证一部分 | 双真实 Agent、跨机、网络中断、长时间租约、生产规模及 Linux 完整备份 |
| W27 | README/Product/Handbook/Design、词表、ADR 与交接已更新 | 最终部署实测有差异时继续回写 |
| W28 | 开发接棒材料已备齐 | 所有者验收、受控启用和正式发布未签收 |

## 最终本机验证证据

以下次数是各自 runner 的结果，存在交叉覆盖，不相加冒充独立场景总数。

| 检查 | 实际结果 |
|---|---|
| Work/inputs/ObjectDb/成果/Space 五组 unittest | 55 项通过；后续成果修复与指令审阅合跑 22 项通过 |
| Project 通用 owner | 主控单文件 46 项通过；owner 连同既有相关用例共 53 项通过，覆盖真实旧接收进程、metadata CAS、目录恢复、导入来源与保护门 |
| Team methods/package/Space native version | 主控定向 30 项通过；owner 其他既有验证见切片报告 |
| 私有包/Project/Team portability/Account sharing/HTTP/MCP | 同批 58 项通过；没有真实 Send |
| Work 基础/规划/Context/leases 四入口 | 全通过；含两模拟 Agent、三步交接、抢占、暂停/停止/恢复和接管 |
| Project 提升真实 owner | `check_project_knowledge_promotion` 通过；来源变更、权限与提交后 curation 补齐另有定向断言 |
| Space 原 ASGI 检查与 12 新场景 | 通过；含实际基线接收代码、精确预算边界、中文/二进制、空目录与墓碑复活 |
| 真 HTTP 单门面服务 | `check_human_single_facade` 通过，含 cookie、Origin、bearer 与撤销；没有以 ASGI mock 代替这一项 |
| 通用 HTTP/公开面 | `check_http_api` 通过；27 个 gateway 条目与调用点闭集通过 |
| 共享前端全单测 | **214/214** 通过，workspace/client 类型检查通过 |
| 桌面完整回归＋六个新场景 | **49/50** 通过；唯一失败为已在基线复现的离线旧 CSS selector；新增六项全通过 |
| 既有分享/市场/类型/历史桌面回归 | **24/24** 通过，含 CAS、人工 Send、已提交回执失败与 URL/焦点恢复 |
| 官方 Sharing Node 构建/HTTP/只读 preview | **28/28** 通过；Project v2 另有真实 owner → 官方 preview → owner 往返 |
| 构建 | 桌面 production build/独立 bundle 门通过；轻量 Web production build 与 18 页 Handbook 构建通过 |
| 原生编译与指令 | 12 项 protected instruction review 通过；143 programs 保持精确审阅；cold `contexture check` 通过且未创建存储 |
| 生成物 | 290 节点 seed、双 MCP Role map、capability manifest 检查通过；无删旧节点 ID |
| 存储与分层 | 冻结迁移身份/初始化/历史前缀/增量兼容 4 项通过；8 个四层 owner、2 个组件模块分层门通过 |
| 文档 | 69 篇现行四层链接与 11 项维护合同自测通过；新 ADR/工作报告需遵守同一生命周期门 |

### 明确未全绿、未冒充通过

- 桌面离线用例仍找已不存在的 `.oc-desktop-workspace__offline`，不是本轮恢复一个旧离线壳的理由；
  其余 49 项与新组合场景通过。测试机应以当前连接提示的实际可访问语义复核。
- 完整前端 lint 的架构子门有基线 private-web 纯度与手机分享依赖问题；
  本轮更改的 Work/Space/共享 query 与 owner 定向 lint 通过，未放宽架构门。
- 全库生命周期原有 7 项问题（一处旧发行脚本锚点、六篇历史调研 banner）不在本任务修复。
- managed native HTTP 旅程初次 503 已查明是 fixture 只初始化 Account、未显式激活 Team，
  不是笼统归咎 Windows；已按正式 fresh init 的同一公开初始化路径修正，未放松 require_ready。
  修正后业务断言全部执行，但该 runner 在 Windows 跨线程 pooled SQLite 的临时目录退出仍报 WinError 32，
  因此整条命令仍不能标通过；由 Linux 测试机完整复跑。
- 正式副本迁移、跨机分享、官网真实接收、两厂商真实 Agent、完整存储备份/回滚与签名发布均未执行。
  开发机通过、候选包、声明或模拟均不能替代这些结果。
