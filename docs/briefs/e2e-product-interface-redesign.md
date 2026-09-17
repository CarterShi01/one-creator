---
doc: plan
title: "E2E 作为测试产品：意图式入口、变更影响选择与线上人工验收生命周期"
status: implemented-pending-live-acceptance
owner: architect
created: "2026-09-17"
source_commit: "6b4a4710c83353c87ea0a84c407537c836e8c7ee"
summary: "把 contract/full、Journey/Case、证据等级和清理策略收进 E2E 内部，外部只暴露检查改动、发布验证、线上验收、查看状态和清理五个用户动作；保留并机器守护既有全部业务覆盖。"
related:
  - ../design/80-verification/e2e.md
  - ../runbooks/cockpit-next-system-e2e-review.md
  - conversation-first-execution-control-detailed-design.md
---

# E2E 作为测试产品

> 本文的公共动作、覆盖 catalog、Founder identity gate、J13 线上现场自建与精确 cleanup 已落到
> `e2e/run.sh` 和系统 Journey。真实线上验收仍必须由已绑定的 Founder Session 触发；在未绑定的环境中，
> `review/release` 会在创建资源前安全失败。
>
> 本次重构只允许调整既有 `e2e/` runner、manifest、Playwright support、Journey metadata 和验证文档，
> 不新增 OC owner Module、产品数据库或顶层业务目录。若 E2E 运行收据需要远端长期 authority，必须先单独申请
> 架构决策；不能把测试编排状态塞进 Work、Assistant、Automation 等业务 owner。

## 0. 最终设计结论

E2E 对外是一个小产品，而不是测试框架参数的透传层。使用者只需要回答五种问题：

1. **我刚改的代码有没有破坏相关功能？** 使用 `check`；
2. **这个候选版本是否达到发布门？** 使用 `release`；
3. **请在线上准备一轮真实数据，留给我亲自体验。** 使用 `review`；
4. **现在有哪些测试或待验收现场？** 使用 `status`；
5. **这一轮我看完了，清理它。** 使用 `cleanup`。

公开入口保持一个：

```bash
bash e2e/run.sh check
bash e2e/run.sh release
bash e2e/run.sh review
bash e2e/run.sh status
bash e2e/run.sh cleanup <run-id>
```

`contract`、`full`、`evidence`、`affected`、`smoke`、`Journey ID`、`Case ID`、`retain fixture` 和 Provider
拓扑参数全部降为内部实现合同。默认帮助、日常文档和成功输出不要求使用者理解这些词。

Journey/Case/Checkpoint 不会删除。它们继续作为内部覆盖模型、最小真实性执行单位和问题溯源标识，只是不再是
Founder 或普通开发者必须先理解的命令语法。

## 1. 用户需求与产品原则

### 1.1 必须满足的外部需求

- 修改一个功能时，默认只运行与改动相关的完整用户旅程，不跑全部回归；
- 选择过程可解释：运行前明确显示“检测到什么改动、为什么选择这些功能”；
- 必要时可以主动要求全量检查，但全量不是默认值；
- 发布检查可以使用真实部署、真实 Provider、真实 Agent 和真实模型，但操作者不手工拼装内部模式；
- 线上人工验收会创建可识别的真实数据，并一直保留到 Founder 明确执行清理；
- 人工验收期间可以从手机或 PC 继续使用产品，不依赖本地临时服务仍在运行；
- 清理只影响指定 `run-id` 创建的对象，不按宽泛标题前缀扫描，不清理其他待验收现场；
- 自动和人工证据都能回溯到同一次运行；
- 重构不能删除、跳过或降低现有 Journey、Case、Checkpoint 和 authority 断言。

### 1.2 产品原则

1. **意图优先**：命令表达用户要完成的事情，不表达测试框架怎样实现；
2. **安全默认**：`check` 默认增量、隔离、无费用、自动清理；`review` 默认线上、保留、显式清理；
3. **选择可解释**：任何自动选择都有路径、能力和依赖理由，不能只输出一条正则；
4. **证据不冒充**：隔离环境通过不能冒充真实 Agent 通过；无法在线验证时明确阻断或降级说明；
5. **数据有归属**：每个外部对象绑定唯一 `run-id` 和精确 ref；
6. **失败也可审查**：`review` 失败仍保留已创建数据和证据，除非安全回滚是产品不变量的一部分；
7. **覆盖只能显式迁移**：不存在“spec 文件还在，所以大概没丢”的默契，catalog 与 executable 必须双向校验。

## 2. 对外产品接口

### 2.1 `check`：验证本次改动

```bash
# 默认：自动读取相对基线的提交、暂存区、工作区和未跟踪文件，只跑受影响功能
bash e2e/run.sh check

# 明确要求全部可在安全隔离环境验证的功能
bash e2e/run.sh check --all

# 高级但仍是产品语义：主动检查一个用户功能
bash e2e/run.sh check --feature conversation-control

# 只显示计划，不启动环境
bash e2e/run.sh check --plan
```

默认行为：

- 自动计算 Git merge-base，不要求使用者知道 `affected`；
- 将改动映射到用户功能及完整 Journey；
- 使用隔离、安全、无真实模型费用的执行目标；
- 运行结束自动停止服务并清理临时数据；
- 保留报告、失败 trace 和脱敏时间线；
- 输出没有覆盖映射的产品代码时，规划直接失败并指出缺失规则，不用无关 smoke 假装已经覆盖。

`--all` 是显式逃生口，不是日常建议。`--feature` 使用稳定的用户功能名，而不是页面文件名、Journey ID 或
Provider 名。Journey/Case 精确选择仍可作为隐藏的维护者调试能力存在，但不出现在默认帮助中。

### 2.2 `release`：候选发布验证

```bash
bash e2e/run.sh release
```

`release` 根据 catalog 组装发布门，而不是机械地把所有测试再跑一遍：

- 先运行受影响功能的隔离回归和全局最低安全基线；
- 对需要部署真实性的功能连接候选部署；
- 对 Agent/Hand、模型语义和跨机路由自动选择真实 Agent 证据；
- 只运行 catalog 声明为发布硬门的高成本真实路径；
- 创建唯一测试数据，收集证据后自动归档或清理；
- 任何真实资源清理失败都使发布门失败；
- 不为人工体验保留数据。需要留场时应使用 `review`。

CI、nightly 或 release automation 可以使用同一动作；具体目标环境和凭据来自一次性绑定的安全运行配置，不能要求
日常使用者手工设置十几个 `OC_E2E_*` 环境变量。

### 2.3 `review`：准备线上人工验收现场

```bash
# 默认只准备本次改动影响的线上用户功能
bash e2e/run.sh review

# 明确要求准备所有具备线上验收资格的功能
bash e2e/run.sh review --all

# 主动准备一个用户功能
bash e2e/run.sh review --feature conversation-control
```

`review` 是 Founder 最重要的验收动作：

1. 先对所选功能运行安全的隔离预检；
2. 再连接已经绑定的候选/线上验收环境；
3. 创建带唯一 `run-id` 的真实 Project/Task/Session/Attempt/文件或其他必要对象；
4. 完成可自动裁决的断言，但不执行最终清理；
5. 写入运行收据和精确 cleanup plan；
6. 输出可直接打开的 PC 和手机体验链接、功能说明和待判断问题；
7. 状态进入 `awaiting_review`，直到显式执行 `cleanup <run-id>`。

如果某个受影响功能尚不具备线上 Journey，`review` 必须在创建数据前明确报告“缺少线上验收能力”。它可以展示已经
通过的隔离预检，但不能把隔离结果称为线上验收，也不能静默跳过该功能后返回绿色。

### 2.4 `status`：查看运行和待验收现场

```bash
bash e2e/run.sh status
bash e2e/run.sh status <run-id>
```

默认列表只突出需要人处理的运行：

- `running`
- `awaiting_review`
- `review_failed`
- `cleanup_failed`

单轮详情显示：

- 被验证的用户功能；
- 代码 revision 和部署 revision；
- 自动检查结论；
- 线上体验链接；
- 创建的业务对象摘要；
- 是否仍在保留数据；
- Founder review 结论和备注（若已记录）；
- 下一条建议动作。

默认输出不展示 Provider 拓扑、内部 mode、Playwright grep 或 secret 来源；`--verbose` 才显示维护信息。

### 2.5 `cleanup`：显式结束一轮验收

```bash
bash e2e/run.sh cleanup <run-id>
```

交互运行时先要求记录本轮结论：`通过 / 有问题 / 放弃` 和可选备注；自动化调用可通过显式参数提供。随后：

- 读取该 run 的精确对象清单；
- 先打印 dry-run 摘要；
- 归档 Task、结束/归档 Session、释放临时绑定并处理本轮文件；
- 不删除截图、timeline、trace、用量证据和 Founder receipt；
- 操作幂等，重复执行不会误伤；
- 部分失败时记录剩余 refs，状态为 `cleanup_failed`，可从相同 `run-id` 重试；
- 完成后状态为 `cleaned`。

`cleanup` 不支持“删除所有 E2E 数据”或按标题前缀清理。批量清理由多个明确 `run-id` 组成，并逐轮显示计划。

## 3. 一条命令背后的内部决策

外部动作由 planner 编译为不可变执行计划。内部概念仍然存在，但不泄漏给普通操作者：

| 内部维度 | 可能值 | 由谁决定 |
|---|---|---|
| 执行目标 | isolated / live | 动作与 Journey 资格 |
| 证据要求 | contract / deployed / real-agent | 功能风险和断言责任 |
| 选择范围 | capability / Journey / Case / baseline | 影响规划器 |
| 数据策略 | ephemeral / retain-until-review | 对外动作 |
| 浏览器/设备 | desktop / mobile / cross-browser | Journey 与发布策略 |
| 成本策略 | free / metered | 证据要求和预算 |

固定映射如下：

| 对外动作 | 默认范围 | 目标 | 数据策略 |
|---|---|---|---|
| `check` | 本次改动 | isolated | ephemeral |
| `check --all` | 全部隔离能力 | isolated | ephemeral |
| `release` | 受影响 + 发布基线 | planner 混合 isolated/live（线上均为 Founder） | ephemeral |
| `review` | 本次改动 | isolated preflight + live（线上均为 Founder） | retain-until-review |
| `review --all` | 全部可线上验收能力 | isolated preflight + live | retain-until-review |

这不是五套 runner。它们都经过同一个 planner、同一个 Persona Journey catalog、同一个 Playwright executor 和同一
证据/收据格式。

## 4. 变更影响选择设计

### 4.1 Catalog 从“测试列表”升级为“用户能力图”

`e2e/coverage-manifest.json` 升级时保留原 Journey 和 Case，新增稳定的 capability 层：

```json
{
  "capabilities": [
    {
      "id": "conversation-control",
      "title": "通过对话读取并控制执行现场",
      "paths": [
        "oc_app/modules/resident/**",
        "hands/control/**",
        "cockpit/panel/src/assistant.ts",
        "cockpit/web-next/src/surfaces/assistant/**"
      ],
      "journeys": ["J05", "J13"],
      "depends_on": ["runtime-control", "founder-messages"]
    }
  ]
}
```

capability 是用户可理解的功能，不等于代码目录。一个 capability 可以跨多个 owner；一个 Journey 也可以证明多个
capability。依赖边用于表达共享控制面影响，例如 Assistant command transport 的改动会同时选择 Resident 与执行
现场控制 Journey。

### 4.2 选择算法

planner 按固定顺序工作：

1. 收集 merge-base 到 HEAD、暂存区、工作区和未跟踪文件；
2. 将每个产品路径匹配到 capability；
3. 沿 `depends_on` 和反向消费关系扩展受影响 capability；
4. 合并对应 Journey，Case 命中仍运行包含它的完整 Journey；
5. 根据风险加入最小安全基线，而不是加入全部回归；
6. 根据动作过滤执行目标资格和证据等级；
7. 输出选择理由，再启动任何服务或产生费用。

选择结果示例：

```text
检测到 12 个产品改动

受影响功能
  • 对话控制执行现场
    原因：assistant control API、mobile composer
  • Founder 执行消息
    原因：被“对话控制执行现场”依赖

将验证
  • Resident 连续对话与有后果动作
  • 消息携带执行上下文进入同一控制面
  • 最低账号准入基线

未选择其余 10 条 Journey：没有路径或能力依赖影响
```

### 4.3 未映射改动的规则

- 纯文档、注释和不会进入产品构建的工具文件可明确判定为 `no-product-impact`；
- 已声明的全局构建、路由壳、Account session 或共享合同改动选择对应安全基线；
- 新增或修改的产品路径没有 capability 映射时，planner 失败并列出路径；
- 禁止“没匹配到就跑 smoke 并返回绿色”，因为这会掩盖覆盖 catalog 已过期；
- 操作者可以临时 `--all` 获得信心，但不能用 `--all` 代替补充永久映射。

## 5. Review run 与数据生命周期

### 5.1 运行状态机

```text
planned
   │
   ▼
running ───────────────► failed
   │                        │ review 动作仍可保留现场
   ▼                        ▼
automated_passed ─────► awaiting_review
                           │
              ┌────────────┼────────────┐
              ▼            ▼            ▼
           accepted   review_failed   abandoned
              └────────────┼────────────┘
                           ▼
                     cleanup_running
                       │          │
                       ▼          ▼
                    cleaned  cleanup_failed
```

`check` 和 `release` 在自动证据结束后进入自动 cleanup 分支，不进入 `awaiting_review`。`review` 无论自动断言成功还是
失败，都必须形成可见的终态；如果安全边界不允许保留半成品，Journey 必须把安全回滚本身记录为证据，并解释没有可
体验数据的原因。

### 5.2 Run receipt

每次运行形成版本化、脱敏的收据：

```json
{
  "schema_version": "oc.e2e-run/1",
  "run_id": "e2e-20260917-...",
  "action": "review",
  "state": "awaiting_review",
  "source_revision": "...",
  "deployment_revision": "...",
  "capabilities": ["conversation-control"],
  "journeys": ["J05", "J13"],
  "experience_links": [],
  "created_resources": [],
  "cleanup_plan": [],
  "evidence": []
}
```

收据只保存 allowlist 字段和 opaque ref，不保存 Cookie、bearer、密码、完整 prompt/transcript 或 Provider 原文。初始
实现保存在既有 gitignored `output/playwright/system/runs/<run-id>/`；若未来需要跨机器共享 receipt，应复用批准的
artifact storage，而不是新增 OC 业务 authority。

### 5.3 在线对象归属

- 每个创建动作先取得 `run-id`；
- 支持 metadata/tag 的 Provider 写入结构化 run ownership；
- 不支持 tag 的 Provider 使用唯一 label，同时把返回 ref 写入 receipt；
- cleanup 只消费 receipt 中的 exact ref；
- 已存在对象只能被引用，不能被登记为本轮可删除资源；
- Task 与 Session 优先归档，保留审计历史；
- Prefect terminal run 和测试证据按其既有保留策略处理，不伪造硬删除；
- `Full E2E ` 之类宽泛前缀扫描只能在迁移期用于发现孤儿，不能执行删除。

## 6. 覆盖无损合同

### 6.1 当前基线必须先冻结

重构开始前生成机器可读基线，至少包含：

- J01–J12 在现有 `coverage-manifest.json` 中的全部 Case；
- J13 `conversation-context-control.spec.ts` 的 C120、C121；
- 每条 Journey 的 Checkpoint 数、模式资格、证据等级、spec 路径和风险；
- `migration-manifest.json` 尚未退役的遗留不变量；
- UI contract 与 provider/deployment integration gate 的边界，防止被错误算作 Persona E2E。

当前存在一个必须先修复的 catalog 漏洞：J13 spec 已可执行，但尚未登记在
`e2e/coverage-manifest.json`，现有 architecture check 只验证 manifest → spec，没有验证 spec → manifest。重构第一步应
先把 J13 纳入基线并补上双向检查，避免新入口上线时无意漏跑它。

### 6.2 Architecture gate 必须新增的检查

1. 每个 manifest `covered` Journey 必须有唯一 spec；
2. 每个 system Journey spec 必须被 manifest 唯一登记；
3. manifest 与 spec 的 Journey ID、Case ID、资格和证据责任完全一致；
4. Case 或 Journey 从 catalog 删除时，必须存在 retirement/migration 记录和替代覆盖；
5. 每个 capability 至少有一个 covered Journey；
6. 每个 Journey 至少属于一个 capability；
7. 产品代码路径必须匹配 capability、明确的 shared rule 或 `no-product-impact` rule；
8. public action 编译出的执行计划不能为空，除非 planner 明确证明本次只有 no-product-impact 改动；
9. `review` 所选 capability 若无 live-qualified Journey，命令必须失败；
10. 新旧入口迁移期对同一选择生成的 Journey 集必须一致。

### 6.3 不允许以重构为理由改变的事实

- 浏览器仍只通过可见产品入口完成业务动作；
- system E2E 仍禁止 `page.route()`、HAR 和产品 API mock；
- Case 选择仍运行完整 Journey；
- reload、新 context、transport、authority 与持久化断言继续存在；
- J11/J12 等真实 Agent 能力继续要求语义结果、模型身份、精确机器落点和非零 token；
- 失败 trace、截图、timeline 和 Founder 判断问题继续保留；
- 旧测试只有在已有 Journey 明确吸收其不变量后才能退役。

## 7. 内部实现边界

不新增顶层目录，沿用现有结构：

```text
e2e/
  run.sh                    # 唯一公开入口；解析五个动作
  coverage-manifest.json    # capability graph + Journey/Case catalog
  select.mjs                # 演进为 planner；输出结构化 plan
  founder-review.mjs        # 演进为 receipt/review guide renderer
  system/                   # isolated stack、run receipt、精确 cleanup adapter
cockpit/web-next/e2e-system/
  journeys/                 # 现有 Persona Journey，不按动作复制
  support/                  # evidence、ownership、cleanup registration
```

可以在这些既有目录中按职责拆分文件，但不建立 `e2e-product`、`review-service`、`test-control-plane` 等新顶层模块，
也不把 runner 生命周期加入 OC 产品模块。

内部执行分为四段：

```text
public action
   → planner（改动 → capability → Journey → target/evidence/data policy）
   → executor（现有 Playwright Persona Journey）
   → evidence collector（timeline/report/receipt）
   → lifecycle（自动清理或 awaiting_review）
```

## 8. 安全运行配置

普通使用者不应设置 Host ID、Runner、Workspace、Project 和十多个凭据变量。目标设计是：

- `check` 完全自包含，不读取仓库 `.env`；
- `release/review` 使用一个预先绑定的命名验收环境；
- `release` 与 `review` 复用同一 Founder browser session；runner 先调用 `/api/me` 校验公开 principal 为 `founder`，绝不以服务账号或测试账号替代；
- 身份从短期 session 或 secret store 注入，收据只记录脱敏的 Founder ref；
- Host、Machine、Agent、Workspace 和 Project 优先由 OC 的公开只读投影发现并校验；
- 无法唯一解析时，以产品语言报错，例如“北京验收执行位有两个候选”，而不是抛出缺少内部 env 名；
- 维护者 `--verbose` 才能看到实际解析出的 Provider 拓扑；
- 任何真实花费之前先展示目标、预计高成本 Journey 和预算边界。

一次性环境绑定不属于每次 E2E 的公开动作，可由部署/运维配置完成。若没有绑定，`review/release` 在创建任何资源前
失败，并给出“验收环境尚未配置”的单一可行动提示。

## 9. 输出体验

### 9.1 `check` 成功

```text
✓ 本次改动检查通过

改动功能：对话控制执行现场、Founder 执行消息
已验证：3 条完整用户旅程，11 个业务场景
未运行：其余功能未受本次改动影响
耗时：4m 18s
报告：output/playwright/system/runs/<run-id>/report/index.html
```

### 9.2 `review` 就绪

```text
✓ 线上验收现场已准备，数据不会自动清理

Run：<run-id>
体验功能：通过对话读取并控制执行现场
PC：<deep-link>
手机：<deep-link>
自动检查：通过
保留对象：1 Task、1 Attempt、1 Session、2 条消息

体验完成后：bash e2e/run.sh cleanup <run-id>
```

### 9.3 失败

失败首页只回答：

1. 哪个用户功能失败；
2. 用户看到什么；
3. 首个不成立的不变量是什么；
4. 数据是否还保留；
5. 下一步应该看哪个链接或执行哪个动作。

环境、admission、transport、authority、experience、semantic 和 cleanup 分类保留在详细诊断中，不作为使用者必须先
学习的术语。

## 10. 兼容迁移

迁移不能一次性删除旧命令。按以下顺序实施：

1. 冻结当前覆盖基线，先登记 J13 并补 spec ↔ manifest 双向 gate；
2. 扩展 manifest capability graph，但保持现有 Journey spec 不动；
3. 让新 planner 能生成与现有 `affected/area/journey/case` 相同或更大的 Journey 集，并做 golden 对比；
4. 增加 run receipt、resource registry 和幂等 cleanup；
5. 实现 `check`，旧 `contract affected/regression` 暂时翻译到同一 plan；
6. 实现 `review/status/cleanup`，先选择 J13 做线上留场验收的纵向切片；
7. 实现 `release`，迁入当前 Full 与 real-agent 发布门；
8. 更新 CI、agent interface gate、README、runbook 和 handoff 引用；
9. 一段兼容期后，旧命令打印迁移提示但继续工作；
10. 只有所有调用方迁移、覆盖矩阵相等、Contract 与 Full 回归均通过后，才从默认帮助中移除旧语法。

旧语义对应关系：

| 旧命令 | 新动作 |
|---|---|
| `contract affected` | `check` |
| `contract regression` | `check --all` |
| `contract area/journey/case` | 维护者精确选择；普通用户使用 `check --feature` |
| `full regression` | `release` |
| Full + retain intent | `review` |
| `cleanup-retained.mjs` | `cleanup <run-id>` |

## 11. 分阶段验收标准

### 阶段 A：覆盖冻结与 planner

- J01–J13 全部进入机器 catalog；
- C001–C121 中当前已实现的 Case 一项不丢；
- architecture gate 能发现 orphan spec；
- `check --plan` 对典型模块改动输出可解释的最小 Journey 集；
- unknown product path 不会假绿。

### 阶段 B：日常 `check`

- 默认只运行受影响 Journey 与最小安全基线；
- 与旧 `contract affected` 的覆盖相等或更强；
- `--all` 与旧 contract regression 的覆盖相等；
- 自动清理、失败证据和无真实费用边界保持成立。

### 阶段 C：线上 `review`

- J13 使用真实线上 Task/Attempt/Session 上下文，不再使用硬编码 synthetic target；
- PC 与手机深链进入同一 Resident 控制逻辑；
- 自动结束后线上数据仍可见、可继续对话；
- `status` 显示 awaiting review 和体验链接；
- 未执行 `cleanup` 时没有后台超时自动删除；
- `cleanup` 仅归档这一轮 exact refs，证据仍保留。

### 阶段 D：`release` 与退役旧接口

- 当前 J03/J08/J10/J11/J12 的 deployed/real-agent 发布证据全部保留；
- 高成本测试只按 catalog 风险运行；
- 所有现有 CI 和 verification gate 迁入新动作；
- 旧新命令的 Journey/Case 覆盖对比为零缺失；
- canonical E2E design 和 Founder runbook 更新为产品接口。

## 12. 非目标

- 不把 E2E 做成新的 OC 业务控制平面；
- 不在本次重构中修改 Kanboard、Prefect、Omnigent、Hermes 上游源码；
- 不为每个对外动作复制一套 spec；
- 不以视觉截图数量、源码行覆盖率或测试数量替代业务义务覆盖；
- 不保证所有功能一开始都具备安全的线上 `review`，但缺口必须明确阻断且进入 catalog；
- 不让 `review` 自动部署生产版本；部署和验收是相邻但独立的责任，receipt 必须记录它实际验证的 deployment revision。

## 13. 需要 Founder 确认的产品决策

本文建议直接采用以下默认值：

1. `check` 无参数就是“检查本次改动”，不是全量；
2. `review` 无参数也是“验收本次改动”，并永久保留到明确 cleanup；
3. `release` 自动清理，`review` 永不自动清理；
4. 普通用户按 capability 操作，不按 Journey/Case 操作；
5. 旧 `contract/full` 只保留为迁移期和维护者内部语义；
6. 第一个纵向落地切片是 conversation-control，也就是现有 J13 加真实线上执行现场与手机/PC 深链；
7. E2E 不负责部署，只验证明确记录 revision 的已部署候选环境。

若这些默认值成立，实现可以按第 10、11 节直接推进，不需要新增模块或目录。
