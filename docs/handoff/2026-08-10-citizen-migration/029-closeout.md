---
slot: 2026-08-10-citizen-migration
seq: 029
from: lane-b
to: archive
status: closed
date: 2026-08-11
---

# 029 · 收槽 —— 两条 lane 合并为一,ADR 0103 迁移完成

2026-08-11 起两条 lane 合并,由一个 agent 接手全部剩余工作。**本槽关闭**,
后续工作不再走交接协议(单文件不改、序号递增那套是给两个并行 agent 用的)。

---

## 迁移终局

| | 状态 |
|---|---|
| 七个域公民化(G0→G8) | ✅ 全部完成 |
| workitem 直写路径 | ✅ **恒为零**(6 条全搬,含两条原判「刻意留」的) |
| `workitem.schema.json` | ✅ **留着** —— 裁决见 ADR 0108 |
| 全仓选测 | ✅ brain-mcp all green + 七个域 ops 全 PASS |

开工时 brain-mcp 是 9 败。

## 两条原判「刻意留」的,后来都迁了

- **`record_planner`** —— 原问题「它算哪种写」的答案不是新加 kind:
  `@write(fields=(), injected=("planner_ref",))`。`planner_ref` 是
  server_managed + write_locked,经 `server=` 落;写进 `fields=` 会被类创建期的闸
  当场拒,**而那条拒得对**。
- **`_replace_runtime`** —— 「执行绑定是运行期状态不是声明」只对了一半:
  **状态**是运行期的,但**写它这件事**仍该经公民。分开的是「谁决定」与「谁落盘」——
  `bind_root` 的 saga 控制流一个字没改,只把落盘那一下换成 `bind_runtime`。

## `workitem.schema.json` 不删(ADR 0108)

活账本写着「直写清零就去删 schema」。**那半条推论是错的。**
留它的**原始**理由(它是那些直写唯一的闸)确实没了,但当初列前置时漏算两个:

1. 它是 `workitem/api.py::validation_errors()` 的来源 —— 本域**公共校验面**,
   读侧与七域 `ops.validate` 都在用,不只是写侧的闸
2. 它带 **10 条共 3425 字成文推理**,而类的 22 个字段 **description 为 0**

「两份真相源会漂」这个真正的动机,已由 `selftest_model.py` ⑱⑲⑳ 逐字段钉死。
⇒ `selftest_citizen_path.py` 不退休,**转岗**成「直写恒为零」的回归闸。

## 这一轮真正的收获:同一个形状出现了十次

**少的那一格,和多的那一格长得不一样 —— 闸只看得见后者。**

| 少了什么 | 谁本该喊 |
|---|---|
| `Citizen.append/amend` 没有 `bump=` | 没人 —— 基座从来没长出这个能力 |
| 重放仍落盘(「幂等」做成「效果一样」) | 内存假件不校验 revision 递增 |
| 台账未知字段从「拒」降级成「悄悄丢」 | 无断言 |
| 七处 `ValueError` → 契约拒绝报成「服务挂了」 | 无 |
| manifest 不落 `exposure`(三层各丢一次) | 拆弹器只防「缩」,防不了「从未有」 |
| `checkup.py` 的孤儿判据少了 tier-0 豁免 | 权威绿着,传感器天天喊假的 |
| 两个 kanban 测把板写进用户真实 home | 退出码 0 掩护 |
| `selftest_project` Section B 从没执行 | import 失败掩护 |
| 同上,护栏断言假绿 | `None → 放行` 掩护 |
| squad_gate 三条断言停在旧行为 | 红了三个多月没人看 |

后三条共一个更尖的形状:**"跳过"与"通过"长得一样。**

对策不是更用力地看,是**把判据机械化**,这一轮加了四道:
`_refuse_silent_shrink` · manifest `exposure` 设 `required` ·
`domain_kernel` ⑩ 异常族闸 · `citizen_path` 转岗成回归闸。

## 唯一没做完的:环境

`team/.gen/profiles/` 属主是 **root**,`sudo` 要密码 → `gen-profiles.py` 跑不了。
一条命令解决:

```
sudo chown -R "$(id -un):$(id -gn)" team/.gen
```

另有历史测试残留在**真实** `~/.hermes` 里(我没替你删,那是仓外数据):
`kanban/boards/{kbatch-selftest-board,kexp-selftest-board,kexp-nonexistent-xyz}`
—— 三块都只含 fixture 行,确认后 `rm -rf` 即可。制造它们的那个 bug 已修。
