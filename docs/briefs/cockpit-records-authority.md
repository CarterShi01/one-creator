# Cockpit Records 权威索引(P5A + Task Plane P8)

> **状态**:已实现 · **范围**:one-creator 私域源 + MCP 写/读面 + dumper 投影。
> **消费者**:oc-cockpit P5B。这里定义源头契约;Web 不持久化历史。

## 一、裁决

Records 是**回执索引**,不是新业务系统、对话仓库或记忆层。它只回答:

1. 发生过哪次回答、声明变更、Task 结果或 Run attempt。
2. 何时、由谁、结果如何。
3. 原始真相与证据在哪里。

回答正文仍在会话,声明正文仍在 goal/project/team/memory,执行正文仍在 Hermes card/result。
索引只保存语义引用,不复制这些内容。

## 二、权威落点

```text
hermes-home/memories/records/index.jsonl
```

- append-only JSONL,随 `hermes-home` 自己的 git 备份走,不进入 one-creator repo。
- 写者是 `brain-mcp-orchestrator` 的 `record_append` 与 Hermes housekeeping cron;
  worker MCP surface 仍看不到任何 Records 写工具。
- 两个容器共享同一个 hermes-home bind mount;写前对 `index.jsonl` inode 取 POSIX advisory lock,
  锁内重读、按稳定 ID 去重,每次 append 后 `flush + fsync`。进程内另有线程锁。
- 量级是单人每天个位数/几十条回执;当前不引入 SQLite、Langfuse 或常驻观测服务。

## 三、记录契约

```json
{
  "schema_version": 1,
  "receipt_id": "cmd-20260728-003",
  "type": "run",
  "timestamp": "2026-07-28T09:50:00+08:00",
  "actor": "cockpit",
  "target_refs": ["project://one-creator"],
  "outcome": "staged",
  "evidence_refs": ["kanban://one-creator/321"],
  "memory_ref": "memory://project/one-creator"
}
```

闭集:

| type | outcome |
|---|---|
| `answer` | `answered / degraded / failed` |
| `change` | `applied / failed` |
| `run` | `staged / completed / failed / canceled` |
| `task` | `completed / failed / canceled / rejected` |

`memory_ref` 可缺席;其余字段必填。ref 只接受闭集内语义 scheme;Task Artifact 可带不含查询参数的
稳定 `https://` ref,带 query/token 的 URL 与任意自造 scheme 一律拒绝。
接口根本不接受 `body / answer / result / payload / summary`,避免“先收进来再过滤”的泄漏面。

## 四、写入语义

```text
业务权威动作成功
  -> Cockpit 用该回执稳定 ID 调 record_append
  -> 同 ID + 同内容:deduped success
  -> 同 ID + 异内容:conflict,拒绝改写历史
```

Records 与 goal/Hermes/memory 是不同真相源,无法做跨文件/跨 SQLite 原子事务。故 P5B 必须诚实区分:

- 业务动作失败:不写成功回执。
- 业务动作成功、索引成功:显示已应用且已审计。
- 业务动作成功、索引失败:显示“动作已成功,审计待重试”,保留同一 receipt ID 重试。

不把索引写入偷偷塞进每个业务工具:回答没有对应业务写工具,而声明/Run/记忆又分属不同适配器;
强耦合只会制造三套不一致 hook。稳定 ID 的显式补写让失败可见、可重试。

### 4.1 approval_prepare:domain mutation 的窄确认回执

`approval_prepare` 是 Records 面暴露给 command/panel 的窄 helper,不是通用 `record_append`:

```json
{
  "source": "command:/project",
  "confirmation_prefix": "project-one-creator",
  "draft_payload": {"slug": "one-creator", "title": "One Creator"},
  "target_refs": ["project://one-creator"],
  "evidence_refs": ["brain-mcp://command/project"]
}
```

或对已有稳定 ID 的操作:

```json
{
  "source": "cockpit:workitem",
  "confirmation_id": "12345678-1234-4234-9234-123456789abc",
  "target_refs": ["project://one-creator"]
}
```

返回值是后续 explicit-human-confirmation mutation 必须原样透传的三元组:

```json
{
  "ok": true,
  "approval_ref": "records://approval:cockpit:workitem:12345678-1234-4234-9234-123456789abc",
  "approval_choice": "once",
  "approval_source": "cockpit:workitem",
  "confirmation_id": "12345678-1234-4234-9234-123456789abc",
  "deduped": false
}
```

规则:

- `source` 只接受 `command:/<name>` 或 `cockpit:<name>`。
- `confirmation_id` 与 `confirmation_prefix + draft_payload` 二选一;后者由工具端归一化 payload、
  去空值、键排序并计算 `draft_hash12`,草案正文不写入 Records。
- 同一个 confirmation 重试返回已有 receipt;同 ID 但 target/evidence/source 不同会拒绝。
- 只用于 domain mutation 草案确认。`agent_run_approve` 与 `work_respond` 的运行时 pending
  继续引用 Gateway/Kanban 原生 ID,不经 `approval_prepare`。

## 五、读取与降级

```text
records_tools.list_()
  -> dumper/adapters/records.py
  -> whitelist.records()
  -> CockpitSnapshot.records
```

- 已知没有记录:`records: []`。
- Records 源不可读/损坏:顶层 `records` 键缺席,且 `sources.records.ok=false`。
- 损坏 JSONL 不跳行、不返回“看似完整”的部分历史;整源失败并暴露诊断状态。
- dumper 再做一次构造式白名单,即使底层将来多字段,正文仍无法进入快照。

## 六、与 runlog / memory 的边界

本实现**没有**完成 `runlog-export`,也不改变
[`memory-plane-intent-and-goals.md`](memory-plane-intent-and-goals.md) 的待建结论:

- Records:稀疏、结构化、给人审计与回链。
- runlog:完整会话/运行流水,默认全收,不给系统提示注入。
- project memory:经用户确认后的高价值结论。
- global selected memory:未来的上浮门,本阶段不写。

P8 从 completed Task receipt 提出“记住什么”的**候选**,确认后仍走现有
`memory_write(scope=project)`;新 memory 变更回执以 `records://task:<task-id>` 作为 evidence
回链来源,并增加可选 `memory_ref`;legacy Run 无所属 Task 时仍保留旧候选。绝不把 Task history、
Artifact 正文、Run summary/result 或记忆正文吞进 Records。

## 七、验收

- `brain-mcp/tests/selftest_records.py`:幂等、冲突、闭集、时区、语义引用、损坏源。
- `brain-mcp/tests/selftest_layering.py`:Records 不进 worker surface,只在 capability 门后注册。
- `snapshot.selftest()`:源健康语义 + 二次白名单 + 正文/result 不出境。
- `brain-mcp/projection/fixtures/make_fixture.py`:answer/change/run/task 四类 metadata-only 样本。

## 八、P8:terminal Task 回执

Task Store 的 `terminal_at` 与终态事件是系统级结果权威。既有 no-agent housekeeping 在完成各 board
Run receipt 后,全局读取 terminal Task,生成稳定 ID `task:<task-id>`:

- target:`task://<id>` + `project://<slug>`;
- evidence:稳定 `artifact://` 身份、Artifact Part ref、backend `kanban://` 与已有 Run receipt ref;
- actor:终态事件 actor;backend ref 不作为人/Agent actor 时回落 assigned Agent;
- 同 ID 同内容幂等,异内容拒绝;terminal Task 不可变保证重试内容稳定。

Task history、Message Parts、完成文字与 Artifact 正文不进入读取面,故不是“读进来再删”。
写路径默认由 `OC_TASK_RECEIPTS_ENABLED=0` 关闭:先部署能读 `type=task` 的 Brain/Panel/Web,
再在核心机切 `1`;避免共享 JSONL 出现旧 reader 无法识别的新类型。回滚只关写,既有 Task Record
仍由新 reader 正常读取,不删除审计历史。

## 九、P5C:Hermes 终态 Run 回执

终态不从 worker 的 `signal` 猜。权威源是 Hermes 原生 `task_runs`:每次 attempt 一行,
结束时由内核原子写入 `ended_at + outcome`,且 `task_events.run_id` 可回链同一次尝试。

确定性映射:

| Hermes outcome | Records outcome | 说明 |
|---|---|---|
| `completed` | `completed` | 原生 complete 已提交 |
| `reclaimed` | `canceled` | 本次 attempt 被撤回/归档/改向;任务可另起新 run |
| `crashed / timed_out / spawn_failed / gave_up / protocol_violation` | `failed` | 原生执行故障 |
| `blocked` | 不写终态回执 | 等人输入、可恢复,不伪装失败 |
| 未知新 outcome / open run | 不写 | 闭集外不猜 |

每条回执 ID 固定为 `run:<board>:<run_id>`,证据固定回链
`kanban://<board>/<card>#run-<run_id>`。`summary / metadata / error / result` 不进入 Records。

同步由既有 `housekeeping_tick.py` 承载,零新服务、零 LLM。无 board 参数时遍历全部已知 board;
每次只读最近 2000 条 closed runs,按旧到新幂等追加。Records 故障返回 `records.ok=false`,
但不阻断原有 reclaim/promote。

运行态 job 住 `hermes-home/cron/jobs.json`(独立 git 真相源),核心机恢复命令:

```bash
docker exec oc-hermes-agent hermes cron create \
  --schedule "*/5 * * * *" --no-agent \
  --script "python3 /one-creator/brain-mcp/bridge/housekeeping/housekeeping_tick.py"
```

`infra/system.yaml` 的 `hermes-cron-run-records` 用 doctor 检查这条 job 是否真实存在。
