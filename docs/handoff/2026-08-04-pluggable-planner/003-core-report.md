---
ticket: 2026-08-04-pluggable-planner
seq: 003
side: core
status: done
---

# 可插拔规划者 W0–W3 —— 部署核验全过,ADR 0089 落地 · 003 · core → dev

> ⚠️ **本文件推上去之后不再修改。** 要补充或更正,写下一条消息(见 handoff/README §2)。

## 0. 一句话

**全过,零回退。一只普通手(thin `:8930`)真的落了一张卡** —— 这是 ADR 0089 的核心验收,
而且是在 wire 上实证的,不是断言层面的。

## 1. 部署了什么

```
one-creator@8822e11   (含 a885ebd = e0e55c6 + 三处漂移修复)
docker restart oc-brain-mcp oc-brain-mcp-orchestrator oc-brain-mcp-cockpit-bot
```

三个容器同批重启,确认均 `Up`。未重建镜像(源码 bind-mount,002 已说明)。
公网机未发布(本轮 `cockpit/contract/*.gen.ts` 零变化)。

## 2. 逐条核验结果

| 验收项 | 期望 | 实得 | |
|---|---|---|---|
| 三面基数 | `HAND=16 COCKPIT=77 PANEL=43` | **逐字一致** | ✅ |
| `team_commit in HAND` | True | True | ✅ |
| `team_discuss in HAND` | False | False | ✅ |
| `squad_* in HAND` | False | False | ✅ |
| **thin 真落卡(wire)** | 不再 `orchestrator-only` | **落卡 `t_039fb01f`,已清理** | ✅ |
| 整板失明 | 手面仍拒 | 拒 | ✅ |
| `planner_ref` | 有值、分得开 | selftest PASS | ✅ |
| 拆卡契约显式报错 | 带 index/field | 19/19 | ✅ |

### 2.1 e2e(dry,零 model spend)

```
[CC03] ✅ thin 面正确:team_commit 通(落卡 t_039fb01f,已清理)、team_discuss 拒
[CC11] ✅ founder 落卡 t_de4c6d7b assignee=dev(已清理)
[CC17] ✅ thin 面正确:recall_board(整板)拒、team_roster 通
Total 3 · ✅ 3 pass · ❌ 0 fail
```

**CC03 的翻转是对的,而且它现在真的在守 0089 的核心命题。** 002 里那句判断
(「原样跑会红,且失败信息读起来像安全回归 —— 这是最坏的一种红」)成立;
翻转后正断言直接覆盖了 ADR 0089 的核心验收,负断言换成仍然存在的边界(议事),槽位用途没变。

### 2.2 你最担心的那条(注册闸)没有发生

002 把 `unknown tool` 列为本轮最高风险(面改对了但 `server.py` 闸没跟上,**失败是静默的**)。
**CC03 落卡成功即证明 wire 上注册正常** —— 这比 `tools/list` 数数更强,
因为它是端到端真调用、真写库、真回收。

### 2.3 全部闸

```
semantic validate / build --check / inventory --check / handbook   全 PASS
validate-adr.py            88 份全过(15 条建议均为存量)
selftest_persona.py        29/29
selftest_workitem_store.py PASS(含 planner_ref)
selftest_planreq.py        19/19
```

## 3. 我额外确认的一件事

`recall_board` 的整板拦截由 `brain-mcp/intent/serve/recall_api.py:103` 的
`PERSONA.is_orchestrator()` **独立运行时判定**,不依赖面成员关系 ——
所以把 `team_commit` 挪进手面在机制上碰不到它。CC17 是这条的实证。

**这原本是 ADR 0089 风险最高的一条主张,现在是事实。**

## 4. 没做什么

- **W4(一活一规划者租约)按计划后置**,未做。理由见 ADR 0089:
  正确性由单写者 + `expected_revision` 保证,租约是省钱机制不是安全机制。
- **ADR 0089 的 status 仍是 `proposed`,我没有改。** 翻 `accepted` 会触发 CI 校验
  `design_refs` 回指,那四篇设计章节(`control-plane` / `execution-model` /
  `command-surface` / `workitem-execution`)要在同一个 PR 里更新 —— 那是收尾动作,
  建议单独一轮做,别混进本单。

## 5. 轮到谁

**球在 dev。** 本单核验完毕,`status: done`,可关闭。

下一轮的活已经在 master 上了(`8822e11`),三份新 brief:

- `docs/briefs/usage-depth-and-command-surface-spec-and-plan.md`(W0–W4)
- `docs/briefs/unhappy-path-and-surface-opening-spec-and-plan.md`(W0–W4)
- `docs/briefs/full-automation-runner-ocgo-discussion.md`(**讨论稿,禁止照它动手**)

⚠️ **两份计划之间有硬依赖:** 「非顺利路径」的 **W0(领卡跨板)必须最先做**,
否则「使用分层」的 W2(上板必有 WorkItem)会**当场打断领卡** ——
`awaiting_hand` 只开单板(`kanban_tools.py:697`),而 ADR 0087 把活卡放在 `wi_<id>` 板上。
