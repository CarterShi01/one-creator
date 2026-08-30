# E2E 设计

## 验证模型

```text
Contract gates ── 免费、确定性、每次提交
       │
       ├── Capability / Boundary ── 部署态公开 wire 与权限负例
       │
       └── Golden full ── 真实 Provider、真实模型、真实费用、业务终态
```

旧 `cases/`、`journeys/`、`dry/live/llm` 与 model-mock runner 跟随
WorkItem / Work Execution / Cockpit Agent Relay 一起退役，不再保留兼容层。

## 三条发布旅程

| ID | 用户方式 | 必须证明的终态 |
|---|---|---|
| GJ01 | 手动 Agent 工作台 | 同一 Omnigent Agent 打开两个独立 Session；可切回续聊；都有真实 token/cost |
| GJ02 | Task Automation | Kanboard Task/DAG、Prefect Flow Run、Omnigent Session 引用闭合并完成 |
| GJ03 | Resident | Schedule 触发和外部事件入口使用当前 provider 合同并留下可核验证据 |

GJ01 是基础产品线；GJ02 是在它之上的自动化消费者。Cockpit 只导航到原生 Workbench，不代理
transcript、terminal、files 或 Session 生命周期。

## 不变量

1. 黑盒探针只走公开 HTTP/MCP/Provider API。
2. `contract` 永不产生模型费用；`full` 必须由操作者显式启动。
3. 回执只保存 ID、状态、token、费用和脱敏摘要，不保存密钥或完整 transcript。
4. Provider 资源使用唯一测试 label，并在 `finally` 中 archive/release。
5. 无 token、服务离线、费用字段缺失或业务终态未到达均不能在 full 模式中静默 skip。
