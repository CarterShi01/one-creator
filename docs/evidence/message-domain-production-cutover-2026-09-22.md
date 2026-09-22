---
doc: evidence
title: "Message Domain 生产切换与 Provider 验收（2026-09-22）"
status: accepted
owner: operations
created: "2026-09-22"
summary: "Message authority 已从 FounderSignal 原子迁移；Human HTTP、Runtime MCP、Resident 主动聊天与 Session pull-only 边界均通过生产验收。"
related:
  - ../briefs/message-domain-terminal-architecture-design.md
  - ../briefs/message-domain-terminal-architecture-execution-plan.md
  - ../adr/0142-principal-message-domain-and-session-pull-only-processing.md
---

# Message Domain 生产切换证据

## 结论

2026-09-22，生产 Object DB 已从历史 `founder_signal` authority 原子切换到 `message`。13 条历史记录全部
迁移到显式收件人 `principal://carter`，旧表从当前 schema 删除。Cockpit Human HTTP 与 Runtime MCP 读取
同一 Application；Resident Hermes 只在用户主动发起 turn 后经相同 MCP 拉取 Message。真实 publish 不创建
Session、不向既有 transcript 插入消息，也不改变任何既有 Session 的 message count。

切换实现基线为 `45f9dd25`；上线期间发现并修复的部署问题分别落在 `ea4c6952`、`316fb928`。日常发布随后
收敛为显式 image 原子接口 `7e657766`，全量发布不再是 `apply` 默认行为。

## 备份与恢复

- 备份目录：`/home/claude-user/.local/share/one-creator-backups/message-cutover-20260922T080927Z`；
- backup id：`66d129b109b5460fb73ede57e94daac2`；
- manifest SHA-256：`28deaf16e9c00ed20c62cd276ba5ccf40cafbb1e0d4d3c37b4d39aea43db50e9`；
- 加密归档：`object-db-backup.tar.gpg`，SHA-256
  `ad57847873d826e73907300d9cb079f558ad819e46db72e9b9e16dfb7b67928a`；
- 恢复 key 独立保存于
  `/home/claude-user/.config/one-creator/recovery/message-cutover-20260922T080927Z.key`，权限 `0600`；
- 解密 round-trip tar SHA-256：
  `847099e2b16fbe424c34850f88551eec1a0c847b44bedc0722865a06700b1375`；
- 独立 restore rehearsal 通过。

该材料是本机加密恢复材料，不宣称已经复制到远端备份介质。

## 原子迁移

- 迁移输入：13 条历史 Message，13 条 evidence ref 确定性改写；
- 收件绑定：`principal://carter`，来自显式 `OC_MESSAGE_RECIPIENT_REF`，没有按 owner 排序猜测；
- migration registry：`message.v1` 已登记，23 个 SQL migration 全部 current；
- 输入 identity digest：
  `1f3f17bd6f87a5bfb2b9b893d66834a94389f9adaa2c1491d2470831fbde7c9d`；
- 切换后只存在 `message`、`message_disposition`、`message_command_receipt`；`founder_signal` 不存在；
- 迁移后最初 13 条的 recipient 均为 `principal://carter`。

验收另创建 3 条带 `production-cutover-*` source key 的受控 Message，用于验证真实 publish 与 Session 解耦；
三条均在测试结束时 acknowledge 为 `resolved`。最终生产存量为 16 条、16 个唯一
`(producer_id, source_event_key)`，其中 11 open、5 resolved；不存在重复 source key。

## 发布与故障闭环

第一次上线暴露 `oc-work-automation` 镜像缺少 Gateway 直接依赖 `httpx2`、`mcp`、`mcp-types`；修复后真实
import 与 Prefect deployments 均健康。第二次整栈发布因 BuildKit 中间层耗尽根盘，Hermes WebUI 报
`No space left on device`；只清理可再生成的 dangling image/BuildKit cache 后恢复，没有删除 volume。

部署器因此增加跨 project build 去重、容器启动前 cache 回收与 6 GiB pre-up 容量门。修复后的显式全量
收敛在 `316fb928` 成功：本机回执 `ops/.state/deployment-receipt.json` 创建于
`2026-09-22T09:27:34Z`，包含 132 条全绿 evidence。

随后发布接口改为 `apply --image IMAGE`；无 image 的 `apply` fail closed，只有显式 `--all` 才执行整栈替换。
生产以 `one-creator/lark-mcp:1` 做真实 image 级验收：仅 `oc-lark-mcp` 容器 ID 改变，其余 36 个运行容器
ID 不变；回执 `ops/.state/image-deployment-receipt.json` 创建于 `2026-09-22T09:50:01Z`，9 条 evidence
全绿。发布后整栈只读验证 45 个服务/探针通过。

## Human HTTP 与 Runtime MCP

Account ledger 中注册的 `OC_COCKPIT_TOKEN` 优先于环境迁移 fallback，真实有效 principal 为 `carter`。
生产 Human HTTP `GET /v1/messages` 返回 `oc.message-page/1`，能读取全部 13 条迁移消息且收件人均为
`principal://carter`；跨 principal 隔离仍由 Message Application 执行。

同一 credential 经公开 Streamable HTTP MCP 完成：

1. `contexture_open(ref="message")`，得到五个 Message operation；
2. `contexture_invoke_read_only(ref="message/list-messages")`；
3. `contexture_invoke_read_only(ref="message/get-message")`。

list 与 get 返回同一 canonical `message://...` 和同一 recipient。该 black-box 客户端没有导入 Message
Repository，证明非 Hermes 客户端使用的是公开 Runtime MCP，而不是 Resident 专用路径。

## Session pull-only 与主动聊天

真实 Producer HTTP 创建 Message 前后各读取一次 Hermes 原生 Session inventory，并等待 3 秒观察：

- Cockpit Session 数量：25 → 25；
- Session ID 集合：完全不变；
- 25 个 Session 的 `message_count`：逐项完全不变；
- 新 Session：0；既有 transcript 追加：0。

随后由 Human HTTP 主动发起 Resident turn：

- run：`run_0e64126271d54aa48ad6d5ccb6cd097c`，状态 `completed`；
- session：`oc_cockpit_a23d3290802141c3b6a8c07962ad447f`；
- transcript 工具顺序：`contexture_discover` → `contexture_open(message)` →
  `contexture_invoke_read_only(message/list-messages)`；
- Agent 分别读取 open 与 resolved，回答 16 total、11 open、5 resolved；没有调用写工具。

这两段实测共同确认保留的差异：异步 Message 不会强行进入闲置 Session；用户在当前 Session 开始聊天后，
Agent 才主动通过 MCP 拉取并处理 Message。

## Gate 与观察窗口

- 11/11 system E2E、Message Domain/HTTP/MCP/migration/producer checks 和完整 offline gate 已通过；离线回执：
  `.oc/verification/20260922T074953Z-offline/receipt.json`；
- storage selftests、生成物一致性、部署 plan selftest、Hermes runtime ownership 均通过；
- 修复后生产全量发布、image 级发布和两次 `oc.py verify` 均通过；
- 最终复核曾记录 cointent 外部 binding 用时 `8.007s`、刚好越过统一 `8s` HTTP/MCP 探针门；连续三次
  独立握手均在 `0.30–0.70s` 成功。Ops 随后支持 manifest 级 `timeout_seconds`，只为该远端 binding
  声明 `15s`，其他本地探针默认值不变；修复后的 45 项验证再次通过；
- 从全量回执 `2026-09-22T09:27:34Z` 到最终复核 `2026-09-22T10:00:23Z`，观察超过 32 分钟；
- 观察期内 Message source key 唯一、principal 隔离正常、MCP/HTTP 同源、Provider Session 无异步注入，
  未出现重复、丢失或新的不健康服务。

`ops/tests/selftest_remote_git.py` 未在系统 Python 下执行，因为该独立 SSH fixture 的可选 `asyncssh` 依赖未安装；
它不覆盖 Message、部署选择或本次恢复材料。其余 `ops/tests/selftest_*.py` 在该测试之前全部通过，后续
source manager/startup catalog 也单独通过。
