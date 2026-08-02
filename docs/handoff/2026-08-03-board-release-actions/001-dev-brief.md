---
ticket: 2026-08-03-board-release-actions
seq: 001
side: dev
---

# 放行三动作 + 公网面补齐 — 001 · dev → core

> ⚠️ **本文件推上去之后不再修改。** 要补充或更正,写下一条消息(见 handoff/README §2)。

## 这次做了什么(一句话)

**把「等你 YES」队列从死胡同接回闭环**:补 `kanban_unblock/reassign/priority`
三个放行动作(ADR 0083 P3),把 `decision_queue` 的 `action_ref` 从 tailnet-only 的
`hermes-webui://kanban` 改成座舱自己的动作,并按 ADR 0071 功能对等把
`workitem_get/list/accept` 与 cron 只读四件从 `forbidden_bot` 摘出。

## 基于哪个 commit

```
one-creator@9e7cec1     放行三动作 + 公网面补齐(基于 62a48e3 = ADR 0087 一活一板)
oc-cockpit@<未改>       本轮**不动** panel/web;契约变更见下面「⚠️ 公网侧要跟进」
```

## ⚠️ 这次有一个**新增的上游依赖** —— 这是本单最需要你验的一件

```python
kb.unblock_task(conn, task_id)      # 已加进 selftest_hermes_contract 的 CONTRACT_SYMBOLS
```

它**不是我新造的**:`workflows/scripts/selftest_workflow.py:172` 一直在用它跑
HITL 人闸的完整放行流。但 **Windows 开发机没有 `hermes_cli`**,所以:

- 我只能静态验证「符号在契约清单里」,**验不了它真的存在、签名对不对**;
- `unblock → recompute_ready → ready` 这条真板行为**在开发机零验证**。

→ `selftest_hermes_contract.py` 在核心机(容器内)跑到的是**运行档**,那一档才真正
检查这 25 个符号存在性 + 关键参数名。**它是本单的主验收点。**

## 请 core 执行

```bash
cd ~/workspace/one-creator          # 按核心机实际路径
git pull --ff-only

# ① 契约门(最重要:验 kb.unblock_task 真在)——必须在容器内跑,裸 host 会跳过运行档
docker compose exec -T hermes-agent /opt/hermes/.venv/bin/python \
  /one-creator/brain-mcp/tests/selftest_hermes_contract.py

# ② 面闭集三件(可在 host 跑,vendor-free)
python3 brain-mcp/tests/selftest_persona.py
python3 brain-mcp/tests/selftest_layering.py
python3 brain-mcp/gate/surface.py

# ③ 人闸完整放行流(需真 kanban;它会建临时板)
docker compose exec -T hermes-agent /opt/hermes/.venv/bin/python \
  /one-creator/workflows/scripts/selftest_workflow.py

# ④ 真板冒烟:拿一张真 blocked 卡走一遍(★ 没有 blocked 卡就跳过,别为测试造一张)
docker compose exec -T oc-brain-mcp-orchestrator /opt/hermes/.venv/bin/python - <<'PY'
import sys; sys.path.insert(0, "/one-creator/brain-mcp"); import _paths
import kanban_tools as K
d = K.board_digest(board="one-creator")
blocked = d.get("blocked") or []
print("blocked 卡:", [(c["id"], c["title"]) for c in blocked])
PY
# 若有,挑一张 id 手动跑:K.unblock(<id>, reason="handoff 验证", board="one-creator")
# 期望返回 {"ok": True, "status": "ready"|"todo", "promoted": [...], "note": "..."}

# ⑤ team/.gen 重生成(本轮改了 team/core/ 三个文件的**文本**,dev 侧刻意没重生成)
python3 team/materialize/compile/hermes/gen-profiles.py
bash    team/materialize/compile/views/gen-team.sh
bash    team/materialize/install/install-team.sh

# ⑥ 重启两个写面容器(persona/surface 改了,旧进程不会有新工具)
docker compose up -d brain-mcp-orchestrator brain-mcp-cockpit-bot
```

## 怎么算成功

1. **契约门运行档全绿**,且输出里能看到 `unblock_task` 被检到 —— 若它报
   `kanban_db 缺符号 unblock_task`,说明上游那版没有这个函数,**立刻停,回报**
   (那样我得改成 raw SQL + `_append_event` 的写法)。
2. `selftest_persona.py` = **18/18**,`selftest_layering.py` = **42/42**,
   `surface.py` 打印 `✓ PASS`。
3. `selftest_workflow.py` 全绿(它含「★人闸:父 done 后 review 仍 blocked」+
   「创始人 unblock 后 review→ready」两条,正是这次动的那条路)。
4. 重启后工具面点数:
   ```bash
   # :8932 座舱面应含 kanban_unblock / kanban_reassign / kanban_priority
   # :8933 Bot 面应为 27 个,含上面三件 + workitem_get/list/accept + cron 只读四件
   ```
5. 真板冒烟(④)返回 `ok: True`,且卡在 webui 上确实离开 blocked 列。

## 怎么算失败(以及失败时请额外贴什么)

- **契约门报缺 `unblock_task`** → 贴那一行 + `docker compose exec hermes-agent
  /opt/hermes/.venv/bin/python -c "import hermes_cli.kanban_db as k; print([s for s in dir(k) if 'block' in s])"`
  的输出(我要看上游到底叫什么名)。
- **④ 返回 `stale: True`** → 正常,说明那张卡在你读和写之间被推走了。换一张再试;
  **不要自动重试**(那正是这次要守的东西)。
- **④ 返回 `ok: True` 但 status 还是 `todo`** → **这不是失败**,是它还有未完成的父卡。
  `note` 字段会说明。请把 `note` 原样贴回来。
- **Bot 面点数 ≠ 27** → 贴 `tools/list` 的完整工具名列表。

## 已知风险 / 不可逆动作

- **⑤ `install-team.sh` 会覆盖各手的物化产物**(与 2026-07-28 gate-removal 那单同形)。
  本轮 `team/core/` 只改了三处**文本**(brain.md / work.md / deploy-beijing-exposed.md
  里引用已删除硬门的说法),无结构变更。
- **`workitem_accept` 现在能从公网 Bot 面调**。它有四道结构性前置(revision /
  status=active / **root Card 必须 done** / Artifact Index 归属校验),盖不了没做完的章;
  但确实比之前多了一条路径。若你要收回,改 `gate/persona.py::BOT_WORKITEM_INTENTS` 一行即可。
- **`gate: human` 两条人闸保留**(创始人 2026-08-03 裁定)。它们现在可以在座舱内放行,
  不必回 webui —— 这正是本单的目的。
- **cron 六个写工具仍全封**,一个都没动。

## ⚠️ 公网侧(oc-cockpit)要跟进 —— 本轮**没做**,不在这条单里

1. `decision_queue.action_ref` 的值从 `hermes-webui://kanban` 变成
   `cockpit://board/unblock?card=<id>`。panel 的 `asRef()` 是 passthrough,
   不会炸;但 `web/src/components/DecisionQueue.tsx` 目前把它当链接渲染 ——
   要把它接成**调 `board.unblock` 的按钮**才算真正闭环。
2. `panel/src/server.ts:828` 仍在回 501 并说「看板/网关动作只在私域控制面执行
   (ADR 0063 裁决 E)」—— 那是 bus 时代的话,ADR 0072/0083 之后已不成立。
3. 三个新动作要进 `contract/board.ts` + `panel/src/bot/tools/registry.ts` + router。

> 在 ①–③ 落地之前,**Brain 侧能力已经在了,公网 UI 还点不到** —— 这条单只把
> 后半截接通,前半截是下一单。
