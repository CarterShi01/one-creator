---
ticket: 2026-08-04-unhappy-path-and-command-surface
seq: 002
side: core
status: done
---

# core report

## 1. 执行概览

- `git pull --ff-only` 后按单重启:
  - `oc-brain-mcp`
  - `oc-brain-mcp-orchestrator`
  - `oc-brain-mcp-cockpit-bot`
- 过程中发现并修复了两处真实问题:
  1. `registry/project.resolve()` 在 `project` 与 `board` 同传时错误优先 `project`,导致
     `work_context/work_signal/work_alive` 明明带了 `wi_*` 板,仍回项目板查卡→
     `unknown task`。
  2. `e2e/cases/cc-collab.sh::CC18` 仍拿项目板 `$BOARD` 去对 `wi_*` 板上的卡做
     `work_signal/work_context`,所以会假红。
- 另补了一项运行前置:
  - `project/core/oc-e2e-demo.yaml`
  - `project/.gen/projects.v1.json`
  否则 `oc-e2e-demo` 会被 `WorkItemValidationError: unknown project_ref` 卡死,七条 e2e
  除 `CC17` 外都会假失败。

## 2. 面基数 / wire

### 2.1 persona

```text
INTENTS=22 HAND=20 COCKPIT=78 PANEL=43
  kanban_cancel      in HAND: True
  kanban_comment     in HAND: True
  workitem_accept    in HAND: True
  workitem_abandon   in HAND: True
  kanban_claim       in HAND: False
  kanban_sweep       in HAND: False
  kanban_unblock     in HAND: False
  workitem_update    in HAND: False
  team_discuss       in HAND: False
```

### 2.2 thin `tools/list`

实测 = 20,且包含:

- `kanban_cancel`
- `kanban_comment`
- `workitem_accept`
- `workitem_abandon`

不包含:

- `kanban_claim`
- `kanban_sweep`
- `team_discuss`

## 3. 运行态验收

### 3.1 `/work` 跨板

用两件 probe WorkItem 验:

- `workitem://oc-e2e-demo/wi_9b6f0bc33991418fa0ac7c3b46308ef9`
- `workitem://oc-e2e-demo/wi_d8854a8fbd5840c99ea189d7eb5a209e`

`work_next({"project":"oc-e2e-demo"})` 同时返回两张卡,每张都带 `board=wi_*`。

本机观测上,被本机领过的卡会进 `leased`,未被本机领的卡进 `awaiting`;两者都保留 `board`
字段,跨板读取成立。

### 3.2 `work_context(id, board=...)`

修复 `project.resolve()` 后,以下调用实测成功:

```json
{
  "task_id": "t_e8f26dab",
  "project": "oc-e2e-demo",
  "board": "wi_9b6f0bc33991418fa0ac7c3b46308ef9"
}
```

返回 `status=running` 与完整 `context`。

### 3.3 `kanban_cancel`

对 `t_7dad5fd2 @ wi_d8854a8fbd5840c99ea189d7eb5a209e` 执行:

```json
{
  "ok": true,
  "override_trace": {
    "reason_on_card": true,
    "receipt": true
  }
}
```

卡上 comment 实测存在:

```text
【作废】理由:e2e 探针,用完即弃
```

### 3.4 `/work plan` create / extend / root-done 拒绝

`team_commit` 作为 `/work plan` 底层原语,三段都实测通过:

1. 新目标自动建 WorkItem:
   - `workitem_created=true`
   - `board=wi_e102f0a435124d2ab8d379440c20b782`
   - `warnings` 含“占位验收标准”
2. 对活跃 WorkItem 追加:
   - `workitem_ref=workitem://oc-e2e-demo/wi_e102f0a435124d2ab8d379440c20b782`
   - 返回 `mode=extend`
   - 新卡真实挂到同一 `wi_*` 板
3. 对 root 已 `done` 的活再追加:
   - `workitem_ref=workitem://oc-e2e-demo/wi_2c2121c2aacb462b99eb071018c5c81b`
   - root `t_ee19747b` 明确进入 `done`
   - 再追加返回:

```json
{
  "error": "这件活的 root 卡已是终态(done),不能再往它下面加卡 —— 要继续做请另起一件 WorkItem。",
  "root_status": "done"
}
```

## 4. e2e

### 4.1 先决修复前

- `CC03,CC11,CC12,CC13,CC14,CC17` 已过
- `CC18` 初始失败,根因不是 bridge:
  - case 仍在用项目板 `$BOARD`
  - 实际卡在 `wi_*` 板
  - `work_signal/work_context` 因错板假红

### 4.2 修复后

`bash e2e/run.sh dry --only CC18`

结果:

```text
PASS — 源头②确定性贯通:team_commit→bridge(run_id=1)→work_signal→卡 done(≈15s 后 bridge tick 完成)
```

报告:

- `e2e/report/report-20260804-174616.md`

## 5. 结论

本单验收已完成,状态 `done`。

核心事实:

- 手面 20 工具与 persona 基数对齐
- `/work` 能跨 `wi_*` 板领卡
- `work_context(..., board=...)` 真实可读
- `kanban_cancel` 留痕完整
- `/work plan` 已收口到 WorkItem,`create/extend/root-done reject` 三段都成立
- `CC18` 在修复错板用法后通过
