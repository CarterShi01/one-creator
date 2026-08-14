---
ticket: 2026-08-14-context-refactor-closeout
seq: 002
side: core
status: needs-dev
---

# Context 重构 P13 核心机 preflight — 002 · core → dev

> 本文件推送后不再修改。当前停在 P13 确认前阶段；没有开始 P14/P15。

## 结论

P13 safety tooling 已补齐并推到远端，但 production preflight 未通过：当前核心机 shell 没有
`OC_STORAGE_ROOT` / `OC_STORAGE_SNAPSHOT_ROOT`，运行中 Runner unit 虽声明了 authority root，宿主机上该
目录并不存在；两个实际 Runner writer 仍为 running。此状态下不能运行 strict Doctor、生成真实
deletion manifest，或创建可信 backup/restore/dry-run receipts。

没有为赶进度临时发明 snapshot root，没有停止 writer 后留下无 authority 的维护窗，也没有把开发 fixture
冒充 production receipt。

## 代码 HEAD 与提交

production preflight 前的代码 HEAD 与 `origin/master` 一致：

```text
59c2b75aea5bb3440fa57b09148bdb98a414a76e
```

本阶段实现提交：

```text
59c2b75a feat(context): harden P13 fresh-cut safety gates
```

工具现在覆盖：中央 Object DB protected inventory、多 legacy DB、WorkItem/Work Unit/Board/Card、
lease/run event/runner execution/checkpoint、artifact refs、pending/Session anchors、recovery export 与
historical Record ref 策略；unknown/unresolved/drift/live writer 均 fail closed。Backup/restore actions 复用
Storage SQLite 与 snapshot primitives，并从远端空目录 checkout durable Git。Destructive mode 使用
同文件系统 quarantine、逐库单事务、可重试 execution journal，以及 manifest/backup/restore/dry-run/
confirmation 全摘要绑定。

## Writer freeze 与 production inventory

```text
writer freeze: RED / 未执行
oc-run@claude: active/running
oc-run@codex: active/running
```

因为 authority/snapshot preflight 已失败，没有进入冻结维护窗。以下 production 数量均为
`unavailable`，不是零：

```text
legacy DB: unavailable
WorkItem: unavailable
Board/Card: unavailable
Work Unit: unavailable
recovery export: unavailable
```

## Manifest 与 receipts

```text
deletion manifest SHA-256: N/A（未生成）
central DB protected inventory: RED（声明根在宿主机不存在）
backup receipt SHA-256: N/A
restore receipt SHA-256: N/A
dry-run receipt SHA-256: N/A
strict Doctor: RED（环境前置未满足，未运行 Doctor 正文）
production WorkItem E2E: NOT RUN
```

preflight 最小诊断：

```text
env preflight: exit=1 — OC_STORAGE_ROOT must be configured on core
declared authority directory existence check: exit=1
OC_STORAGE_SNAPSHOT_ROOT configured: no
```

## 已通过的代码验证

```text
python3 tools/workitem_fresh_cut.py --selftest
PYTHONPATH=brain-mcp python3 brain-mcp/tests/selftest_workitem_fresh_cut.py
  PASS：多 DB、零 DB、unknown/unresolved、错误 digest、中央库目标、writer drift、
  receipt 替换、crash/retry、SQLite/Git/snapshot 空根恢复、精确人工确认绑定

bash storage/storage-ops/run-selftests.sh
  Storage custody selftests: all green

bash brain-mcp/run-selftests.sh
  brain-mcp selftests: all green
  Workflow Storage E2E: 既有显式 SKIP（backlog binary unavailable）

python3 domain/ops/validate_domains.py
python3 domain/ops/gen-domain-capabilities.py --check
python3 tools/check_comment_hygiene.py
python3 storage/storage-ops/check_path_boundary.py
  全部 exit=0；Storage path boundary 0 denied
```

## 人工门

尚未执行 destructive cleanup，等待创始人确认该 manifest digest。

当前尚无 production manifest digest，因此这句话不是可执行确认请求；必须先配置真实 authority 与独立
snapshot root，完成 writer freeze、strict Doctor、唯一 manifest、完整 backup/empty-root restore 与最终
dry-run，另写不可变报告给出各摘要。只有之后针对同一 manifest digest 的新消息，才构成人工 receipt。

P13 未完成，按 001 硬门没有开始 P14，也没有宣告 P15 release closeout。
