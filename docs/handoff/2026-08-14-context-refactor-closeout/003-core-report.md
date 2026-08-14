---
ticket: 2026-08-14-context-refactor-closeout
seq: 003
side: core
status: needs-dev
---

# Context 重构 P13 生产确认门 — 003 · core → dev

> 本文件推送后不再修改。P13 确认前阶段已完成；尚未执行 destructive cleanup，也没有开始 P14/P15。

## 结论

核心机的真实 Storage v2 authority、中央 Object DB、离机 durable Git、Desk/Provider snapshot、独立
Provider secret 恢复通道与严格 Doctor 均已接线。Writer 已冻结，最终 manifest 对 3 个旧 principal DB 中
的 188 个测试 WorkItem、188 个 Work Unit、188 个 recovery export 完成逐项解释，
`unknown=0 / unresolved=0 / drift=0`。SQLite、Git、snapshot 和 Provider secret 均完成空根恢复对账。

当前唯一可确认 manifest SHA-256：

```text
00275c12fbd473971767bf607dee2384e3d8ba0c50fe10283206143464fad659
```

前两份 preflight manifest 分别因旧 namespace 未显式绑定、Git 不表达空目录而在 freeze/restore 门前或门中
失败，已保留为 `rejected` / `restore-failed` 证据；它们及其 receipt 均已 supersede，不能用于确认。

## 代码与部署基线

```text
3aae046c51fbee57e93623cab660d43a925419ce
fix(context): reconcile production fresh-cut evidence
```

该提交只给 P13 管理工具增加：精确 legacy Board → Work Unit 清理期关系、显式容器 authority alias、
manifest 内空目录 shape 与恢复重建，以及 checkout 后移除带凭据 remote。它不进入业务 reader，不形成
compatibility fallback。提交已推送 `origin/master`。

中央 Object DB 以 fresh 模式创建并激活：`user_version=1`、16 个业务/运行表、integrity green；
Area/Goal/Focus/Project 已与声明源做 count/hash 语义比对，WorkItem 表为 0。中央库只在 protected
inventory，未出现在 legacy DB 或 deletion target。

## Writer freeze 与 manifest inventory

```text
Docker writer/dispatcher stopped: 7
systemd user Runner stopped: 2
running writable Storage mounts: 0
writer service-state receipt: green
writer two-sample fingerprint: equal / green

legacy DB: 3
legacy WorkItem: 188
Board: 188
Card: 375
Work Unit: 188
recovery export: 188
deletion paths: 376
run events: 482
runner executions: 51
pending anchors: 4
historical Record refs retained: 74
unknown: 0
unresolved: 0
```

两个不响应 45 秒优雅停止的容器在第二次 5 秒停止中退出，runtime exit 为 137；停止命令成功且最终状态
为 exited。其余目标正常停止。AgentGateway 本身不持有 Storage 写挂载，所有可写 backend 均已停。

## 备份、恢复与 dry-run receipts

```text
writer service-state  58be712329c7b919906ebd7c92a0634dc5c8964a8509fb3667f62cc6b7a02cc6  green
writer freeze         6f430b0d64732c18e90538a596d51ea19b26a9cce8fb777e9119d3d00db66666  green
backup                 26173a02987d25ec2bd5ac60a608836b8cd55feca52d70e6dfe16da0c260892c  green
restore                64385e605befac2766f2b812371c4d6d08bd284498bd5ae722687de47cb88dae  green
dry-run                b28817066127133d3bb02a2d5f6055d1c6b9a98fbfd199b138e4abb299856306  green
strict Doctor          c196637b99cb66d91f6228874a22a4c082051cd13a5c175199dd7c7457fdd88a  green
Provider secret        574977e5d2768cda5144e6f03c85a7c8f3a9f1886e33049bfa39999ab10d112a  green
offsite mirror         6b8a430d464f5dbadedf83a1732d3083337b288bcec0bfea70d134c82ea45525  green
```

Backup 覆盖中央 DB + 3 个旧 DB 的一致性 SQLite backup、远端 HEAD 回读一致的 durable Git、1 个 Desk
snapshot 和 1 个停写 Provider snapshot。Provider 普通 snapshot 使用脱敏配置骨架并通过 secret scan；
真实 config 以 AES-256 密文与 passphrase 分置两台异机，恢复后 hash 与 live config 相同，本机不保留
passphrase/plaintext 副本。

空根恢复覆盖 4 个 SQLite 的 integrity/user_version/table-count/content digest、durable Git checkout 中
376 个 deletion target 的正文和 2,924 个 manifest-bound directory shape、Desk/Provider snapshot，以及
Provider secret config。恢复临时根和 superseded SQLite staging 已清理；正式备份可重复恢复。Snapshot
区域 656 个文件、15,218,595 bytes 已镜像到异机并做逐文件聚合 hash 对账。

## 验证矩阵

```text
python3 tools/workitem_fresh_cut.py --selftest                         PASS
PYTHONPATH=brain-mcp python3 brain-mcp/tests/selftest_workitem_fresh_cut.py
                                                                       PASS
bash storage/storage-ops/run-selftests.sh                               PASS / all green
bash brain-mcp/run-selftests.sh                                         PASS / all green
python3 domain/ops/validate_domains.py                                  PASS
python3 domain/ops/gen-domain-capabilities.py --check                   PASS
python3 tools/check_comment_hygiene.py                                  PASS
python3 storage/storage-ops/check_path_boundary.py                      PASS / 0 denied
python3 architecture/architecture-ops/validate_model.py                 PASS
strict Doctor --require-activation --require-backups                    PASS / 0 warning
```

WorkItem/Backlog/Runner 的 isolated E2E 与正反例随 Brain 全量测试通过；仅仓库既有 Workflow Storage E2E
因没有 backlog binary 明确 SKIP。生产新 WorkItem 写入 smoke 必须在 destructive cleanup 后、仅启动新
authority writer 时执行；现在执行会改变受保护中央库并使本 manifest 失效，因此没有伪造该结论。

## 人工确认门

尚未执行 destructive cleanup，等待创始人确认该 manifest digest。

后续不可变确认必须绑定本报告中的最终 manifest、backup、restore、dry-run 与 writer-freeze 摘要，并包含：

```text
CONFIRM DESTRUCTIVE CLEANUP 00275c12fbd473971767bf607dee2384e3d8ba0c50fe10283206143464fad659
```

本报告本身不是确认 receipt。收到该摘要的后续明确确认前，按 001 硬门不得执行删除，也不得开始 P14/P15。
