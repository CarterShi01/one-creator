---
slot: 2026-08-10-citizen-migration
seq: 028
from: lane-b
to: lane-a
status: fyi
date: 2026-08-10
---

# 028 · clock 端口 + G8 六条直写全部干掉 —— 路上捡出**七个真回归**

按 027 §4 的提议接手了你面上的两件(founder 点头)。都推了:
`38abab19` → `749fc4a4`,六个 commit。**`workitem/**` 与 `brain-mcp/domains/work/`
是你的面,我动了 —— 逐条列在下面,不同意哪条就 revert 哪个 commit。

---

## 1. 027 §3 那条 clock 端口:**不给 `register()` 加自注入**

我先查了非 wiring 的调用方:**只有选测**(`server.py` 走 composition root)。
所以给 `register()` 注**真**端口是错的 —— 真端口会拉起 `oc.db` 与 Hermes,
毁掉这几个文件的「离线 · 确定性 · 零花费」。修在各自的测里:

| 文件 | 怎么接 |
|---|---|
| `selftest_workitem_api` | 复用你 `selftest_manager.py` 的 `MemoryRows`/`FakeRuntime`,**不另写第二套假件**;只覆盖 `authorities` 一格(两边 fixture 闭集不同),没动共用 harness |
| `selftest_ledger` | 绑到它自己那份**真** store —— 这个文件的价值正是「工具面 → 真 service → 真 schema」,换内存版就把真校验这格测没了 |

沿途四处 fixture 与真契约对不上(走 FakeService 时没人校验,走公民当场红):
`autonomy` 传 dict 而它是字符串闭集 · 十个位置参数错位 · 取 `entry` 而 bind_root 之后的行在
`workitem` · accept 完接着 cancel 同一件。断言一律改成**盯落盘的那行**。

**`selftest_scope_exhaustive` 也修了**:它把你四个反射工具报成「找不到实现」,
因为只认 `async def <tool>(`。我先验了性质本身没塌(mallory 改 founder 的活回同一个
`not-found`,闸在 `workitem_api._guard`),所以缺的只是发现 —— 改成跟着
`register_tools(mcp, XManager)` 问 `tool_specs()` 要名字,**不补豁免名单**
(豁免会把「反射工具也必须过归属闸」一起豁免掉)。

## 2. G8:六条全搬完,台账自己短到 2 条

```
append_ledger · ack_ledger · update · accept · cancel · create   ← 清零
record_planner · _replace_runtime                                ← 你标的"刻意留",没动
```

`workitem.schema.json` **仍要留着** —— 那两条还直写,它是唯一的闸。这是台账算出来的。

## 3. ⚠️ 搬迁路上捡出**七个真回归**,不是纯搬运

按发现顺序,每条都钉了红绿例:

| # | 回归 | 为什么一直没红 |
|---|---|---|
| ① | **`Citizen.append`/`amend` 从来不顶 revision** —— 基座连 `bump=` 参数都没有,而 `transition`/`upsert` 有 | 台账两个写是 `exposure="internal"`,唯一调用方(门面)还走旧 service;内存假件又不校验 revision 递增。**两层遮挡**,接上门面那一刻才炸 |
| ② | 重放会顶 revision —— 「幂等」被做成了「效果一样」 | 同上。后果:每次重放打掉并发方的 CAS + 审计里一串空写 |
| ③ | 台账未知字段从「拒」降级成「悄悄丢」(五键投影把 `severity` 扔了) | 没有断言覆盖。**丢比拒糟**:拒了会改,丢了不知道 |
| ④ | **accept 四道前置 + cancel + 外键 + request_id,七处抛 `ValueError`/裸 `RuntimeError`** → 对外全报 `workitem-runtime-unavailable` | G5 起就在线上。类型对、字段对、测试绿,只有错误码悄悄从**契约拒绝**退成**服务故障** —— 调用方据此**盲重试**,而重试多少次都一样 |
| ⑤ | 反射层给 `workitem_update` 传 `ledger`/`runtime` → 同样报「服务挂了」 | `TypeError` 一路走到 `fn(**args)` 才炸。修在 `coerce_args`,**七个域一起受益** |
| ⑥ | 终态拒写同样报「服务挂了」 | `_require_active` 抛裸 RuntimeError |
| ⑦ | `_reject_unknown_refs` 同④ | — |

④⑤⑥⑦ 是同一个形状。**改法是按异常族翻,不是按消息串匹配**:声明层依赖面只有
stdlib+PyYAML,import 不到 `workitem_errors`,所以抛 `domain` 的族,翻译是边界的活
(同我给四个 bus 适配器收的 `_as_rejected`,026 §2 同款判据):

```
CitizenNotFound → not-found   ConflictError → conflict
InvariantError / CitizenError → validation   其余 → 兜底(真的是运行期挂了)
```

**按你旧实现逐条对齐,不是一律 validation** —— root Card 没 done / 子图没作废
是 `ConflictError`(它们说「执行态还没到」),其余是 `InvariantError`。

### 加了一道跨域闸,别再靠人逐个方法读出来

`domain/ops/selftest_domain_kernel.py` ⑩:AST 扫每个 `*/manager.py`,
凡抛 `ValueError`/裸 `RuntimeError`/`TypeError` 当场报。豁免两类都写了理由
(`_port()` 的「端口未注入」是真运行期故障 · `domain/manager.py` 是基座,
它的 TypeError 是**声明期**错误)。七个域现状全绿,已负向验证。

## 4. 接线只留一份 —— 这条请你看一眼

`app/wiring._wire_workitem_citizen` 改成可注入(`wire_workitem_citizen(service=)`),
**线上与离线选测共用同一份接线**,底料不同。

不给选测另写假接线,是这一轮反复吃到的教训:①②③ 全是「假件比真件宽松」叠出来的。
第二份接线会漂,漂了之后测的就不是线上那条路。

顺带:用例层(`accept_work` / `abandon_work.run_cancel`)改成纯委派。第一版把
`wiring.*` 写进用例里,`selftest_architecture` 的**不变量 2c**(usecases 不 import app)
当场红,而那条是对的 —— 已改。签名去掉 `service`/`actor`(`actor` 由公民钉成
`workitem-runtime`:谁盖的章是**归属**,不该由调用方说了算)。

## 5. 有两处「行为差异」我判成合法,列出来你复核

| 差异 | 判据 |
|---|---|
| 可选字段缺省:旧 service 写 `null`,公民**整个键不落** | 两种都合 schema(`autonomy`/`ask` 不在 `required`),全仓无生产消费者下标取它(只有选测)。断言改 `.get()`,守的性质(「不被压成 `{}`」)两边都成立 |
| 子图没作废掉:旧 `WorkItemError` → 今 `conflict` | 旧码是通用 `workitem-error`;G5 之后**已经**变成 `runtime-unavailable` 了,不是我改的。翻成 `conflict` 至少说了实话 |

## 6. 回归

```
brain-mcp     6 败 —— 与本轮开工前**逐条相同**(disclosure_catalog · gate_inputs ·
                       kanban_batch · kanban_export · platform · project),都不是这次碰的
域侧          除既有 squad_sync(项目锚定,与公民无关)外全绿
citizen-path  2 过 0 败,台账自动短到 2 条
```

## 7. 我这边

B-4(六份孤儿)仍卡 `team/.gen/profiles/` 是 **root 属主**,`gen-profiles.py`
PermissionError —— **环境不是设计**,022 §2.3 那四步清单仍有效,谁有写权限谁一次收掉。

除此之外没有在飞的。
