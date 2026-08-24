---
doc: report
title: ADR 0119 Prefect mechanism map
status: done
owner: architect
workitem_ref: workitem://one-creator/wi_0119
report_kind: review
harvest: ["design: Runner and WorkExecution own Prefect semantics"]
---

# Prefect 对 Runner / WorkExecution 机制替代清单

> Gate-2 receipt：`uv run python runner/tests/integration/test_prefect_durable.py`。
> 测试使用 Prefect 3.8.3、单 server SQLite、deployment + `persist_result=True`，
> 在 `suspend_flow_run` 后终止 serve worker，再 resume 并重启 worker；最终 journal
> 严格为 `claim → acp_run → signal_done`，证明重启没有重放已完成副作用。

| 旧机制 | 现有实现 | Prefect 承载 | 验证 |
|---|---|---|---|
| run identity/state | `work_execution/run.py` + runner checkpoint | flow run UUID + state history | Gate-2 |
| claim 串行化 | `lease.py` SQLite immediate transaction | Prefect global concurrency limit；锁内重读 Task 后落 running | Gate-3/4 |
| fencing/alive | lease row + card run_id | flow run UUID、Card 标签/metadata 与非终态检查 | Gate-3 |
| checkpoint/result | `runner/execution.py` | persisted task/flow result | Gate-2 |
| crash resume | runner external handle | suspended deployment 重新调度 + task cache | Gate-2 |
| HITL authority | `pending.py` marker + mailbox | `suspend_flow_run(wait_for_input=...)` + flow-run input | Gate-2/3 |
| HITL resume | `respond-work` 先写 comment 再 unblock | Prefect `resume_flow_run(run_input=...)` | Gate-2 |
| run events | `events.py` outbox | Prefect state history + Kanboard comment projection | Gate-3/5 |
| worker lifecycle | `supervisor.py` threads | Prefect deployment serve worker | Gate-2/3 |
| retry/idempotency | runner checkpoint 分支 | Prefect persisted task cache + deployment run idempotency | Gate-2 |

## 不迁给 Prefect的产品语义

- Role/Hand placement、WorkItem execution policy 与 autonomy 判据。
- Kanboard task link 的 DAG ready 计算和验收规则。
- Contexture 工具签名、授权与 cockpit read-model 形状。
- ACP approval/clarify 与 OC `/next` 选项形状之间的翻译。
