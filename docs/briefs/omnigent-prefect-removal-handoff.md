# Omnigent 与 Prefect 删除：交接

> 状态：删除已进入 master；部署测试机已完成锁文件核对、核心门禁、双 Agent 租约实验和真实浏览器租约控制旅程。
> 删除前的代码在 tag `pre-omnigent-prefect-removal-2026-11-10`（= master `f6764020`）。决策见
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

## 部署测试机接棒回执

1. `uv lock --check` 已通过；重新生成的 `core.lock` 与提交版本依赖图及哈希一致，仅注释和绝对路径不同。
2. 两个独立 Agent 已完成三步依赖链的交替领取，并覆盖同一 Task 抢占失败、停止、关会话释放、等人回答恢复、
   另一会话接手；验证脚本是 `oc_app/tests/check_work_leases.py`。
3. 新增 J16 真实浏览器旅程：Founder 看见持有者和问题，回答后依次改方向、暂停、继续、停止，并从 Work authority
   验证 Task 进入 blocked。该旅程不使用浏览器 API 拦截。
4. `work.scheduling` 已从官方目录下架，目录 schema 已升版；官网的定时工作承诺也已删除。
5. 本地部署门禁、产品 staging、受保护包运行入口与核心测试已通过；运行时预期进程收敛为本地一个 `oc-app`，
   私有云增加一个 `edge`。

## 仍需部署验收

1. 用最新受保护包升级核心机，确认旧 Prefect、Omnigent 和 Workbench 进程消失，只剩 `oc-app` 与 `edge`，并保留旧版本回滚。
2. 下线核心机残留的 `studio.enjoyapier.cloud` / `carter-studio.enjoyapier.cloud` Workbench 入口、反向隧道与证书配置。
3. Windows 真机完成安装、首次启动、退出与 facade 验收；macOS arm64 真机仍需补签名、公证和启动验收。
