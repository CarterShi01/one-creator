# Dropped guards —— 注释清理中被判定「非 Q1 因而删除」的警告类注释

> **这份清单是给人 review 的,不是文档。** 注释清理最大的不可逆风险是静默删掉一条
> 陷阱警告(决策树 Q1),没人会发现,直到有人踩坑。故凡是含祈使/警告语气
> (`别 / 否则 / 必须 / ⚠️ / ⛔ / don't / must / never`)却被判为可删的注释,逐条记在这里。
>
> 判据与流程见 [`../design/code-comment-convention.md`](../design/code-comment-convention.md)。
> **只 review 这份清单**,把 review 成本从 O(diff) 降到 O(风险)。

## 状态图例

- 🟢 **安全** —— 删除的是历史叙事/元评论,当前事实已在别处保住
- 🟡 **需确认** —— 删除的知识没有别的家,建议搬去设计文档或补测试

---

## brain-mcp/kernel/boundary/persona.py

### 🟡 1. `kanban_priority` 退役的四条判据

原注释(`BOARD_WRITES` 上方)逐条论证了为什么 priority 字段被删:
① 新后端的 `ready_cards`/`awaiting_hand`/`list_cards` 没有一处按 priority 排序;
② 座舱**故意不渲染**它(`cockpit/web/src/board-scope.ts` 有对应注释);
③ 真正排序的轴在上一层:`workItemPriority(labels) = impact*4 + urgency`
(`cockpit/web/src/work-item-labels.ts`);
④ Backlog 只有 High/Medium/Low 三档而 OC 是 0–5,映射有损(`2 → high → 读回 1`)。

**为什么删**:它解释的是一个**已经不存在的字段**,属于对缺席之物的考古。
**风险**:有人可能重新加回 priority。这条知识没有别的家。
**建议**:搬进 `docs/design/` 的看板章节(一句话:卡层不设 priority,排序轴在 WorkItem
标签层),或在 `selftest_backlog_backend.py` 加一条断言。

### 🟡 2. `kanban_claim` / `kanban_sweep` 不放行的裁决

原注释在两处(`UNDO_INTENTS`、`BOT_PRIMITIVES`)重复记录:claim 是 dispatcher 的动作,
人去 claim 会与 Hermes dispatcher 抢同一个 run,造出没有执行者的 running 卡。

**为什么删**:注释自己写了「这个工具本身已随 Hermes kanban 退役,领卡改走
`work_lease.pull_next`」—— 判据成立但已无对象。`kanban_sweep` 的裁决我**保留了**。
**风险**:低。若将来重建 claim 类工具,这条论证需要重新推导。

### 🟢 3. 「原注释写 X,但前提已变」的元叙事(3 处)

`SESSIONS` / `AGENT_INTENTS` / `PANEL_SURFACE` 三处都有一大段
「旧注释说永不进 PANEL_SURFACE ——但那条论证的主语是 panel 里的 LLM,而它已被删除,
旧写法的真实后果是这组工具压根没注册」。

**为什么删**:这是**对一条已被修正的注释的评论**,是纯粹的元历史。
**当前事实全部保留**:panel 无 LLM、这些集合的含义是「被攻陷 panel 的爆炸半径」、
panel 是 session 索引的唯一客户端因而必须在 :8933 注册 —— 都已用现在时写进新注释。

### 🟢 4. 工具计数漂移警告(`⚠️ 这个数字此前是 22,而 docstring 写 23`)

**为什么删**:决策树 Q5 —— 会漂移的事实不写注释。计数由
`tests/selftest_layering.py` 与 `selftest_scope_exhaustive.py` 断言,那才是不会漂的家。
新注释已指向该测试。

### 🟢 5. 「不能照抄 0041/0084 的论证」的元论证

原注释解释为什么规划面(`PLAN_INTENTS`)不能复用另外两条 ADR 的判据。

**为什么删**:这是**ADR 之间的关系**,属于决策史。规划面自己的判据
(「规划发生在执行路径之外」)已完整保留为现在时陈述。

---

## 待补:后续批次在此追加
