# Omnigent 与 Prefect 删除：交接

> 状态：分支 `feat/remove-omnigent-prefect` 完成删除，未推送。删除前的代码在 tag
> `pre-omnigent-prefect-removal-2026-11-10`（= master `f6764020`）。决策见
> [ADR 0154](../adr/0154-agents-pull-work-under-a-lease-and-omnigent-exits.md)，需求映射见
> [删除设计](omnigent-prefect-removal-design.md)。

## 现在的样子

- **领任务是唯一路径。** Agent 经 MCP 的 `work/claim` 注册、领取、续约、提问、带证据提交；没有开关。
  人在 Cockpit 看租约、暂停派发、停止或改派。
- **唤醒走 Message。** 「有任务可领」「无人领取」「等待回答」「阻塞」「完成」五类 Message 经现有通知送达；
  心跳由 Agent 自己的定时任务完成。
- **自动化只记录。** OC 不运行、不触发、不修改任何自动化。Schedule 能力整体删除；Resident 只剩
  list/get 与 Agent 的 report 工具。知识同步只接受上传与手动触发。
- **接入只做 MCP。** `oc enroll --agent NAME` 只连 MCP，结果的 `next` 指向 `work/claim` 与
  `/api/setup#dispatch`。`oc agent`、`oc connect`、`oc omnigent`、`--managed` 已删除。
- **原生运行时只有 `oc-app`，私有云再加 `edge`。** 只占 443；桌面没有「启用执行」。

## 兼容与数据

- 旧实例照常启动：placement 1–3 版读入时丢弃工作台字段，只在改地址时写成 4 版；退役密钥留在密钥文件里但不再交给进程。
- `data/omnigent`、`data/prefect` 不再创建，也不删除。
- 数据库里的旧表（任务会话、尝试记录、自动化控制、Lane、Host 关联、Schedule 归属）保留，迁移账本只追加；
  `storage/core/oc-owned-resources.json` 把它们标为 retired。**删表需要创始人确认。**
- 旧客户端：`--mcp-only` 仍被接受；`provider_host_ref` 被忽略；`--managed` 明确报错且无副作用。

## 提交

| 提交 | 内容 |
|---|---|
| `c7bb16c2` | 租约默认开启，删除派发开关 |
| `eb697363` | 知识同步与 Team 校验不再读 Agent Session |
| `da780986` | OC App 删除 Omnigent/Prefect 执行面 |
| `d0795267` | Client、Desktop、`/api/setup` 不再安装或运行 Agent 运行时 |
| `2a1c4929` | 原生运行时只剩 `oc-app` 与 `edge`；锁文件按依赖边裁剪 |
| `632c0ef3` | 删除 `automation/` 与 hands 执行面；ops、storage、tools、e2e 跟进 |
| 后续提交 | 自动化只记录（Schedule 删除、Resident 只读加上报）、前端、文档 |

## 未完成

1. **测试部署机验证实验**：两个不同 Agent 完成三步任务，并覆盖抢同一任务、中途叫停、执行中关会话、
   等人回答后恢复、中途换会话接手五种情况。
2. **e2e 没有覆盖租约路径。** J04/J11/J12 已删，需要在 `frontend/web/e2e-system` 新写一条领任务旅程。
3. **锁文件未重新解析。** 本机没有 uv，`core.lock` 与 `uv.lock` 是按记录的依赖边裁掉 Prefect 闭包；
   下次有 uv 时运行 `uv pip compile`/`uv lock` 核对。
4. **官方计费目录仍有 `work.scheduling`**（`official/identity/src/home/catalog.ts`）。OC 已不做定时，
   这个付费能力需要产品决定改名或下架。
5. **核心机 `studio.enjoyapier.cloud`** 的 Workbench 站点、反向隧道与证书需要运维下线。
6. 环境原因未在本机跑通的检查：需要 Contexture 规格文件的图谱测试、需要 Codex CLI 的原生安装、
   需要 PowerShell 的 Windows facade 测试、需要预构建 Web 包的编译边界检查、需要 git 化 Contexture 的 staging 检查。
