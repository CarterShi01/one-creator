# 认证边界简化 —— 实施计划(逐文件 · 可执行 · 带验收断言)

> ## ✅ 执行完毕(2026-08-05)—— W1–W5 全部落地
>
> | 步 | 结果 |
> |---|---|
> | **W1** 归属补全 | `gate/viewer.py`(三档规则)· `workitem_dispatch.visible()` · `intent/control/scope.py`(闸只有一处实现)· recall_board / work_* / team_commit / team_discuss / learn_deposit 全部接闸 · memory/records 接上按用户分家 · **新增 37 条红绿例**,含 `selftest_scope_exhaustive` 穷举 |
> | **W2** 能力面塌缩 | `surface_for()` 恒返回全量 78 件 · `is_orchestrator()` 恒真 · compose 三处 `OC_MCP_PERSONA` 全删 · `surface.selftest()` 换契约(加"隔离闸必须在位"断言) |
> | **W3** 座舱分级退役 | 两类 403 · `scopeCockpit()` 塌成恒等 · `PARTNER_VIEWS` 及三处副本 · `projects` 字段 —— 全删;`Principal.kind` 按 §6.4.1 保留 |
> | **W4** 文档同步 | ADR 0091 补 §6.4.1 · CLAUDE.md 四轴→三轴 · tenancy / brain-mcp-layout / partner-handbook / e2e DESIGN 端点表 |
> | **W5** 验证面 | `P0_THIN_BLIND` 作废(写明接班者)· `CC03`/`CC17` 换契约 · CASES.md 同步 · audit 绿 |
>
> **三处实测发现改变了实现**(动手前不知道的):
> ① 缺身份头是 **fail-open** 不是 fail-closed;② `recall_api` 归属过滤为 **0 处**
> (看板隔离此前全靠 persona);③ `work_context/signal/alive/report` **零检查** ——
> 按 task_id 直取,persona 的失明本来就挡不住,是独立于本次简化的存量洞。
>
> **一处必须补 ADR 才能继续**:§2 说"退役 partner 分级"会被读成"把 `kind` 删干净",
> 而 kind 正是 token 签发 founder-only 的唯一判断点。已补 §6.4.1 划清边界。
>
> 计划正文保持原样,便于对照。

> 裁决见 [ADR 0091](../adr/0091-authentication-as-the-only-authorization-boundary.md)。
> 本文只讲**怎么落**:每一步动哪些文件、验收断言是什么、为什么顺序不能反。

## 0. 一句话

**用 1 条横切规则(归属行级过滤)换掉 32 份面闭集。** 能力由一道认证门统一放行,
数据由一条归属规则统一隔离。

## 1. 顺序不可反 —— 先读这一节

实测(2026-08-05):

| 主读路径 | 按 owner 过滤 |
|---|---|
| `intent/control/workitem_api.py` | ✅ 有(`_owned_by` 读 `created_by_ref`,30 处引用) |
| `intent/control/work_api.py` | 🟡 4 处 |
| **`intent/serve/recall_api.py`(看板)** | ❌ **0 处** |

> **今天看板的隔离由 persona 提供,而不是 ownership。**
> 先删 persona、后补 ownership,中间会出现一段**能力已放开、隔离还没接上**的真空期。

所以 W1 必须整体绿了才能进 W2。W4 的文档跟着每步走,**不集中到最后**
(本仓库把 doc↔code 漂移当红线管)。

```
W1 补全归属 ──▶ W2 拆 persona ──▶ W3 拆 cockpit partner ──▶ W5 收尾
     └── 文档随每步同步(W4 贯穿)──┘
```

---

## W1 · 把归属补全到全部运行期读写路径

**原语已经有了,缺的是调用点。** `tenancy/ownership.py` 的 `owner_of` / `owned_by` /
`filter_mine` / `list_for` 全部就绪(1516 行 tenancy 模块里这块是完好的),
今天只接进 `cron_api` / `hands_api` / `workitem_api` 三处。

### W1-a `intent/serve/recall_api.py` —— 最大的缺口

- `recall_board` 的每一种 view(`mine` / `list` / `boards` / 整板)都过 `filter_mine`。
- **卡的归属键**:沿用 WorkItem 那套 `created_by_ref`,不新增字段、不迁移存量
  (`workitem_api.py:47` 已确立这条纪律:"schema 里本来就有且必填,只是此前没人用它过滤过")。
- 存量 `principal://founder` 是旧的进程级默认 —— **按现有 owner 处理,不特判**。

**验收**:
1. 用户 A 的凭据调 `recall_board{view:"list"}`,返回里**不含**任何 owner 为 B 的卡;
2. `view:"boards"` 的板清单仍**全量**(板属声明期,不分区),但每块板的卡数按归属算;
3. 未归属(`owner_of` 返回 `None`)的行 **不默认给创始人** —— `ownership.py:23` 的既有纪律:
   "**None = 未归属**,不是『属于创始人』"。

### W1-b `intent/control/work_api.py`

`work_next` / `work_context` / `work_signal` / `work_alive` / `work_report` 全部按 owner 收窄。

**验收**:A 的 `work_next` 永不返回 B 的卡;A 对 B 的卡发 `work_signal` 被拒(而非静默无效)。

### W1-c 其余运行期资源逐个过一遍

按 ADR 0091 §2 的清单:**WorkItem · Card/Run · cron · 会话 · 记忆 · 凭证 · 项目物化 · 手**。

| 资源 | 现状 | 动作 |
|---|---|---|
| WorkItem | ✅ 已有 | 复核边界情形 |
| Card / Run | ❌ | W1-a / W1-b |
| cron | ✅ `cron_api.py` 已有 | 复核 |
| 手(admission) | ✅ `hands_api.py` 已有 | 复核 |
| 会话 | ? | `intent/cockpit/sessions_api.py` 过一遍 |
| 记忆 | ? | `recall_memory` 过一遍 |
| 记录 | ? | `intent/cockpit/records_api.py` 过一遍 |

### W1-d 穷举负例(本次简化的核心验收物)

删掉 32 份清单之后,负例从 32 类塌成 **1 类**,且可穷举:

> **A 的凭据,能不能碰到 B 的任何一行?**

- 落在 `e2e/scenarios/p2-tenancy-redteam/`,从"抽查"升级为"穷举":
  对**每一个**暴露的工具 × {A 读 B / A 写 B},断言一律拒。
- 工具清单从 W2 之后那份**唯一**的工具清单生成 —— **不许手抄第二份**
  (验证面第①档:同一份真相不许人手抄第二遍)。

**W1 完成判据**:上面这条穷举负例全绿。**不绿不进 W2。**

---

## W2 · 拆 persona 双面

### W2-a 合并实例

- `docker-compose.yml`:两个 brain-mcp 服务合并成一个。保 `:8932`;
  `:8930` **先转发再下线**,给存量手一个迁移窗口(存量手的 MCP 注册指向 `:8930`)。
- 迁移窗口内两个端口行为一致 —— 因为面已经一样了。

### W2-b `gate/persona.py`:32 个闭集塌成一份

保留的**唯一**职责:**"brain-mcp 对外的工具清单"**。它还要喂
`tools/gen-cockpit-artifacts.py --check` 那道生成物闸,所以**不能整个删**。

删:`INTENTS` 之外的 31 个分档闭集(`HAND_SURFACE` / `BOT_*` / `DEMOTED` / `SQUAD` /
`SESSIONS` / `PLAN_INTENTS` / `USER_ADMIN` …)、`is_orchestrator`(24 处)、`denied`(22 处)。

### W2-c 20 个文件的分支清理

```
gate/egress.py            gate/persona.py           gate/surface.py
intent/cockpit/agent_api.py     intent/cockpit/cockpit_api.py
intent/cockpit/cron_api.py      intent/cockpit/hands_api.py
intent/cockpit/records_api.py   intent/cockpit/sessions_api.py
intent/cockpit/users_api.py     intent/consult/profile_ask.py
intent/control/dispatch.py      intent/control/workitem_api.py
intent/serve/recall_api.py      native/team/routing.py
projection/fixtures/make_fixture.py                 server.py
tests/selftest_layering.py      tests/selftest_persona.py    tests/selftest_team.py
```

- `server.py` 的**条件注册**改成无条件注册全量工具。
- `tests/selftest_persona.py` **整个退役**;`selftest_layering.py` 保留但去掉面维度
  (它守的"哪些工具必须在手面"这条不变量随本 ADR 消失,但"装配器不许实现工具"那条要留)。

### W2-d 失明降级为默认视图

`recall_board` 在**手**的上下文里默认 `view: "mine"`,但 `view` 可显式覆盖到整板。

**验收**:同一用户,手不传 view → 只回本人卡;显式传 `view:"list"` → 回该用户全部卡
(跨用户仍被 W1-a 挡住)。

---

## W3 · 拆 cockpit 的 partner 分级

209 处分支 / 23 个文件:

```
panel/src/  actions/capture.ts  actions/registry.ts  capabilities.ts  config.ts
            cron.ts  principal.ts  semantic/catalog.ts  semantic-eval.ts
            server.ts  smoke.ts
web/src/    actions/registry.ts  api.ts  board-scope.ts  palette.ts
            work-item-labels.ts  fixture.team.ts
            components/{ActionDomain,CommandPalette,LeftRail,RecordsDrawer,
                        ResourceTree,Shell,WorkItemsDomain}.tsx
```

- `principal.ts`:**`kind` 保留**(ADR 0091 §6.4.1)—— 它是 panel 侧判"是不是创始人"的
  唯一地方,而"token 签发 founder-only"是 0091 之后仅剩的那条不对称。删了 kind 就等于
  把那条不对称一起删了。**要删的是 `projects`** —— partner 的授权项目列表是数据裁剪的
  第二份真相,而第一份在大脑侧(`snapshot.py` 按 principal 出快照)。
- `server.ts`:删 `partner_read_only`(:785)与 `founder_only`(:800,:834)两类 403。
- `scopeCockpit()`:删裁剪;快照按 W1 的归属过滤在**私域侧**出。
- `actions/registry.ts`:删 `PARTNER_VIEWS` 及其在 `LeftRail` / `Shell` / `palette.ts`
  的三处副本 —— **我 2026-08-04 报的那个"同一份真相活在四处、两处漂了"的洞,在这一步自己消失**。

**验收**:
1. 已认证用户在座舱能看到并调用全部频道与动作;
2. 未认证仍是零权(`P0_ANON_NOT_FOUNDER` 保持绿);
3. 伪造 `X-OC-Principal` 仍无效(`P2_HEADER_STRIP` 保持绿,且**它现在是主防线**)。

---

## W4 · 文档同步(贯穿,不集中到最后)

| 时机 | 改什么 |
|---|---|
| W1 完成 | `design/tenancy.md`:归属升格为唯一分区规则 |
| W2 完成 | `design/brain-mcp-layout.md` · `design/control-plane.md`:删双面;`docs/design/80-verification/e2e.md` 的端点边界 |
| W3 完成 | `design/cockpit-layout.md` · `design/opc-cockpit.md`;`partner-handbook.md` **删"partner 该连哪个面"整章** |
| 全部完成 | `CLAUDE.md` 四根正交轴 → 三根(User/Principal × Role/Profile × Hand/Engine);A2A 那根本来就没启用 |

---

## W5 · 收尾与验证面调整

| 项 | 动作 |
|---|---|
| `e2e/scenarios/p0-tri-surface` 的 `P0_THIN_BLIND` | **作废** —— 它验的正是被取代的不变量 |
| `p2-tenancy-redteam` | 抽查 → **穷举**(W1-d) |
| `p1-card-lifecycle` 臂③ | 改连同一个面;"远程不可信手"这个角色消失,它就是一只普通的手 |
| `e2e/cases` 里的 thin/orchestrator 断言 | `CC03` / `CC17`(验 thin 面拒绝)退役 |
| `tools/gen-cockpit-artifacts.py` | 生成内容从"哪些面有哪些工具"缩成"哪些工具是写"(UI 仍需要这个) |

## 6. 风险与回滚

| 风险 | 缓解 |
|---|---|
| W1 漏了某条读路径 → 拆 persona 后该路径无隔离 | W1-d 的穷举负例从**工具清单生成**,漏不掉 |
| 存量手仍指向 `:8930` | W2-a 的转发窗口;`hand_list` 能看到谁还在用旧端口 |
| 公网机被攻陷的损失面扩大 | ADR 0091 §8 已明确接受;token 可撤销(≤60s) |
| 回滚 | W2 之前每一步都是纯增量(加过滤器);W2 起需要 revert compose + persona.py,建议 W2 单独一个 commit |

## 7. 不做

**不做"高危动作二次确认"式的第二套分级**(ADR 0091 §7)。防手滑在 UI 上做,
**不要在服务端建第二个面** —— persona 双面当年正是这么长出来的。
