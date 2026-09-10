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
语义，连接显式指定的真实部署：

```bash
OC_E2E_COCKPIT_ORIGIN=https://candidate.example \
OC_E2E_USER='<from secret store>' \
OC_E2E_PASSWORD='<from secret store>' \
OC_E2E_PROJECT='<dedicated test project>' \
bash e2e/run.sh full
```

`full` 只收集 manifest 中已经证明能生成唯一测试数据并完成清理的 Journey；当前为 J03、J08、J10。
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
