---
doc: design
title: "Cockpit Next 系统端到端验证"
status: current
summary: "系统 E2E 只从 Cockpit Next 进入，以真人可见操作贯穿真实 Panel、OC App 与权威存储，并按 contract/full 两种环境保真度留下可复核证据。"
canon_ref: verification
last_reconciled: "2026-09-09"
owns: [e2e]
---

# Cockpit Next 系统端到端验证

术语索引：[authority](../glossary.md#authority)、[Host](../glossary.md#host)、
[Task Context](../glossary.md#task-context)、[Task DAG](../glossary.md#task-dag)、[Hand](../glossary.md#hand)、
[owner Module](../glossary.md#owner-module)、[Application](../glossary.md#application)、[Domain](../glossary.md#domain)。

## 目的与判定

系统 E2E 回答的不是“某个接口能否返回 200”，而是：**一个人坐在 Cockpit Next 前，只使用页面上可见的
入口，能否完成一件真实工作，并在刷新、重登或新浏览器上下文后看到与权威一致的结果。**

仓库只保留一个对操作者公开的 E2E 入口：

```bash
bash e2e/run.sh contract
bash e2e/run.sh full
```

两种模式使用同一组 Cockpit Next Persona Journey、同一套 Playwright 断言和同一种证据格式。差别只在
Provider 保真度：`contract` 使用本机隔离的数据根和确定性的 wire-level Provider；`full` 连接明确指定的
真实部署与真实 Provider，并允许产生真实 token/cost。不能因为运行模式不同而改走 MCP 脚本、Legacy 页面或
浏览器内 mock。

只有满足以下全部条件的用例才称为系统 E2E：

1. 业务动作从 Cockpit Next 的可见控件发起，Playwright 只充当人的眼睛和手；
2. 请求经过真实 Next 静态应用、真实 Panel 进程、真实 OC App Host 和该业务的真实 Application/Domain；
3. Cockpit/OC 自己的 `/api/*`、`/v1/*` 不允许被 `page.route()`、HAR 回放或预制响应替换；
4. 动作同时断言可见反馈、跨层请求、authority 终态，并通过 reload 或新 context 证明不是前端缓存；
5. 失败留下足以由人复盘的时间线、截图、URL、请求摘要、终态摘要和 Playwright trace；
6. 测试数据、cookie、token、密码、完整 transcript 与 Provider 原文不进入 Git。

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
Kanboard JSON-RPC 合同，OC App 仍使用生产 `KanboardWorkStore`。未声明的外部调用必须 fail closed，防止
测试意外访问开发机上的真实 Provider 或产生费用。

`full` 不起测试 Provider、不注入浏览器响应。它要求操作者显式提供目标 Cockpit Next origin 和凭据引用；
缺少 Provider、费用字段、清理能力或业务终态均应失败，不能静默 skip。真实模型只在 `full` 中运行。

## 测试分类重整

原来被称为“三种 E2E”的内容保留其有效价值，但不再保留三个 E2E 入口：

| 现状 | 新定位 | 是否从 E2E 入口运行 | 迁移规则 |
|---|---|---:|---|
| `cockpit/web-next/ui-contract` 的 `page.route` 用例 | UI contract、布局、a11y、故障呈现 | 否 | 继续快速验证组件和页面合同，禁止由系统配置收集 |
| `cockpit/web/ui-contract` 的 Legacy UI + mock backend | 迁移期回归库存 | 否 | 每条不变量被 Next System Journey 覆盖后删除；禁止新增业务旅程 |
| `tools/verification/provider_journeys` 与 `deployment_contract` | Provider/接口集成门与迁移素材 | 否 | 用户旅程迁入 Cockpit Next；剩余黑盒探针只按 integration/contract 命名 |
| `cockpit/web-next/e2e-system` | 唯一 Persona Journey 套件 | 是 | 所有系统 E2E 从这里执行 |

单元、Domain、HTTP contract、capability、UI contract 和 accessibility 测试仍是必要的内层门，但不得因名称
方便而宣称覆盖真人闭环。反过来，系统 E2E 不复制每个字段组合；它选择少量高价值纵向旅程，证明各内层门
确实组装成产品。

## Journey 模型

每条 Journey 是稳定的用户意图，而不是某次版本里按钮坐标的录像。用例由四段组成：

1. `Given`：编排器创建隔离实例和最小 seed，记录 seed ref，不创建待验证的业务结果；
2. `When`：Persona 只经页面执行导航和动作；
3. `Then`：断言页面语义、关键 HTTP 状态与 authority oracle；
4. `Persisted`：reload、重登或新 browser context 后再次从页面找到相同事实。

首批终局 Journey：

| ID | Persona 意图 | 必须经过 | 关键持久终态 |
|---|---|---|---|
| P01 | 创建并推进一件人工任务 | Account → Space → Task board → Panel → Work/Memory → Kanboard | Task、状态、Task Context 在刷新后仍一致；归档后从活动看板消失 |
| P02 | 配置自动执行并处理 HITL | Project Workspace/Runner → Task DAG → Prefect → Omnigent | policy、attempt、Session binding、control revision 与最终验收闭合 |
| P03 | 与助理完成一次有业务结果的交互 | Assistant UI → OC App → Resident Hermes → owner Module | 回答可见，引用的业务写入可从对应页面重新读取 |
| P04 | 处理团队运营动作 | Team UI → Team/TeamOps → Provider | 审批或变更回执与 Team authority 一致 |
| P05 | 捕获并整理知识 | Today/Knowledge UI → Information/Notebook/Memory | capture、处理状态、正文或引用跨刷新存在 |
| P06 | 账号、接入与恢复 | Admission/System UI → Account/Distribution/Operations | 登录、权限失败、断线恢复、退出和重新登录符合 fail-closed 语义 |

P01 是所有提交的最小系统 E2E；P02–P06 可按代码路径和运行成本分片，但仍从同一个命令选择，不形成新的
入口。桌面 Chromium 是最低持续门；390px PWA 和 Firefox/WebKit 用同一 Journey 的设备 project 扩展，
不能复制另一套业务步骤。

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
- 使用代码内明确标记的 synthetic user/password/session secret；不读取仓库 `.env`；
- 子进程环境删除真实 Provider credential，并把已支持的 Provider endpoint 指向测试 wire；
- stdout/stderr、timeline 与错误信息经过 secret-key/header 过滤；
- 正常结束和信号中断都终止子进程并删除临时数据；失败 trace 位于 gitignored `output/`；
- pre-commit/CI 扫描 E2E 改动，禁止疑似 bearer、cookie、API key 和本机真实 origin 进入版本库。

`full` 只从进程环境或外部 secret store 取得凭据，命令行和配置文件不接受明文值。清理使用本次 run 唯一
label/ref，只处理由本次 Journey 创建的 Provider 资源；清理失败使测试失败并列出资源 ref，但不输出凭据。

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

1. 建立 supervisor、隔离数据、Provider wire、system Playwright config 和 P01；
2. 将根入口的 `contract` 切到新套件，并让架构门禁止 system spec 使用 `page.route`；
3. 建立 Legacy/Golden 用例到 P01–P06 的不变量清单；只有目标 Journey 真实跑绿后才删除旧用例；
4. 迁入自动化/HITL、Assistant、TeamOps、Knowledge、Admission/Recovery；
5. 让 `full` 复用同一 Persona Journey 连接真实部署，吸收旧 Golden 的 token/cost 与清理断言；
6. 删除旧 E2E runner 和 E2E 命名；capability/boundary 若仍独立有价值，移入 integration/release gate；
7. 最终仓库中任何名为 E2E 的命令都必须落到 Cockpit Next Persona Journey。

旧测试退役必须留下可机器检查的 coverage manifest。每个旧 spec 映射到目标 Journey；尚未被吸收的 case
不变量继续留在重分类后的可执行文件中。Journey 映射为 `covered` 前必须有同一提交或更早提交中的绿色证据，
不能只凭人工判断删除。

## 人工 Review 路径

自动回归完成后，操作者使用同一 Journey 文案在候选 Cockpit Next 上复核：登录 → 任务看板 → 创建人工任务
→ 打开详情 → 推进状态 → 刷新/重登 → 查看 Task Context/DAG → 归档。Review 时依次对照截图时间线、页面
用词和实际交互感受；自动断言证明“没有断”，Founder review 决定“是否符合预期、是否顺手”。候选发布不以
自动绿色替代这道体验接受。

## 代码证据

- `e2e/run.sh:1`：唯一公开 E2E 命令及 contract/full 模式选择。
- `e2e/system/stack.mjs:1`：隔离 stack、测试 Provider、真实 Host 生命周期与清理。
- `cockpit/web-next/playwright.system.config.ts:1`：唯一系统浏览器配置和 artifact 位置。
- `cockpit/web-next/e2e-system/task-lifecycle.spec.ts:1`：P01 Persona Journey 与三层断言。
- `cockpit/web-next/e2e-system/admission-lifecycle.spec.ts:1`：P06 的登录拒绝、成功、退出、刷新与重登闭环。
- `cockpit/web-next/ui-contract/fixtures.ts:1`：仅属于 UI contract 的浏览器 mock，不得被 system config 收集。
- `oc_app/modules/work/adapters/kanboard.py:1`：contract 模式仍在真实 OC App 内使用的生产 Provider adapter。
