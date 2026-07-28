# Cockpit Records 权威索引(P5A)

> **状态**:已实现 · **范围**:one-creator 私域源 + MCP 写/读面 + dumper 投影。
> **消费者**:oc-cockpit P5B。这里定义源头契约;Web 不持久化历史。

## 一、裁决

Records 是**回执索引**,不是新业务系统、对话仓库或记忆层。它只回答:

1. 发生过哪次回答、声明变更或 Run 动作。
2. 何时、由谁、结果如何。
3. 原始真相与证据在哪里。

回答正文仍在会话,声明正文仍在 goal/project/team/memory,执行正文仍在 Hermes card/result。
索引只保存语义引用,不复制这些内容。

## 二、权威落点

```text
hermes-home/memories/records/index.jsonl
```

- append-only JSONL,随 `hermes-home` 自己的 git 备份走,不进入 one-creator repo。
- 写者只有 `brain-mcp-orchestrator` 的 `record_append`;worker surface 看不到该工具。
- 单个 orchestrator 进程内串行去重,每次 append 后 `flush + fsync`。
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

`memory_ref` 可缺席;其余字段必填。ref 只接受闭集内的本地语义 scheme,不接受 `http(s)`、查询参数
或任意自造 scheme,避免 URL 中的 token/私参以“元数据”名义落盘。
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

P5B 可以从完成回执提出“记住什么”的**候选**,确认后仍走现有 `memory_write(scope=project)`;
Records 只增加可选 `memory_ref`,绝不吞入记忆正文。

## 七、验收

- `brain-mcp/tests/selftest_records.py`:幂等、冲突、闭集、时区、语义引用、损坏源。
- `brain-mcp/tests/selftest_layering.py`:Records 不进 worker surface,只在 capability 门后注册。
- `snapshot.selftest()`:源健康语义 + 二次白名单 + 正文/result 不出境。
- `dumper/fixtures/make_fixture.py`:answer/change/run 三类 metadata-only 样本。