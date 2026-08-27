---
doc: runbook
title: "Codex onboarding runbook —— 把 Codex 接成 OC Hand"
status: current
summary: "每个 OS account 一次 curl bootstrap；之后 Codex 内通过 OC App MCP Prompt 使用 OC，Client、credential、Project Binding 与 Runner 均由 Agent 管理。"
last_reconciled: "2026-08-27"
---

# Codex onboarding runbook

本 runbook 只处理 Codex 作为 OC Hand 的接入。Codex 自己的 OpenAI 登录凭据始终留在 Codex；OC
bootstrap 只为该 Hand 签发 OC credential，不读取或搬运 provider credential。

## 1. 一次性安装

前提：本机已安装并登录 Codex，可以访问官方 OC App 地址。每个 machine/OS account 只运行一次：

```bash
curl -fsSL https://<你的 OC App>/v1/bootstrap/oc | bash
```

bootstrap 在同一流程中完成 OC 登录、安装 OC Client、检测 Codex、安装 target adapter，并把 OC App
endpoint 与 Codex 专属 credential 写入 `~/.oc/client/` 私有状态。它不修改 shell profile，也不要求保存
`OC_TOKEN`、`OC_APP_BASE_URL` 或把仓库 clone 到本机。

完成后重开 Codex。到此为止，人不再使用本地 OC CLI。

## 2. 在 Codex 内验证

在 Codex 里运行：

```text
/oc status
```

Agent 应能通过已安装的 stdio bridge 连接 OC App，并发现 `/oc`、`/runner`、`/project`、`/adopt` 等 MCP
Prompts。bridge 自行读取 Client 私有 endpoint/credential；新的 shell 或 Agent 进程无需环境变量。

若检查失败，在 Codex 内运行 `/oc repair`。Agent 会决定是修复 adapter、升级 release，还是只在 Client
首次接入不完整时重新进入登录；不要让用户手工编辑 Codex MCP 配置、systemd、PATH 或 token。

## 3. 项目接入

进入实际项目目录并启动 Codex：

- 有历史工作需要补录：运行 `/adopt`。Agent 只扫描属于当前目录的 Session，先展示 Area/Goal/Project/
  Intent/WorkItem 对象级 diff，用户确认后才幂等写入并绑定目录；完整成功后才推进 checkpoint。
- 已有明确中央 Project：运行 `/project bind <slug>`。
- 已绑定但需要刷新：运行 `/project sync`。
- 新建但不需要历史接管：运行 `/project new <描述>`，确认中央声明后再绑定。

所有绑定路径共用 ticket → immutable manifest → Client applier → receipt。`.oc/project` 是身份锚；
`.oc/project.json` 是可重建缓存。两者都不应手工编辑。

## 4. Runner 与日常维护

Runner 是可选组件，不随基础 bootstrap 默认启用。安装、启停、查看日志或移除都在 Codex 内运行
`/runner`。Client/Hand 升级、修复和离开使用 `/oc`；这些 Prompt 可在真正修改本机状态前展示预演并请求
确认。本地 `oc` executable 继续作为 Agent/hook protocol primitive 存在，不构成第二套人工工作流。

## 5. 验收

- curl bootstrap 后，`/oc status` 不依赖后续 PATH、token 或 endpoint 注入；
- `/adopt` 和 `/project` 最终生成同合同的 Project Binding 文件与 receipt；
- 取消 adoption 不产生业务写、不推进 checkpoint；重试不重复创建对象；
- `/runner` 能在 Agent 内报告未安装/disabled/运行状态，不要求人操作 service；
- 完全离开 OC 时，在 Agent 内运行 `/oc leave`，先 review dry-run，再确认执行。
