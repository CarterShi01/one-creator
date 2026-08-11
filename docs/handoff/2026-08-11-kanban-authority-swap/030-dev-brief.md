---
ticket: 2026-08-11-kanban-authority-swap
seq: 030
side: dev
---

# 看板 authority 换人 —— 030 · dev → core

> ⚠️ **本文件推上去之后不再修改。** 要补充或更正，写下一条消息（`031-core-report.md`）。

## 0. 一句话

**卡的真相源从 Hermes kanban 换成 Backlog.md（markdown）+ `oc.db`（定序）。** 实现已全部写完并有常驻选测；**你这台机要做的是「跑回归网 → 切一行 import → 改 9 个混合函数 → 再跑回归网」**——因为那 36 个测试文件在我这台机上 import 不了（无 `hermes_cli`），只有你这里能跑。

**`hermes-webui` 不退役、不停容器、不改镜像。** 只是不再用它的 kanban；页面留着，见 §5。

## 1. 基于哪个 commit

```
one-creator@7452f778     S0–S7 实现全部就位（8 个 commit），facade 签名逐字对齐 kanban_tools
```

设计与判据（不用全读，卡壳时按需翻）：

- 决策 → [`docs/adr/0110-backlog-markdown-carrier-ocdb-sequencing-card-mailbox.md`](../../adr/0110-backlog-markdown-carrier-ocdb-sequencing-card-mailbox.md)（`proposed`，转 `accepted` 的前提就是本单）
- 执行文档 → [`docs/briefs/workitem-context-layer-redesign-spec-and-plan.md`](../../briefs/workitem-context-layer-redesign-spec-and-plan.md)，**§12 是收尾状态、附录 B 是 41 个函数的分堆表**
- 三篇调研 → `docs/research/agent-neutral-kanban-selection.md` · `workitem-context-layer-redesign.md` · `agent-coordination-landscape-2026-08.md`

## 2. 新增了什么（都在 `brain-mcp/`）

| 文件 | 是什么 | 选测 |
|---|---|---|
| `domains/execution/backlog_backend.py` | 卡的读写后端：**读直接解析 markdown、写走 `backlog` CLI** | `tests/selftest_backlog_backend.py` 24/24 |
| `domains/execution/kanban_backlog_facade.py` | `kanban_tools` **卡语义那 18 个函数**的 Backlog 实现，签名逐字对齐 | `tests/selftest_kanban_facade.py` 20/20 |
| `domains/work/card_mailbox.py` | 卡上的四条边 + DAG 编译器 + 关单分流器 | `tests/selftest_card_mailbox.py` 23/23 |
| `domains/work/work_lease.py`（改） | 新增权威 claim：`acquire`/`verify`/`held_by`/`held_map` | `tests/selftest_work_claim.py` 21/21 |
| `kernel/boundary/egress.py`（改）+ `cockpit/contract/board.ts`（改） | 座舱卡上的 `lease` 列（holder + 剩余秒数） | `tests/selftest_projection_board.py` 63/63 |

## 3. 请 core 执行

### 阶段 A — 装二进制 + 跑新选测（零风险，不碰任何现有路径）

```bash
cd <one-creator>
git pull --ff-only            # 到 7452f778 或更新

# Backlog 二进制。npm 包只有 44K 零依赖，真正的东西是平台二进制（97MB）。
# ★ 核心机不需要 Node 运行时 —— npm 只是拿二进制的手段，装完直接指到它。
npm i backlog.md              # 或用你习惯的方式取 backlog.md-linux-x64/backlog
export OC_BACKLOG_BIN="$PWD/node_modules/backlog.md-linux-x64/backlog"
"$OC_BACKLOG_BIN" --version   # 期望 1.50.1 或更新

cd brain-mcp
for t in selftest_backlog_backend selftest_kanban_facade selftest_card_mailbox selftest_work_claim; do
  echo "── $t"; python3 tests/$t.py; done
```

**怎么算成功**：四个都以 `== N/N checks passed ==` 结束（24/24 · 20/20 · 23/23 · 21/21）。

**怎么算失败**：任一条红。**红了就停在这里**，写 `031-core-report.md` 贴失败断言那一行 + 前后 20 行。别往下走。

### 阶段 B — 先录基线，再动任何东西 ★

```bash
cd brain-mcp
# 36 个提到 kanban 的测试文件。先跑一遍**当前（Hermes）**状态，把结果存下来。
grep -rl 'kanban' tests/*.py | sort > /tmp/kanban-tests.txt
wc -l /tmp/kanban-tests.txt
while read f; do echo "== $f"; python3 "$f" 2>&1 | tail -3; done < /tmp/kanban-tests.txt \
  | tee /tmp/baseline-before.txt
```

**这一步是整单最重要的一步。** 没有基线，切完之后你分不清"这条本来就红"和"是我切红的"——我在自己机器上就是靠 `git stash` 比对基线，才确认 `selftest_layering`/`selftest.py` 的失败与本次无关。

**把 `/tmp/baseline-before.txt` 里的汇总（每个文件最后一行）贴进 `031-core-report.md`**，不用贴全文。

### 阶段 C — 切卡语义那 18 个（一行 import）

在 `brain-mcp/domains/execution/kanban_tools.py` 的 import 段之后加：

```python
# ★ 卡语义后端切换（ADR 0110）。默认仍走 Hermes；置 OC_CARD_BACKEND=backlog 才切。
if os.environ.get("OC_CARD_BACKEND") == "backlog":
    from kanban_backlog_facade import *   # noqa: F403,E402 —— 卡语义 18 个
```

放在**文件末尾**（所有 `def` 之后），否则会被后面的同名 `def` 覆盖回去。

```bash
OC_CARD_BACKEND=backlog bash -c 'while read f; do echo "== $f"; python3 "$f" 2>&1 | tail -3; done < /tmp/kanban-tests.txt' | tee /tmp/after-C.txt
diff <(grep -E '^(==|.*passed|.*FAIL)' /tmp/baseline-before.txt) <(grep -E '^(==|.*passed|.*FAIL)' /tmp/after-C.txt)
```

**怎么算成功**：diff 只在**卡语义**相关断言上有差异，且差异是可解释的（见 §4 三处必然差别）。

**怎么算失败**：run 语义（`signal`/`check_run`/`active_runs`/`closed_runs`/`emit_event`）或身份/审计相关的测试变红——那说明 facade 越界了，**立刻 `unset OC_CARD_BACKEND` 回滚**并写报告。

### 阶段 D — 混合那 9 个（真正的工作量，不是复制粘贴）

**分堆表在 briefs 附录 B。** 这 9 个函数一次调用里同时做「卡状态迁移」和「run 守卫」，必须改成两段式：

```python
# 模式：先在 oc.db 判 run，再写卡。顺序反了就是并发 bug（法则 2）。
v = work_lease.verify(board, card_id, holder, run_id)
if not v["ok"]:
    return {"error": v["reason"]}          # 迟到的 complete 在这里被拒
kanban_backlog_facade.set_status(card_id, "done", board=board)
```

按调用点密度从高到低做，每改一个跑一次 `/tmp/kanban-tests.txt`：

| 函数 | 调用点 | run 那半 | 卡那半 |
|---|---:|---|---|
| `complete` | **17** | 校验 `expected_run_id`（**迟到的 complete 必须被拒**） | `set_status(..., "done")` |
| `block` | 7 | 待人项入 pending | `set_status(..., "blocked")` |
| `attachment_get` | 6 | — | Backlog 有 `assets/`，**需先核对够不够用** |
| `cancel` | 4 | 关 run（`current_run_id→NULL`） | 卡归档 |
| `board_digest` | 4 | 事件游标 | 板快照 |
| `card_observation` | 3 | 最新事件游标 | 卡正文 |
| `awaiting_hand_multi` | 3 | `run_id` + 等待判定 | running 卡列表 |
| `unblock` | 2 | 清 pending | `set_status` + 重算 ready |
| `awaiting_hand` | 2 | 同 multi | 同 multi |

⚠️ **`work_lease.verify` 只读不续租**——别顺手加续租。挂死的手靠反复重试就能永久占住租约，别的手永远接不了管。

### 阶段 E — 拆补偿层（换完才能拆，别提前）

briefs **附录 A** 有清单，每条都有 `file:line` 和它 docstring 里的原话。约 368 行可删：

- `workitem_boards.live_boards()` —— 伤口（Hermes 没有删板原语）消失了。⚠️ **它有 6 处调用方**，删要一并改
- `kanban_export.py` —— 卡本身就是 markdown，备份缺口自动消失。⚠️ 它**零 Python 生产消费者**，删前先确认不是脚本/cron 调起的
- ❌ **`pending.py` 要留** —— 它治的是「座舱能力与执行体无关」，与谁当看板无关

**动工纪律**：每删一条，**先在 commit message 里引它 docstring 的原话**，说明伤口已消失。不要静默删除——那些自述是下一个人判断「这是绷带还是必需品」的唯一依据。

## 4. 三处必然的语义差别（读到别当 bug）

1. **`db_path` / `conn` 参数被忽略。** 它们是 Hermes 的**连接**语义（ADR 0097 W5 的连接复用优化）。新后端没有"连接"：读是解析文件、写是起进程。参数保留只为签名兼容，**不是没实现**。`open_connection` 这个抽象整个消失。
2. **`board` 从 slug 变成 `"<project>/<unit>"`。** 形状错就抛，**不猜默认 project**——猜会把"写错板名"变成"静默写到别的项目里"。
3. **`ready` / `archived` 是算出来的，不是存出来的。** Backlog 的 `config.yml` 里只存 `Triage/To Do/In Progress/Blocked/Done`；`ready` 由 DAG 算（依赖全终态的 To Do），`archived` 是"在归档目录里"。

另有两个函数**明确不实现并抛 `NotImplementedError`**：

- `comment` —— 已被四条边取代（进展→`NOTES` 原生 append、发现→`FINDING` append-only）
- `comments_since` —— 它是外环 reconcile 的**消费游标**，属 run 语义（→ `oc.db` OUTBOX），放进卡语义后端会造出第二套事件源

## 5. `hermes-webui`：不动它 ★

> **创始人 2026-08-11 明确：不是退役 hermes-webui，只是不再用它的 kanban；页面先留着。**

所以本单**不碰** `docker-compose.yml` 的 `hermes-webui` 段：不停容器、不改镜像、不动 `127.0.0.1:8787`、不动 `./hermes-home:/home/hermeswebui/.hermes` 这个挂载。

**它会变成什么**：它读的是 Hermes 的 `kanban.db`（经 `hermes-home` 卷）。切换之后——

- **存量 Hermes 板上的卡**：照常显示，能看能点，跟今天一样
- **新落在 Backlog 的卡**：**不会出现在那个页面上**

⚠️ **这是预期行为，不是故障。** 请在报告里确认你看到的是这个现象，而不是"webui 挂了"。

**新卡的人面在座舱**（`cockpit/web` 的 `BoardView`），它走 Brain 的投影契约，已经加了 `lease` 列（holder + 剩余秒数）——这一列 Backlog 和 Hermes 都给不了，只能由 `oc.db` 出。座舱侧的投影重指是阶段 C/D 的自然结果，前端**一行不用改**（契约 `cockpit/contract/board.ts` 没动过形状，只加了字段）。

**如果你希望页面上有提示**：可以在 webui 前面挂一句横幅说明"此页为存量 Hermes 板"。**这是可选的，不做也不影响正确性**——但如果不做，请确保知道这事的人不止你一个。

## 6. 怎么算这一单成功

- 阶段 A 四个选测全绿
- 阶段 C 之后 diff 只剩可解释的卡语义差异
- 阶段 D 之后 `/tmp/kanban-tests.txt` 的结果**不差于基线**（`diff` 干净，或差异逐条有解释）
- 一张真卡端到端跑通：`/do` 拆图 → 两只手并发领取 → 一只崩溃 → 另一只 reclaim → 迟到的 complete 被拒 → 关单产出 FINDING 分流清单
- `hermes-webui` 页面仍可访问，且你确认"新卡不出现"是预期而非故障

## 7. 怎么算失败（失败时请额外贴什么）

| 症状 | 额外贴 |
|---|---|
| 阶段 A 某个选测红 | 失败断言那一行 + 前后 20 行；`$OC_BACKLOG_BIN --version` |
| 阶段 C 后 run 语义测试变红 | 变红的文件名 + 断言；说明 facade 越界了 |
| `backlog` 调用失败 | 失败命令 + 退出码 + stderr 末 20 行；`echo $BACKLOG_CWD` |
| 卡落在了意外的位置 | `find <center>/memory -name '*.md' -newer /tmp/kanban-tests.txt | head` |

日志纪律：只贴最小可诊断片段；token/密码/cookie/`.env` **一律打码**；已泄漏的**先轮换再说**。

## 8. 已知风险 / 不可逆动作

| 风险 | 说明与护栏 |
|---|---|
| **单写者不变式一旦破，直接读就不安全** | 上游写卡是 `Bun.write` **就地写、非 tmp+rename**，所以它自己要靠重试兜半截读。我们靠 **Brain 单写 + 进程内串行**关掉这个风险。**任何让手绕过 Brain 直接改 `.md` 的做法都会把它带回来。** |
| **`.locks/` 不是定序点** | 它按 task 粒度用 `proper-lockfile`，挡"同时写坏一个文件"，**挡不住"两只手都以为领到了同一张卡"**。定序永远是 `oc.db` 的 `BEGIN IMMEDIATE`。**别看到 `.locks/` 就以为并发解决了**——这是本单最容易踩的坑 |
| **阶段 E 提前做 = 打断在跑的系统** | 旧五文种模板与补偿层**现在还被活着的 Hermes 路径用**。必须在 C/D 之后 |
| **镜像 +97MB** | Backlog 静态二进制。要写进部署清单。**但核心机不需要 Node 运行时** |
| **解析契约归我们了** | 上游改 frontmatter 形状我们会**静默读错**（已踩过一次：列表有内联与 block 两种形式，只认内联的解析器对"有依赖的卡"静默返回 `None`）。护栏是 `backlog_backend.reconcile()`——**每次升级 Backlog 跑一次**，不是每次调用跑 |
| 不可逆动作 | 阶段 E 的删除。**其余全部可回滚**：`unset OC_CARD_BACKEND` 即回到 Hermes |

## 9. 球在谁那

写完 `031-core-report.md`，`status` 取 `in-progress`（还在做）/ `needs-dev`（要我改）/ `done`（本单关闭）。

**建议按阶段分多条报告**（A 一条、C 一条、D/E 一条），别攒到最后——阶段 B 的基线一旦丢了就补不回来了。
