# OC 自动驾驶：实施计划

> 设计：[详细设计](oc-autopilot-detailed-design.md) · 决策：[ADR 0155](../adr/0155-oc-autopilot-on-agent-machines.md) ·
> 交接：[交接](oc-autopilot-handoff.md)。分支 `feat/oc-sprite`（早期产品名，未推送），基于 `origin/master@69f4fc48`。

| 阶段 | 内容 | 开发机验证 |
|---|---|---|
| S0 文档 | ADR 0155、详细设计、本计划、交接 | ADR 校验与索引 |
| S1 任务字段 | `unattended` / `machine` / `agent`；投影、写入、MCP 工具 | Work 检查 + `check_work_autopilot` |
| S2 租约 | `resident`；`register-agent` 机器字段；`next-task` 机器、槽位与 Agent 过滤；`check-lease`；机器视图；`forget_machine` | 租约与组合检查 |
| S3 账户与接入 | 一次性安装码与注册；接入码种类 `autopilot`；`/api/setup` 的 `autopilot` 段；公开入口 | `check_account_http_session`（真 OC App） |
| S4 生成物 | 图种子、指令评审 fixture 与计数、角色地图、能力清单、契约台账、部署基线、发布包 | 各 `--check` |
| S5 执行器 | `autopilot/oc_autopilot`：接入（安装码 + 接入码）、租约客户端、驱动循环、Omnigent 引擎（全部 Agent、各家放权、Host 报告可用性）、定时、服务、命令行 | 单元 23 项 |
| S6 端到端 | 真 OC MCP + 驱动器 + 假会话 | `test_e2e_real_oc.py` |
| S7 前端 | Agent → 自动驾驶页；新建任务第三种方式；契约；迁移清单 | `tsc`、lint、`node --test`、迁移校验 |
| S8 精简 Omnigent 与打包 | 锁定提交、补丁、哈希依赖锁、构建、安装脚本 | 实际构建、安装、起 server 与 Host、Agent 可用性门控 |
| S9 交接 | 测试机：登录后的各 Agent 跑完任务、五种故障、安装码安装、发布 | — |

## 不在本次

跨机器现场工作台、交接已开会话、Windows、收费与源码保护、自动升级（见设计 §8）。
