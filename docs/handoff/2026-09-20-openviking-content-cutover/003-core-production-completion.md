---
ticket: 2026-09-20-openviking-content-cutover
seq: "003"
side: core
status: complete
---

# OpenViking 正文与统一灾备生产切换 — 003 · core 完成报告

> 本文件记录核心机上的实际生产切换和切换后全量验收。密钥值、正文内容、私有配置和凭据路径均不进入报告。

## 结论

- 核心机生产迁移已完成；`master` 与 `origin/master` 对齐到 `22cee46c9eeec7432a0d8d95c9c353a6d9beba99`。
- Core、OpenViking、Windows bridges、AgentGateway、Team/Notebook/Information Hermes 和 Information connectors
  均已部署；最终 runtime verify 为 **51 services PASS**，没有 unhealthy 或 exited 容器。
- OpenViking 生产 authority 为 **406 entries / 238 files / 210632 bytes**，最终摘要为
  `2e6a66aa98387f1e59fa6528dc931ff53b457da51ec5661afab27131bf6c8135`。公开队列无错误，正文下载摘要匹配，
  scoped semantic search 精确命中。
- 全量 Storage、前端 release、固定镜像 live、全部 E2E 和 Agent interface offline gate 均在部署后重跑并通过。
- 当前密钥可用；按 Owner 决定，统一轮换留到后续独立窗口，不阻塞本次迁移完成。

## 生产切换与恢复证据

切换前材料保留在：

```text
/home/claude-user/.local/share/one-creator/backups/openviking-cutover-20260920T104110Z
```

统一灾备执行和核验：

```text
backup run:       d00312e591a84897a892ca4c9ed2283f
decrypted verify: 9e0b5cb1a253413db63fae58e867ae9b
isolated restore: 8178dfe7c31d4cfe99e0604029f9b6e3
```

Schedule authority 原目标为空且无 legacy ownership source，已按显式
`plan → apply → verify → activate` 流程初始化；切换前 SQLite 一致性备份在：

```text
/home/claude-user/.local/share/one-creator/backups/schedule-authority-cutover-20260920T1215Z
```

激活后部署钩子成功认领 3 个系统任务，owner 为 `system:cron`。旧退出容器 `oc-hermes-schedule` 已由
健康的 `oc-cron-hermes` 替代并删除。

Team、Notebook 和 Information 使用相互隔离、持久化的 Contexture/Hermes Home；四个 Team/Cron/Information/
Notebook 身份端点均拒绝匿名请求，认证后显示 OC App tool plane `ready`。RSS poller 的源码挂载只读、状态挂载可写；
当前 feed 清单明确为空，不伪造历史订阅。

## 本轮生产缺陷修复

- 补齐 telemetry、Information delivery、Architecture、Work automation 和 WebUI 的生产依赖与挂载闭包。
- WebUI v0.21 source volume 改为受管准备流程，并以 editable install 使用冻结源码。
- 部署变量展开器支持 Compose 的 `${VAR:?}`、`${VAR:-}`、`${VAR-}` 和 `${VAR?}` 语义。
- Information 获得独立最小权限 token、私有 Home、持久 RSS 状态和部署自测。
- Cron 部署钩子显式传入对象库路径；Schedule authority 依照 owner lifecycle 激活后再认领系统任务。
- Storage 边界门对新增自测夹具采用精确 AST 例外，没有放宽业务代码规则。
- OpenViking live hidden-metadata 用例在依赖异步索引的移动前等待队列清空，保留 unknown-outcome fail-closed。

## 部署后最终验收

| 验收 | 结果 |
| --- | --- |
| Runtime verify | **51 services PASS**；0 unhealthy，0 exited |
| OpenViking 生产探针 | 队列 0 errors；authority/readback/semantic exact hit PASS |
| Storage full | **108/108 PASS**，755.272s，0 skip，`changed=[]` |
| Panel | **27/27 PASS** |
| Web release | Node 8、core 14、UI contract **73/73**、a11y **56/56**、release-quality **4/4**；0 vulnerabilities；rollback PASS |
| OpenViking pinned-image live | **5/5 PASS**，454.633s；默认恢复 294 checks，换目标恢复 329 checks，0 errors |
| 全部 E2E（最终提交后） | **11/11 PASS**，run `e2e-20260920132122-7e8cf0de`，10.6m，resources=0 |
| Agent interface offline gate | **PASS**；receipt `.oc/verification/20260920T132122Z-offline/receipt.json` |

offline gate 还覆盖 domain `19×4`、293 Tools、150 REST、20 facts、18 module edges、26 vertical components、
17 runtime descriptors、19 owner-module checks、Contexture 68 roles/58 skills/293 tools、三类 release freshness、
Distribution、Project binding、source locks、deploy/startup selftests、generated runtime 和 repository hygiene。

## 收尾状态

- 只清除了可再生且未使用的 Docker build cache，共 1.871GB；未删除生产 volume、生产介质、回退镜像或备份。
- 根分区最终可用约 14GB。
- 本轮临时迁移脚本已删除；生产备份、灾备收据、Schedule 切换计划与备份保留。
- 后续唯一明确运维项是按 Owner 安排统一密钥轮换；轮换时需同步更新受影响的 scoped token/provider key 并重跑 runtime verify。
