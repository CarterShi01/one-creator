# Cockpit Next 系统 E2E

E2E 只有一个真人入口：Playwright 像用户一样操作 Cockpit Next，业务请求真实经过 Panel 和 OC App。

```bash
bash e2e/run.sh contract
bash e2e/run.sh full
```

`contract` 会先构建并提供生产版 Cockpit Next，再启动完全隔离的本机 stack，使用临时 Storage/Account 数据、
真实 Prefect Server/Worker、真实 Information Delivery Worker 和 wire-level 外部 Provider，不读取仓库 `.env`，
不调用真实模型。自动 Task、Resident 与 Information Officer 的确定性外部角色仍通过运行时 Hand 凭据调用认证
MCP/Contexture publication，不直写 OC 存储。`full` 复用同一套 Persona Journey/Case/Checkpoint
语义，连接显式指定的真实部署。contract 只作为快速协议预检；凡是 Agent/Hand 语义、模型输出或跨机路由，
必须由 `evidence: real-agent` 的 Full Journey 裁决，不能用确定性角色或 mock 宣称通过。

默认 contract E2E 在结束时删除隔离 fixture。需要把数据留给 Founder 人工 review 时，显式设置
`OC_E2E_RETAIN_FIXTURE=1`；服务会停止但 fixture 会保留，并在
`output/playwright/system/retained-fixture.json` 写入受限路径记录。确认 review 完成后，执行
`node e2e/system/cleanup-retained.mjs` 清理；该命令只接受 `/tmp/oc-system-e2e-*` 的记录路径。

```bash
OC_E2E_COCKPIT_ORIGIN=https://candidate.example \
OC_E2E_SESSION_TOKEN='<short-lived, from secret store>' \
OC_E2E_PROJECT='<dedicated test project>' \
bash e2e/run.sh full
```

若不使用短期 Session，可以改用 `OC_E2E_USER` + `OC_E2E_PASSWORD`。J11/J12 还要求仅在进程环境注入：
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

`full` 只收集 manifest 中已经证明能生成唯一测试数据并完成清理的 Journey；当前为 J03、J08、J10、J11、J12。
显式选择不具备 `full` 资格的 Journey 会在启动浏览器前失败，不会静默 skip 或产生 0-test 假绿。

不要把真实值写进 shell history、仓库文件或 CI artifact。成功与失败证据都写到 gitignored 的
`output/playwright/system/`。

目录责任：

- `system/`：隔离 stack、最小 seed 和外部 Provider wire；
- `cockpit/web-next/e2e-system/`：唯一系统 Persona Journey；
- `cockpit/web-next/ui-contract/`：快速浏览器 mock、布局与 a11y，不称作 E2E；
- `tools/verification/provider_journeys/`：迁移期 Provider 验证素材，不再是公开 E2E 命令；
- `tools/verification/deployment_contract/`：部署态 MCP 能力/边界检查，不称作 E2E；
- `coverage-manifest.json`：Cockpit Next 的 Journey、Case、风险与增量回归路径。
- `migration-manifest.json`：旧测试不变量到 J01–J10 的退役账本。

详细定义、断言和退役门见
[`docs/design/80-verification/e2e.md`](../docs/design/80-verification/e2e.md)。
