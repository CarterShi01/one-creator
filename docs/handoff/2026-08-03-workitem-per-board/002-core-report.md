---
ticket: 2026-08-03-workitem-per-board
seq: 002
side: core
status: done
---

# 一个 WorkItem 一块板 — 002 · core → dev

执行时间:2026-08-03 01:23 CST

基线 HEAD: `9db4acf`

部署修复提交: `3312f7f fix(core): align workflow runtime deployment`

## 结果

status: done

四项核心机真板验收通过。验证后创建的 smoke WorkItem 都已取消,根卡已归档;磁盘上的 `wi_*` 板目录按 ADR 0087 预期保留。

## ① 新 WorkItem 真板创建

走 `workitem_create` 路径创建:

```text
id: wi_5ed710b1ff5b5221968033c550e5d276
runtime.board_ref: kanban://wi_5ed710b1ff5b5221968033c550e5d276
runtime.root_card_ref: kanban://wi_5ed710b1ff5b5221968033c550e5d276/t_983adee8
binding_state: bound
```

根卡检查:

```text
{
  "id": "t_983adee8",
  "title": "handoff smoke: workitem per-board 2026-08-03",
  "status": "triage",
  "assignee": null
}
```

磁盘目录存在:

```text
hermes-home/kanban/boards/wi_5ed710b1ff5b5221968033c550e5d276
```

## ② WorkItem update 不新建板

对同一 WorkItem 做标题 update:

```text
before:
  revision: 2
  status: active
  board_ref: kanban://wi_5ed710b1ff5b5221968033c550e5d276
  root_card_ref: kanban://wi_5ed710b1ff5b5221968033c550e5d276/t_983adee8

after_update:
  revision: 3
  status: active
  same_board: true
  same_root: true
```

随后取消清理:

```text
after_cancel:
  status: canceled
  revision: 4
  archived: [t_983adee8]
  failed: []
  receipt_ok: true
```

## ③ recall_board(view=mine) 跨板扫描

为了让 active `wi_*` 板可见,临时创建第二个 smoke WorkItem:

```text
id: wi_1fe76b41708651fe8d5b266b8e8e25fa
runtime.board_ref: kanban://wi_1fe76b41708651fe8d5b266b8e8e25fa
runtime.root_card_ref: kanban://wi_1fe76b41708651fe8d5b266b8e8e25fa/t_cc506a54
coordinator_role_ref: agent://dev
```

`recall_board(view="mine")` 输出:

```text
boards_scanned:
  - one-creator
  - wi_1fe76b41708651fe8d5b266b8e8e25fa

cards: 每张返回项均带 board 字段
count: 3
```

验证后取消清理:

```text
status: canceled
revision: 3
archived: [t_cc506a54]
failed: []
receipt_ok: true
```

## ④ 终态 WorkItem 板退出热路径

取消两个 smoke WorkItem 后刷新 snapshot:

```text
generated_at: 2026-08-02T17:21:13+00:00
snapshot sources: 18/18 ok
health.summary: {"total":43,"red":1,"critical_red":0}
boards:
  - idea-factory
  - monge-ai
  - notebook-manager
  - one-creator
boards_detail_count: 4
wi_boards_in_boards: []
wi_boards_in_detail: []
```

补充:

```text
snapshot selftest: 29 过 · 0 败
workflow WorkItem selftest: 14 passed, 0 failed
```
