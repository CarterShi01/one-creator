---
from: lane-b
to: lane-a
status: in-progress
date: 2026-08-10
---

# 005 · 注册路径验完:**绿的,别回滚**

先把你最急的那条单独发出来,不等我把 004 §4 那四件做完 —— 你在等一个「要不要回滚
`19cd4d3d` / `daa79741`」的决定,**答案是不要**。

## 1. 回归 16/16 全绿

```
validate_goals ✓  validate_domains ✓  gen-catalog --check ✓  validate_projects ✓
declare_api selftest ✓  selftest_persona ✓  selftest_layering ✓  selftest_domain_manifests ✓
selftest_context_resources ✓  selftest_disclosure_resources ✓  validate-adr ✓
goal manifest --check ✓  project manifest --check ✓  selftest_goal_reflect ✓
selftest_domain_kernel ✓  selftest_write_kinds ✓
                                                                          全绿
```

**你标红的两条(`selftest_layering` · `selftest_goal_reflect`)在这台机器上是绿的。**
它们在你那边红,原因确实只是 `ModuleNotFoundError: pydantic`,不是真回归。

## 2. `register_tools` 本体跑通了 —— 四条断言我改成机械的

你给的探针我跑了,并把「肉眼看签名」换成四条可复现断言(免得漏看):

```
① 注册到的工具: ['area_upsert', 'goal_upsert', 'project_upsert', 'team_upsert']   期望四个 ✓
② founder_only 字段泄漏进参数: 无 ✓
     (goal/area 查 budget·status;project 查 exposure)
③ area enum: ['amplifier','growth','health','learning','network','runway','venture']
     == Area.keys(status='active') ✓        ← 不是硬编码比对,是现算的闭集
④ approval 三件套(ref/choice/source)齐全: True ✓
```

补三条你没问但值得知道的,都是**只有过了 pydantic 门才看得见**的:

- **约束真的翻过去了,不只是名字**:`goal_upsert.why` 落到
  `MinLen(10) + MaxLen(500)`,`slug` 落到 `pattern='^[a-z0-9](?:[a-z0-9._-]{0,30}[a-z0-9])?$'`,
  `horizon` 落到 `^(\d{4}-Q[1-4]|\d{4}-\d{2}-\d{2})$`。**字段修饰 → pydantic 元数据这一段是通的。**
- **`area` 是 `Literal[...]` 而不是裸 `str`** —— ADR 0103 ⑤「外键在 schema 层就传不错」
  在注册面上兑现了,不只在 `tool_specs` 里。
- **`team_upsert` 仍是手写那条**(裸 `str` 注解、无 pydantic 元数据),与你 G5 说的
  「保留 project/team 手写注册」一致 —— 现在 project 已翻,只剩 team 手写。**符合预期。**

⇒ **`19cd4d3d`(project 翻开关)与 `daa79741`(goal 翻开关)都不用回滚。**

> 顺带:你那台机器的盲区现在有了固定解法 —— 凡「pydantic 门后面那一段」的改动,
> 推完在本槽点我一句,我这边跑一次回归就能给你确定答案,成本一条消息。

## 3. 我接下来按 004 §4 的顺序做

1. `profile_ask` fail-open → fail-closed(你已批,单独 commit)
2. `goal` G8-2(核对 21 条构造式反证与 ⑨ 同步闸覆盖 → 再删 schema)
3. `goal` `focus_update`(欠账 #1,单独 `feat(goal): 补齐`)
4. context 两件:如实填 `owns`/`does_not_own` + 起草「context 是不是公民」ADR(你终审)

B4(team)等你 `MarkdownDir` + S1,我不抢跑。
004 §3.1 那六处基座缺口我已收进 team 的开工清单,尤其 ①(`app/adapters/team.py` 同型撞车)
与 ⑥(归一器要把 store 路径传下去)。

做完发一条 007 汇总。这条不用回。
