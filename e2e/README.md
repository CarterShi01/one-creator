# Cockpit Next 系统 E2E

E2E 只有一个真人入口：Playwright 像用户一样操作 Cockpit Next，业务请求真实经过 Panel 和 OC App。

```bash
# 日常：只验证当前改动影响的功能
bash e2e/run.sh check

# 候选发布、线上人工验收、查看和清理验收现场
bash e2e/run.sh release
bash e2e/run.sh review
bash e2e/run.sh status
bash e2e/run.sh cleanup <run-id>
```

E2E 是意图式测试产品：`check` 默认从 Git 改动选择最小完整用户旅程并自动清理隔离数据；`release` 验证
已绑定的候选环境并自动清理；`review` 在线上准备真实体验数据，直到 Founder 显式执行 `cleanup <run-id>`。
`check --all` 是显式全量隔离回归，`check --feature <feature>` 可主动验证一个用户功能，`--plan` 只展示选择理由。

内部 isolated phase 会先构建并提供生产版 Cockpit Next，再启动完全隔离的本机 stack，使用临时 Storage/Account 数据、
真实 Prefect Server/Worker、真实 Information Delivery Worker 和 wire-level 外部 Provider，不读取仓库 `.env`，
不调用真实模型。自动 Task、Resident 与 Information Officer 的确定性外部角色仍通过运行时 Hand 凭据调用认证
MCP/Contexture publication，不直写 OC 存储。内部 live phase 复用同一套 Persona Journey/Case/Checkpoint
语义，连接显式指定的真实部署。isolated 只作为快速协议预检；凡是 Agent/Hand 语义、模型输出或跨机路由，
必须由 `evidence: real-agent` 的 Full Journey 裁决，不能用确定性角色或 mock 宣称通过。

isolated 不访问 WorkOS 网络，也不恢复本地密码。runner 使用 Account 的正式签名器签发一个只能被本次临时
Storage 和合成 secret 验证的短期 Owner Session，从“WorkOS 已完成、Account 已签发会话”的边界开始测试；
会话仍逐请求经过 Account 状态、session epoch 和 Authorization 校验。真实 WorkOS 登录只由 Full/Review 裁决。

默认 isolated E2E 在结束时删除 fixture。`OC_E2E_RETAIN_FIXTURE=1` 与
`node e2e/system/cleanup-retained.mjs` 仅是维护者诊断工具：它保留本地文件但服务仍会停止，不能替代线上
`review` 的人工验收生命周期。

```bash
# 默认验收入口是 https://oc.enjoyapier.cloud；候选环境才覆盖此变量
OC_E2E_COCKPIT_ORIGIN=https://candidate.example \
OC_E2E_SESSION_TOKEN='<short-lived, from secret store>' \
OC_E2E_PROJECT='<dedicated test project>' \
bash e2e/run.sh review
```

这些是验收环境的一次性维护绑定，不是日常命令参数。`release` 和 `review` 必须使用将亲自体验结果的同一
Founder browser Session；runner 会请求 `/api/me` 并拒绝非 `founder` principal。系统 E2E 不接受账号密码或
本地登录回退；`OC_E2E_SESSION_TOKEN` 必须来自已经完成 WorkOS 登录的短期 Account Session。J11/J12 还要求仅在进程环境注入：
`OC_E2E_{CORE,BEIJING,SINGAPORE}_HOST_ID`、对应 `*_WORKSPACE`、`OC_E2E_{CODEX,PI}_AGENT_ID`，以及
`OC_E2E_{BEIJING,SINGAPORE}_{PROJECT,RUNNER}`。这些值用于先核对真实拓扑，再从可见页面启动核心 Codex、
北京 Pi、新加坡 Pi Session 和两条真实自动 Task；任一落点不符、模型回执不符或 token 为零都会失败。
核心 Codex 默认在 Studio 可见配置中选择已经验证可用的 `GPT-5.6-Sol`；模型目录显示名变化时可通过
`OC_E2E_CODEX_MODEL_LABEL` 显式指定，禁止让 Full 静默继承一台机器上偶然保存的模型偏好。

默认桌面浏览器为 Chromium；可用 `OC_E2E_BROWSER=firefox` 运行同一套 Journey 做跨浏览器或运行机
隔离验证。浏览器切换只改变真实 UI 驱动器，不改变 Case、后端、Agent、Machine、模型与 token 证据，
也不允许把一种浏览器的失败记为另一种浏览器的通过。
远端 runner 可通过 `OC_E2E_BROWSER_EXECUTABLE` 指向镜像内的系统浏览器；标准北京执行镜像由
`e2e/remote-runner.Dockerfile` 构建，镜像固定 Node、Chromium、中文字体与 Playwright FFmpeg，避免把浏览器下载、
录像能力和宿主机包版本混入每次回归。源码只从已提交 revision 打包，不能把工作树中的 `.env`、token 或 ignored
artifact 复制过去：

```bash
bash e2e/pack-remote-source.sh HEAD \
  | ssh <runner-host> 'tar -xf - -C <clean-runner-source-directory>'
```

`npm run report:bundle` 是 Cockpit Next 生产构建门：总 gzip、最大 JS 和最大 CSS 分别受
`cockpit/web-next/bundle-budget.json` 约束。预算保护页面体验，但不替代 Full 的真人功能闭环。

live phase 只收集 manifest 中具备真实部署资格的 Journey；当前包括 J03、J08、J10、J11、J12。
`review` 对没有 live-qualified Journey 的功能会在创建任何线上数据前失败，不会静默 skip 或产生 0-test 假绿。

不要把真实值写进 shell history、仓库文件或 CI artifact。成功与失败证据都写到 gitignored 的
`output/playwright/system/`。

目录责任：

- `system/`：隔离 stack、最小 seed 和外部 Provider wire；
- `cockpit/web-next/e2e-system/`：唯一系统 Persona Journey；
- `cockpit/web-next/ui-contract/`：快速浏览器 mock、布局与 a11y，不称作 E2E；
- `tools/verification/provider_journeys/`：迁移期 Provider 验证素材，不再是公开 E2E 命令；
- `tools/verification/deployment_contract/`：部署态 MCP 能力/边界检查，不称作 E2E；
- `coverage-manifest.json`：用户 capability、Journey、Case、风险与变更影响路径。
- `migration-manifest.json`：旧测试不变量到 J01–J10 的退役账本。

## 原生 UI 独立迁出与离线清单验收

J05/J13 已标记 `retired-native` / `moved-independent`，不再是产品可执行 Journey。
原始路径分别记在 coverage 的 `original_spec`，真实归档为
`hermes/ui/legacy/tests/resident-control-loop.spec.ts.txt` 与
`hermes/ui/legacy/tests/conversation-context-control.spec.ts.txt`。
归档仅供溯源，不能作为 browser、native 或模型测试通过证据。

两条 Journey 的 C040–C043、C120–C121 全部保留在 `retired_journeys`；
计划会输出可执行数与含退役义务的总数，不能用移除旧 spec 抬高通过率。
J02/J14 的公共 Provider 观察面不是原生会话、流式事件或对话控制的等价替代。
通用 Task/HITL、知识审批、Team 审批与跨机执行继续由 J03/J04/J06/J07/J11/J12 等负责。
`resident-assistant` / `conversation-control` 保留旧 feature ID 兼容调用方，
但仅选择其当前通用产品旅程，并显式列出相关原生退役义务。

离线入口：`node cockpit/web-next/scripts/check-system-e2e.mjs` 检查可执行 spec，
`node e2e/validate-inventory.mjs` 校验归档路径与退役账目，
`node --test e2e/inventory.test.mjs` 验证防误选和负向合同。
`bash e2e/run.sh check --all --plan` 只展示计划；Playwright 的 `test --list`
只收集测试，均不是测试执行通过。不得为清单收口改写 backend coverage fixtures。

详细定义、断言和退役门见
[`docs/design/80-verification/e2e.md`](../docs/design/80-verification/e2e.md)。
按创始人递进顺序逐项验收、识别当前产品与旧材料漂移时，使用
[`docs/runbooks/cockpit-next-system-e2e-review.md`](../docs/runbooks/cockpit-next-system-e2e-review.md)。
