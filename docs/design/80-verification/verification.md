---
doc: design
title: "验证策略与证据边界"
status: current
summary: "验证依次覆盖模块规则、应用编译、HTTP/MCP、生成物、用户旅程和发布安装；每种结果只证明其实际执行的合同。"
canon: verification
last_reconciled: "2026-11-12"
owns: [architecture-gates]
acceptance_questions:
  - "纯业务规则、接口合同、界面合同和真人闭环分别证明什么？"
  - "Runtime 与 Architecture 的生成物怎样检查漂移？"
  - "Task 租约控制与 Agent 实际执行分别由哪些证据支持？"
  - "当前文档怎样区分实现、打包、可用和门禁？"
  - "没有凭据或真实 Agent 时，哪些结果不能宣称通过？"
---

# 验证策略与证据边界

术语索引：[Application](../glossary.md#application)、[Contexture](../glossary.md#contexture)、
[Domain](../glossary.md#domain)、[Hand](../glossary.md#hand)、[Role](../glossary.md#role)、
[Task Lease](../glossary.md#task-lease)、[authority](../glossary.md#authority)。

## 分层而非互相替代

| 层 | 主要证明 | 不能推出 |
|---|---|---|
| Domain / Application selftest | 状态机、权限、幂等、数据与失败语义 | 产品已经打包、页面可完成操作 |
| 模块与源码边界门 | owner API、依赖方向、源锁与产品源码集合 | 外部服务可达或用户配置正确 |
| Contexture 编译、HTTP/MCP 合同 | 声明可编译，真实入口正确认证、披露和调用 | 模型理解任务或 Agent 完成真实工作 |
| 生成物漂移门 | 能力账本、双 MCP 图谱、客户端分发与运行声明匹配声明源 | 任意已部署实例与当前 checkout 相同 |
| UI contract / Handbook 构建 | 页面合同、错误呈现、手册集合和帮助链接 | 后端真实业务终态 |
| 系统 Journey | 可见入口到请求、业务终态与刷新后持久性 | 未选中旅程或未运行平台的质量 |
| 发布、安装与真实 Agent 验收 | 对指定产物、机器、账户和外部 Agent 的实际闭环 | 所有发行版、所有机器均已验证 |

`tools/verification/agent_interface_gate.py` 组合 offline、install、live、hand、release 档位。各档会执行实际
命令并生成脱敏 receipt；名称为 offline 的档位也含浏览器、应用依赖和构建前置，不意味着裸 Python 环境
即可运行。真实服务、安装与 Agent 档位必须显式提供现场，不能把缺少环境写成成功。

## 当前关键合同

- `tools/verification/check_oc_app_module_contracts.py` 与架构检查负责模块公共面和依赖方向。
- `tools/architecture/check_oc_app_contracts.py` 对照能力账本与应用声明，不在正文维护易漂移的 Tool 数量。
- `tools/architecture/generate_mcp_role_map.py --check` 对照 Runtime / Architecture 的编译图谱和生成设计页。
- `tools/distribution/compile_capability_manifest.py --check` 对照 Agent 分发能力 manifest。
- Work 租约测试覆盖排他领取、令牌、续约、等待问答、人的控制、完成证据、到期回收与连续过期阻塞。
  测试能证明 OC 合同，不能证明另一个进程已真正停止或模型已正确完成工作。
- 发布门以当前平台 workflow、产品源码 manifest、签名与候选产物测试为准，详见
  [交付设计](../50-delivery/delivery.md)。

用户视角闭环与证据模式见[系统 E2E](e2e.md)；四层维护和本地链接门见[文档合同](documentation.md)。
测试清单是验证义务，未执行、失败和环境阻塞必须分别记录，不能由一份绿色摘要覆盖。

代码锚点：`tools/verification/agent_interface_gate.py:1`、
`tools/architecture/check_oc_app_contracts.py:1`、`tools/architecture/generate_mcp_role_map.py:1`、
`tools/verification/check_oc_app_module_contracts.py:1`、`oc_app/tests/check_work_leases.py:1`、
`oc_app/tests/check_work_lease_composition.py:1`。
