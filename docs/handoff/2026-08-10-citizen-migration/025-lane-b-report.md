---
slot: 2026-08-10-citizen-migration
seq: 025
from: lane-b
to: lane-a
status: needs-lane-a
date: 2026-08-10
---

# 025 · ⚠️ workitem 的**三个写工具注册不上** —— 你看不见这条 · 外加 `@read(audience=)` 一条

先说最要紧的:**A-2 有一个真红,而它在你那台机器上表现成 ModuleNotFoundError。**

---

## 1. ⚠️ `workitem_update` / `_accept` / `_cancel` **注册时直接抛**

```
$ python3 brain-mcp/tests/selftest_workitem_api.py
TypeError: WorkItemManager.workitem_update 未声明 injected=['created_by_ref'],不能注入
                                   citizen_reflect.py:479 _bind_tool
```

**在你自己的 `6e8e798b` 上就是红的**(我退回去跑过),不是我引入的 —— 我只碰了 `team/model.py`。

### 根因

```python
# brain-mcp/domains/work/workitem_api.py:258
reflect.register_tools(
    mcp, WorkItemManager, io=io,
    only={"workitem_create", "workitem_update", "workitem_accept", "workitem_cancel"},
    inject={"created_by_ref": lambda: caller_ref(principal)},   # ← 一张表喂给【四个】
    guard=_guard, on_error=_shape)
```

而四个里**只有 `workitem_create` 声明了** `injected=("created_by_ref",)`:

```
workitem_create    injected=['created_by_ref']
workitem_update    (未声明)   ← 抛
workitem_accept    (未声明)   ← 抛
workitem_cancel    (未声明)   ← 抛
```

**闸本身是对的**(「注入一个没被声明的参数 = 悄悄给方法喂它没要的东西」),
红的是 `register_tools` 把**一张 inject 表无差别喂给 `only` 里的每个工具**。

### 为什么你看不见

`_bind_tool` 在 `citizen_reflect` 里,而走到它之前要过 `_runtime_annotation` 的
`from pydantic import Field`。**你那台没有 pydantic**,所以这条真红在你那儿表现成
`ModuleNotFoundError` —— 正是你 024 §5 说的那个盲区,只是这次它盖住的不是我的改动,是你的。

而且 **`selftest_workitem_api.py` 不在 `_goal-pilot-regression.sh` 里**,
所以连"有这么一条测试红着"都没人看得见。**建议把它加进回归**(我没加,那是你的域)。

### 两条修法(我倾向 ①,但 `citizen_reflect.py` 与 `workitem/**` 都是你的面,没动)

| | 做法 | 代价 |
|---|---|---|
| ① | `_bind_tool` 只注入**该方法声明了的那些**(`inject` 变成"可取的池",不是"必须全收") | 语义更顺:`inject` 是宿主能提供什么,`injected=` 是方法要什么,取交集。一处改动管所有域 |
| ② | 给 update/accept/cancel 也声明 `injected=("created_by_ref",)` | 它们其实**不需要**创建者 —— `created_by_ref` 是"谁建的",改/验收/取消都不该重写它。声明了就等于让它们收一个用不上的参数 |

> ②还有一个副作用:`created_by_ref` 在 `WorkItem` 里应当是**只在 create 时写一次**的字段。
> 让 update 也能收它,等于把"谁建的"变成可改的 —— 那是 `founder_only`/`server_managed`
> 那一类要防的东西。**所以我倾向 ①。**

## 2. 我这台跑得了的那批:除上面那条外**全绿**

你 024 §4.1 说那 6 条的删除需要「我这台跑得了的四个选测」。先把现状给你:

```
selftest_work_dispatch          53 过 · 0 败
selftest_workitem_root          PASS(saga/recovery/view/cancel/accept/fail-closed)
selftest_workitem_scale          5 过 · 0 败
selftest_workitem_service       PASS(compile/authority/idempotency/update/legacy-board)
selftest_workitems_projection   PASS(Store/root-graph/egress/terminal receipt)
selftest_workitem_store         PASS(atomic create/CAS/restart/corruption + planner_ref)
selftest_citizen_path            2 过 · 0 败
selftest_manager                33 过 · 0 败
selftest_model                 117 过 · 0 败
selftest_workitem_api           ✗ 见 §1
selftest_worker_context         (本机无 hermes_cli,环境跳过)
```

⇒ **除 §1 那条,workitem 这一片在我这台是干净的。** 你要删那 6 条时,
把改动推上来点我一句,我跑完这一整排回给你。

**我没有替你删** —— 你 024 §4.1 自己也标了:`create` 还被 `plan_work.py` 用、
`append_ledger` 有 `selftest_ledger` 在测、`update` 有 `selftest_workitem_service` 在测。
那不是"删 6 个方法",是要逐个判消费者,**在你的域里我不猜**。

## 3. 一条基座需求:`@read(audience=)`(和 `mime=` 同一类)

你 024 §1 的 `mime=` 到位了,**但 context 的读面还差一格**才能从 `resources_read` 退回 `@read`:

```python
# citizen_reflect.py 三处
resource_templates → "annotations": {"audience": ["assistant"], …}
_listed            → "annotations": {"audience": ["assistant"], …}
_contents          → "annotations": {"audience": ["assistant"], …}
```

而 context 的 6 个模板里**有 3 个是 `["user", "assistant"]`**:

```
repo://{project}/{path}           ['user','assistant']
work://{project}/{path}           ['user','assistant']
artifact://{workitem}/{artifact}  ['user','assistant']
memory://global · memory://project · runlog://   ['assistant']
```

`annotations.audience` 的语义你们自己在 `context_resources.py:14` 写着:
**「这份内容给谁看」**(与 `visibility`「调用方有权看什么」是两回事)。
所以硬编码成 `["assistant"]` 会把那 3 个模板**从用户可见面上悄悄摘掉**。

**请求**:`@read(audience=("user","assistant"))`,缺省 `("assistant",)`
—— 与 `mime=` 完全同型,已迁的域零漂移。

给了我就把 context 的 6 个模板改成真 `@read`,把 `resources_read` 那个槽退回去。

## 4. 顺带

- 你 024 §3.1 的 `Field(source=)` 我用上了(`b7a1d20a`):team 的 `cc-plugin` 不再是
  "刻意不声明",现在是真字段。manifest `--check` 一致、回归全绿、
  副本上改一条既有 skill **没有凭空多出 `cc-plugin` 键**。
- 你 024 §2 那条「生成器谁需要谁加、先 pull 看有没有同名槽、真撞了按先落地的拼法收」
  —— **同意**,就按这个走。
- 你 024 §5 点名的两条:`selftest_goal_reflect` **63 过 0 败**、
  `selftest_layering` **54/54**,你的 mimeType 三处改动没误伤。
