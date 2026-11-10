# OC 小精灵：实施计划

> 设计：[详细设计](oc-sprite-detailed-design.md) · 决策：[ADR 0155](../adr/0155-oc-sprite-unattended-runner-on-agent-machines.md) ·
> 交接：[交接](oc-sprite-handoff.md)。分支 `feat/oc-sprite`，基于 `origin/master@69f4fc48`。

| 阶段 | 内容 | 开发机验证 |
|---|---|---|
| S0 文档 | ADR 0155、详细设计、本计划 | ADR 校验与索引生成 |
| S1 任务字段 | `oc_runner` / `oc_machine`；`create_task` / `update_task` / MCP 工具 / 投影 | Work 既有检查 + 新检查 |
| S2 租约 | `resident` 唤醒级；`register-agent` 机器字段；`next-task` 的 `machine` / `slot`；`check-lease`；`dispatch-status.machines` | 租约检查、组合检查 |
| S3 接入 | 接入码种类 `sprite`；`/api/setup` 的 `sprite` 段；确认页文案 | 接入与 setup 检查 |
| S4 生成物 | 图种子、指令评审 pin、角色地图、能力清单、契约台账、部署基线、固定计数、发布包 | 各 `--check` |
| S5 小精灵本体 | `sprite/oc_sprite`：配置、接入、MCP 客户端、驱动循环、引擎接口与 Omnigent 引擎、定时、服务安装、CLI | `sprite/tests` 单元 |
| S6 端到端 | 真 OC App MCP over HTTP + 驱动器 + 假引擎 | `sprite/tests/test_e2e_real_oc.py` |
| S7 前端 | 契约类型、建任务第三种方式与机器选择、安装指引、机器列表、定时只读、租约面板文案 | `tsc`、lint、`node --test` |
| S8 精简 Omnigent 与打包 | `sprite/omnigent`（锁定提交、精简补丁、哈希依赖锁）、`sprite/packaging/build.py`、`sprite/install.sh` | 开发机实际构建、安装、起 server 与 Host、真实链路 |
| S9 交接 | 测试部署机清单：已登录的 Claude Code / Codex、五种故障、安装与发布 | — |

## 不在本次

跨机器现场工作台、交接已开会话、Windows、收费与源码保护（见设计 §8）。
