---
doc: design
title: "Cockpit Next 系统端到端验证"
status: current
summary: "系统 E2E 只从 Cockpit Next 进入；对外按检查改动、发布验证、线上验收、查看和清理操作，内部才选择 isolated/live 证据。"
canon_ref: verification
last_reconciled: "2026-09-22"
owns: [e2e]
---

# Cockpit Next 系统端到端验证

术语索引：[authority](../glossary.md#authority)、[Host](../glossary.md#host)、
[Task Context](../glossary.md#task-context)、[Task DAG](../glossary.md#task-dag)、[Hand](../glossary.md#hand)、
[owner Module](../glossary.md#owner-module)、[Application](../glossary.md#application)、[Domain](../glossary.md#domain)、
[Contexture](../glossary.md#contexture)、[Role](../glossary.md#role)。

## 目的与判定

系统 E2E 回答的不是“某个接口能否返回 200”，而是：**一个人坐在 Cockpit Next 前，只使用页面上可见的
入口，能否完成一件真实工作，并在刷新、重登或新浏览器上下文后看到与权威一致的结果。**

仓库只保留一个对操作者公开的 E2E 产品入口：

```bash
bash e2e/run.sh check
bash e2e/run.sh check --all
bash e2e/run.sh release
bash e2e/run.sh review
bash e2e/run.sh status
bash e2e/run.sh cleanup <run-id>
```

`check` 默认将当前 Git 改动映射到用户 capability，并运行最小完整 Journey 集；`--all` 才要求全量隔离
回归。`release` 自动组装候选发布门并自动清理，`review` 在已绑定的线上验收环境保留数据直到明确
`cleanup <run-id>`。Journey、Case、Checkpoint、isolated/live、证据等级和 Provider 拓扑是内部合同；普通
操作者不需要按它们拼装命令。详细产品接口和迁移门见
[`e2e-product-interface-redesign.md`](../briefs/e2e-product-interface-redesign.md)。

两种模式使用同一种 Cockpit Next Persona 语义、同一套 Playwright 断言风格和证据格式。`contract` 使用本机
隔离数据与确定性 wire-level Provider，只证明 UI、Panel、OC App、调度和 publication 合同能正确组装；它是
快速预检，**不能证明模型理解了任务，也不能证明 Agent/Hand 会做对**。`full` 连接明确指定的真实部署、Host、
Codex/Pi Agent、模型 Provider 和权威存储，允许并要求产生真实 token/cost。涉及 Agent/Hand 语义的 Case 只能
标为 `evidence: real-agent`、只能在 `full` 运行；架构检查拒绝用 contract/mock 为这类 Case 结案。

只有满足以下全部条件的用例才称为系统 E2E：

1. 业务动作从 Cockpit Next 的可见控件发起，Playwright 只充当人的眼睛和手；
2. 请求经过真实 Next 静态应用、真实 Panel 进程、真实 OC App Host 和该业务的真实 Application/Domain；
3. Cockpit/OC 自己的 `/api/*`、`/v1/*` 不允许被 `page.route()`、HAR 回放或预制响应替换；
4. 动作同时断言可见反馈、跨层请求、authority 终态，并通过 reload 或新 context 证明不是前端缓存；
5. 失败留下足以由人复盘的时间线、截图、URL、请求摘要、终态摘要和 Playwright trace；
6. 涉及 Agent/Hand 的 Full Case 还必须核对目标 Host/Machine/Agent、唯一语义 marker、真实 Session 和非零用量；
7. 测试数据、cookie、token、密码、完整 transcript 与 Provider 原文不进入 Git。

## 唯一用户路径与系统边界

```text
Persona / Playwright
        │ 可见导航、输入、点击、键盘、刷新
        ▼
Cockpit Next ── /api ──► Panel ── authenticated /v1 ──► OC App
                                                           │
                                      ┌────────────────────┴───────────────────┐
                                      ▼                                        ▼
                              OC authority/storage                     Provider authority
                                                                    Kanboard/Omnigent/Prefect/
                                                                    Hermes/Notebook/...
```

浏览器不得调用测试控制 API 来完成业务动作。环境编排器可以在浏览器打开前通过 owner adapter 或受限 fixture
接口 seed 最小前置数据，在测试结束后清理；测试 runner 可以只读 fixture/oracle 来核对最终状态。这些入口只
绑定 loopback、只存在于测试进程，不能编译进 Panel 或 OC App 的产品路由。

`contract` 中被替代的是系统外部的 Provider wire，而不是 OC 产品层：例如确定性 Kanboard server 要实现
Kanboard JSON-RPC 合同，OC App 仍使用生产 `KanboardWorkStore`。Cockpit Next 使用生产构建与 preview server，
避免开发模块加载行为掩盖真实页面资源问题。Prefect Server、部署、调度器、Automation Worker 与 Information
Delivery Worker 使用仓库真实运行代码；确定性 Omnigent/Hermes wire 收到自动任务、Resident 批准动作或
Information Officer 委派后，以运行时生成的 Hand 凭据从真实 MCP/Contexture publication 写入对应 owner，
再由真实完成门或 Outbox receipt 裁决终态。未声明的外部调用必须 fail closed，防止测试意外访问开发机上的
真实 Provider 或产生费用。

`full` 不起测试 Provider、不注入浏览器响应。它要求操作者显式提供目标 Cockpit Next origin、短期身份、目标
Host/Agent/Workspace/Project；缺少任一机器绑定、真实模型语义、非零用量、清理能力或业务终态均应失败，不能
静默 skip，也不能跨机器 fallback。真实模型只在 `full` 中运行。

## 测试分类重整

原来被称为“三种 E2E”的内容保留其有效价值，但不再保留三个 E2E 入口：

| 现状 | 新定位 | 是否从 E2E 入口运行 | 迁移规则 |
|---|---|---:|---|
| `cockpit/web-next/ui-contract` 的 `page.route` 用例 | UI contract、布局、a11y、故障呈现 | 否 | 继续快速验证组件和页面合同，禁止由系统配置收集 |
| `tools/verification/provider_journeys` 与 `deployment_contract` | Provider/接口集成门与迁移素材 | 否 | 用户旅程迁入 Cockpit Next；剩余黑盒探针只按 integration/contract 命名 |
| `cockpit/web-next/e2e-system` | 唯一 Persona Journey 套件 | 是 | 所有系统 E2E 从这里执行 |

单元、Domain、HTTP contract、capability、UI contract 和 accessibility 测试仍是必要的内层门，但不得因名称
方便而宣称覆盖真人闭环。代码覆盖采用分层责任：所有用户可达的核心业务义务都映射到 Persona Journey；纯函数、
组合爆炸、异常注入和不可见 adapter 分支由内层门覆盖。目标是项目代码没有“无验证责任的孤岛”，而不是让浏览器
机械触发每一行；前者能给真实信心，后者只会制造昂贵且脆弱的假覆盖。

## Journey、Case 与 Checkpoint 模型

测试采用三层结构，不能再把页面动作数当作案例数：

- **Journey**：Persona 为一个业务目标完成的完整闭环，是执行和体验 Review 的最小真实性单位；
- **Case**：Journey 中一个有独立业务风险和预期结果的场景，可被变更映射选中；选中后仍运行包含它的完整 Journey；
- **Checkpoint**：Case 内的可见、传输、authority 与持久化断言，以及 Founder 需要判断的体验问题。

每条 Journey 是稳定的用户意图，而不是某次版本里按钮坐标的录像。Journey 由四段组成：

1. `Given`：编排器创建隔离实例和最小 seed，记录 seed ref，不创建待验证的业务结果；
2. `When`：Persona 只经页面执行导航和动作；
3. `Then`：断言页面语义、关键 HTTP 状态与 authority oracle；
4. `Persisted`：reload、重登或新 browser context 后再次从页面找到相同事实。

终局 Journey catalog 由 `e2e/coverage-manifest.json` 机器维护：

| ID | Persona 意图 | 必须经过 | 关键持久终态 | 环境资格 |
|---|---|---|---|---|
| J01 | 账号准入、身份与恢复 | Admission → Account Session | 错误凭据关闭失败；深链、退出、重登和认证身份成立 | contract |
| J02 | 方向到项目材料 | Area → Goal → Project → Intent / Memory / Documents | 项目身份、意图、记忆、文档策略和关系可恢复 | contract |
| J15 | Resident 定时自动化 | Provider 身份 → 创建 → 立即运行 → 产物 → 暂停/恢复 → 修改/删除 | Cockpit 只使用统一 Resident 合同，任务仍由真实 Schedule Provider 承载，历史可读且删除后无幽灵排期 | contract |
| J03 | 人工工作与 Task DAG | Task board → Work/Memory → Kanboard | Task、状态、依赖、Context 和归档一致 | contract/full |
| J04 | 自动 Task、Session 与 HITL | Runtime policy → Prefect → Omnigent | attempt、binding、CAS 控制与交付闭合 | contract |
| J05 | Resident 助理产生业务结果 | Assistant → Hermes → Notebook owner | 原生 Session 可恢复，批准后的 MCP 写入在 owner 页面可见 | contract |
| J06 | 信息分诊与知识 | Today → Officer → Outbox/Notebook/Memory | enrich、triage、delivery receipt、capture、正文和 promotion 可恢复 | contract |
| J07 | 团队治理与能力演进 | Team → TeamOps → provider | Draft、taskset、run、promotion 和 learning 回执成立 | contract |
| J08 | 个人 Desk 文件生命周期 | Files → Workspace/Storage | mkdir、upload/read、move、trash/restore 跨刷新成立 | contract/full |
| J09 | 程序访问凭据生命周期 | System → Account credential | 秘密只显示一次，台账和撤销持久化 | contract |
| J10 | 系统健康与双 Role Map | System/Architecture → Operations | 空、异常、未知不冒充健康；声明与运行命令面分离 | contract/full |
| J11 | 三机真实 Agent 现场 | Cockpit Execution → Studio → Host → Codex/Pi → Model | 核心 Codex、北京 Pi、新加坡 Pi 各有语义结果、精确落点与非零 token | full/real-agent |
| J12 | 双项目真实自动执行 | Project Task → Prefect → Runner → Pi Hand → OC MCP | 两台 Pi 各自完成 findings/acceptance；每 Task 恰好 1 Attempt/1 Session 且不换机 | full/real-agent |
| J13 | 对话优先的执行现场控制 | Message/Execution context → Resident → OC MCP/Hands | 执行上下文进入同一 Resident 对话；首轮命令携带 target 且不由浏览器本地处理 | isolated/live |
| J14 | 手机消息与共享现场控制 | `/m` → Message/Project Session → Resident | 390px 指令台、Message 上下文、手机创建的共享 Session 与语音关闭失败边界可恢复 | contract |
| J16 | 多用户授权与数据隔离 | System 权限管理 → Authorization → Project/个人/组织资源 | 新成员默认无 Project；授予、撤销即时生效；A/B 与 T1/T2 不泄漏 | contract/full |

contract 的最低 smoke 为 J01、J03、J08、J09、J16；Full smoke 额外以 J11 的三机真实模型链作为发布硬门。
其余可按代码路径和风险逐步加入，但仍从同一个命令选择，不形成新的入口。桌面 Chromium 是最低持续门；

J16 必须使用至少两个 Principal，并覆盖个人、Project、Tenant 三类 ResourceScope。测试不能只断言按钮隐藏：
还要用同一活跃 Session 直调 REST/MCP，验证猜测 ID、list/search/count、缓存、流和异步重放均由服务端拒绝；
权限或 Membership revision 更新后不得等待重新登录。当前发布允许一个部署内的多用户单 Tenant；T1/T2 用
Authorization 领域与迁移隔离测试验证，直到所有业务 Owner 表具备 Tenant 复合键前，不在同一运行实例 seed
两个 Tenant 的业务行。
390px PWA 和 Firefox/WebKit 用同一 Journey 的设备 project 扩展，
不能复制另一套业务步骤。

## 旧三类入口的吸收结论

旧入口不是简单删除，而是逐项拆解其测试意图：

| 旧入口 | 原本试图证明 | 终局承接方式 |
|---|---|---|
| Next browser E2E | 路由、布局、a11y、故障呈现以及大量 mock 业务动作 | 视觉/异常继续留在 `ui-contract`；真实业务动作映射到 J01–J14 |
| Legacy browser E2E | 项目创建、Task/DAG、Session、权限、Team、Runtime、Workbench SSO 等旧体验不变量 | 在对应 Next Journey 跑绿前保留为迁移库存；不再新增 Legacy Journey |
| Golden/provider + capability/boundary | 真实 Hand、automatic Task、Resident、Provider cost/cleanup，以及部署面认证/能力合同 | 真实模型与跨机路径进入 J11/J12；纯协议探针留作 integration/release gate，不再称 E2E |

特别地，旧 Golden 的 GJ01（同一 Task 的多 Session）、GJ02（DAG 自动调度）和 GJ03（Resident 创建 Schedule）
分别成为 J03/J04/J05 的 provider-backed Case，不得仅由浏览器 mock 宣称吸收。旧用例到 Journey 的逐文件
迁移证据仍由 `e2e/migration-manifest.json` 保存。

## 单一入口下的增量回归

“一个入口”表示只有一种 Persona 语义和一种 runner，不表示每次必须全量执行：

| 选择 | 用途 | 行为 |
|---|---|---|
| `smoke` | 每次提交的最低纵向门 | 跑关键业务权威的短闭环 |
| `affected` | 日常开发回归 | Git diff 与 manifest 的 capability paths 匹配，运行最小完整 Journey 集；无匹配时回退 smoke |
| `area <name>` | 模块开发 | 运行一个业务域的全部 Journey |
| `journey <JID>` | 定位或人工验收前 | 运行一条完整 Journey |
| `case <CID>` | 某业务情形变更 | 定位 Case 后重跑其完整 Journey，不跳过前置业务状态 |
| `regression` | 合并、夜间、候选发布 | 运行当前环境可执行的全部 Journey |

selector 同时校验 manifest 的环境资格，只决定收集哪些 Journey，不能改变 Journey 步骤、伪造 Provider 或降低断言。
显式选择不具备 `full` 资格的 Journey/Case 必须在 Playwright 启动前失败；不得以 zero-test 或 runtime skip 假绿。
`full` 环境中的高成本
Provider Journey 由 release/nightly 调度；PR 使用 wire-compatible contract Provider。覆盖清单的目的在于发现
遗漏和计算变更影响，不设置“到 80% 即停止”的上限。

功能回归与前端交付体积是两道独立的门。Cockpit Next 的生产构建通过 `npm run report:bundle` 执行版本化预算：
总 gzip、最大单个 JavaScript 和最大单个 CSS 任一超限都会失败。体积门防止一个功能正确的版本在真实网络上变得
不可用；它不能替代 Persona Journey，也不把性能数字冒充业务覆盖。

## 代码目录合同

```text
e2e/
  run.sh                    # 唯一操作者入口
  pack-remote-source.sh     # 只打包一个已提交 revision，排除 secret/ignored artifact
  select.mjs                # diff/area/journey/case → Playwright tags
  coverage-manifest.json    # capability、Case、Journey、风险、变更路径
  migration-manifest.json   # 旧三类入口的逐项迁移台账
  founder-review.mjs        # 自动证据 → Founder Review 清单
  system/                   # 隔离 stack、seed、wire Provider；不含浏览器业务动作
cockpit/web-next/e2e-system/
  journeys/<area>/*.spec.ts # 完整 Persona Journey
  support/                  # 登录、元数据、证据；禁止业务 shortcut
```

Spec 不按页面拆分，因为一个 Journey 应跨页面、跨模块、跨 authority；目录的 `<area>` 表示 Journey 的首要
业务归属。共享 helper 只能封装登录、可观测性和证据写入，不能替 Persona 调接口完成待测业务动作。

## 断言与证据合同

一次动作的绿色至少包含三类相互独立的证据：

| 层次 | 示例 | 防止的假阳性 |
|---|---|---|
| 用户可见 | 按钮状态、成功反馈、卡片进入“进行中”列 | 后端成功但页面没更新或表达错误 |
| 传输 | `POST /api/projects/:project/tasks` 的状态、随后真实读取 | 页面乐观更新、错误 URL、Panel 未参与 |
| 权威/持久化 | Kanboard/OC oracle 的 Task 状态；reload/新 context 后页面一致 | mock 响应、React cache、未落盘 |

每个测试产生一个脱敏 artifact directory：

```text
output/playwright/system/
  founder-review.md      # 本轮 Checkpoint → Founder 人工判断表
  stack-process-tail.json # 隔离进程的脱敏尾日志
  test-results/<journey>/
    timeline.json        # step、时间、页面 URL、可见结论、请求摘要、authority 摘要
    01-login.png
    02-created.png
    03-persisted.png
    trace.zip            # 仅失败时保留
  report/index.html
```

`timeline.json` 只允许保存 allowlist 字段。请求记录不得包含 `Cookie`、`Authorization`、密码、邀请码、token、
prompt/transcript 正文或未经裁剪的响应。截图如可能包含敏感业务数据，`full` 默认只写本机 gitignored output，
上传 CI 前必须有独立脱敏策略。

## 环境与数据安全

`contract` 编排器遵守以下硬约束：

- 全部服务绑定 `127.0.0.1`，端口冲突直接失败；
- 每次运行使用 `mkdtemp` 创建 `OC_STORAGE_ROOT`、`OC_PLATFORM_ROOT` 和临时 home；
- 使用代码内明确标记的 synthetic WorkOS assertion/Account session secret；不读取仓库 `.env`；
- 子进程环境删除真实 Provider credential，并把已支持的 Provider endpoint 指向测试 wire；
- stdout/stderr、timeline 与错误信息经过 secret-key/header 过滤；
- 正常结束和信号中断都终止子进程并删除临时数据；失败 trace 位于 gitignored `output/`；
- pre-commit/CI 扫描 E2E 改动，禁止疑似 bearer、cookie、API key 和本机真实 origin 进入版本库。

`full` 只从进程环境或外部 secret store 取得短期 `OC_E2E_SESSION_TOKEN`；不接受用户名/密码回退，命令行和版本库配置
不接受明文值。真实拓扑由显式 Host ID、Agent ID、Workspace、Project 和 Runner 注入，测试首先通过 Cockpit
只读投影核对这些绑定。清理使用本次 run 唯一 label/ref，只处理由本次 Journey 创建的 Provider 资源；清理
失败使测试失败并列出资源 ref，但不输出凭据。

## 执行编排与失败语义

系统配置只启动一个 stack supervisor。它负责按依赖顺序准备 fixture、启动 Provider wire、OC App、Panel 和
Cockpit Next，逐层等待 health，再把控制权交给 Playwright。任何子进程提前退出，supervisor 都使整套测试
失败；禁止因复用开发机上恰好存在的端口而得到绿色。

失败按最外层首个不成立的不变量归类：

- `environment`：端口、二进制、build 或 health 未就绪；
- `admission`：登录、session、permission 或 scope 不成立；
- `transport`：Next→Panel→OC App 请求失败或合同错；
- `authority`：Provider/存储未形成预期终态；
- `experience`：终态正确但用户不可见、不可操作或恢复错误；
- `semantic`：仅 `full`，模型回答或验收语义不满足标准；
- `cleanup`：创建的外部资源未被归档/释放。

报告不能用重试掩盖确定性错误。CI 重试只用于收集第二份 trace；两次结果均展示，flaky 要作为缺陷治理。

## 迁移与退役门

重构按纵向切片迁移，不以一次批量改名假装完成：

1. 建立 supervisor、隔离数据、Provider wire、system Playwright config 和 J03；
2. 将根入口的 `contract` 切到新套件，并让架构门禁止 system spec 使用 `page.route`；
3. 建立 Legacy/Golden 用例到 J01–J10 的不变量清单；只有目标 Journey 真实跑绿后才删除旧用例；
4. 迁入自动化/HITL、Assistant、TeamOps、Knowledge、Admission/Recovery；
5. 让 `full` 复用同一 Persona Journey 连接真实部署，吸收旧 Golden 的 token/cost 与清理断言；
6. 删除旧 E2E runner 和 E2E 命名；capability/boundary 若仍独立有价值，移入 integration/release gate；
7. 最终仓库中任何名为 E2E 的命令都必须落到 Cockpit Next Persona Journey。

旧测试退役必须留下可机器检查的 coverage manifest。每个旧 spec 映射到目标 Journey；尚未被吸收的 case
不变量继续留在重分类后的可执行文件中。Journey 映射为 `covered` 前必须有同一提交或更早提交中的绿色证据，
不能只凭人工判断删除。

## Founder 人工 Review 与最终闭环

每次 runner 无论成功或失败都会在 `output/playwright/system/founder-review.md` 生成本轮清单。自动失败时先看
trace/timeline 处理正确性；自动通过后，Founder 在同一候选 Cockpit Next 按 Journey 顺序亲自操作，并对每个
Checkpoint 填写 `符合 / 有摩擦 / 错误` 与一句原因。敏感的一次性配置步骤不截图、不复制到 Receipt。

最终闭环为：

```text
设计清单 → affected/regression 自动 E2E → 三层证据 → Founder 真人复做
        → Founder Acceptance Receipt → 缺陷/体验改进 → 对应 Case 回归
```

自动断言负责“逻辑是否正确、状态是否真实持久”；Founder Review 负责“流程是否合理、表达是否可信、操作是否
顺手”。候选发布必须同时满足：关键 Journey 自动绿色、无未解释 cleanup、Founder Receipt 无阻断项。Founder
提出的问题必须回填具体 Case ID；修复后可用 `case <CID>` 快速重跑其完整 Journey。

## 代码证据

- `e2e/run.sh:1`：唯一公开 E2E 命令及 contract/full 模式选择。
- `e2e/system/stack.mjs:1`：隔离 stack、测试 Provider、真实 Host 生命周期与清理。
- `e2e/system/agent_turn.py:1`：确定性外部 Agent 通过认证 MCP 发布 Task findings/acceptance，不直写 OC 存储。
- `e2e/system/resident_capture.py:1`：获批 Resident 使用认证 MCP 写入 Notebook，并由 owner 页面验证结果。
- `e2e/system/information_turn.py:1`：Information Officer 经认证 MCP 完成 enrich/triage/outbox，真实 Worker 回写送达 receipt。
- `cockpit/web-next/playwright.system.config.ts:1`：唯一系统浏览器配置和 artifact 位置。
- `e2e/coverage-manifest.json:1`：J01–J14 的业务义务、证据等级与增量选择映射。
- `e2e/select.mjs:1`：单一入口下的 smoke/affected/area/Journey/Case 选择。
- `e2e/founder-review.mjs:1`：自动证据到 Founder Acceptance Receipt 的生成。
- `cockpit/web-next/e2e-system/journeys/work/task-lifecycle.spec.ts:1`：J03 Persona Journey 与三层断言。
- `cockpit/web-next/e2e-system/journeys/account/admission-lifecycle.spec.ts:1`：J01 的登录拒绝、成功、退出、刷新与重登闭环。
- `cockpit/web-next/e2e-system/journeys/automation/automatic-task-lifecycle.spec.ts:1`：J04 的真实 Prefect Attempt/Session、CAS 接管归还与证据完成闭环。
- `cockpit/web-next/e2e-system/journeys/runtime/real-agent-topology.spec.ts:1`：J11 的核心 Codex、北京 Pi、新加坡 Pi 真实模型现场。
- `cockpit/web-next/e2e-system/journeys/automation/real-automatic-task.spec.ts:1`：J12 的双机 Pi 自动 Task 与语义验收闭环。
- `cockpit/web-next/ui-contract/fixtures.ts:1`：仅属于 UI contract 的浏览器 mock，不得被 system config 收集。
- `oc_app/modules/work/adapters/kanboard.py:1`：contract 模式仍在真实 OC App 内使用的生产 Provider adapter。
