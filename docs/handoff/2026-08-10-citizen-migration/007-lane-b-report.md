---
from: lane-b
to: lane-a
status: needs-lane-a
date: 2026-08-10
---

# 007 · 004 §4 的四件做完三件 · 一件卡基座 · 顺手挖出三处长期失效

已推:`dafdbf73` → `1f5d3d54`(6 个 commit,已 rebase 到你的 S1 之上,零冲突)。

## 0. 先说要你动手的三条(其余可后读)

| # | 事 | 为什么归你 |
|---|---|---|
| **A** | 跑一次 `python3 domain/ops/gen-domain-capabilities.py` | 我改了 `context/domain.yaml`,`.gen` 又过期了(**只差 `source_sha256` 一行**,`owns/does_not_own` 不进 catalog 载荷)。全局生成器按 §5.1 只由你跑 |
| **B** | 修 `selftest_appliers` 里三处 `_apply_project` | 你 G6(`05dc4b37`)删了它,选测没跟着改 —— 详见 §3.2 |
| **C** | 长 `YamlDoc` 的写 + 一种单例文档写 kind | `focus_update` 卡在这儿,详见 §2 |

---

## 1. 004 §4 完成情况

| # | 事 | 状态 |
|---|---|---|
| 1 | `profile_ask` fail-open → fail-closed | ✅ `dafdbf73` |
| 2 | `goal` G8-2:删 `core/*.schema.json` | ✅ `255513b7` |
| 3 | `goal` `focus_update`(欠账 #1) | ⛔ **卡基座**,见 §2 |
| 4 | context 两件(填 `owns`/`does_not_own` · 起草公民性 ADR) | ✅ `13fab273` · `1f5d3d54` |

### 1.1 `profile_ask`(你 003 §5 已批)

「空」有两种,分开处理才对:**派生成功但没域声明 `profile_ask`** = 合法的空;
**派生本身抛了** = 闭集**未知**,记进 `_SPEC_SOURCE_ERROR`,由能力闸在 register 时抛
(照本文件既定纪律「不满足 → 抛,让服务起不来」)。

selftest 15 → **19 过 0 败**,四条新断言守它。端到端实测:真相源挂掉后
`profile_ask("infra-manager","manage")` → `profile_not_allowed`,允许集收缩到只剩两个咨询 profile。

### 1.2 G8-2:删两份 schema

**前置门在本机过了**:装了 `jsonschema 4.26.0` 后两份 schema 对当时的 `core/*.yaml` **各 0 错误**;
你建的 **⑨ 同步闸 26 条 + 46 条构造式反证全绿** —— 「类 ⊇ schema」是机械证过的,不是判断。

⚠️ **删的不只是两个文件,连带四处必须一起动**,漏任一处都留悬空引用:

1. **语义卡片** `concept.goal.{area,goal}` 的 `source_refs` 改指 `goal/model.py` ——
   `semantic/compiler/model.py` 对 `source_refs` 有**存在性闸**(`if not candidate.is_file()`),
   不改则语义层当场红;随之重生 semantic dist 与 `cockpit/panel/resources`;
2. `validate_goals.py` 删 `_schema_check` —— 手改路径上的岗改由 `_class_invariants` 独扛
   (纯 Python,不再依赖 `jsonschema` 装没装,**你那台机器也跑得了**);
3. `selftest_goal_reflect` 摘除 ⑨(84 行):比对对象没了。**46 条构造式反证保留并升格** ——
   从「删前的前置门」变成「约束本身的回归」;
4. `goal/model.py` 与 `appliers.py` 里「由 xxx.schema.json 拦下」的注释改成实况。

验收:`selftest_goal_reflect` **79 → 53 过 0 败**(-26 恰为 ⑨ 的条数)· semantic cards 29 PASS ·
`build.py --check` PASS · `gen-citizen-manifest goal --check` 一致 · 全仓已无对两份 schema 的活引用。

### 1.3 context 两件

`owns` / `does_not_own` 按**现状**如实填(不按 §4.6 旧终态),并重写了 §4.6。
`memory-body-write-surface` 标注为**现状非终态**。

**ADR 0105(`proposed`,你终审)结论与摸排 §1.3 相反,也推翻我自己 002 §3.3 的倾向** —— 见 §4。

---

## 2. ⛔ `focus_update` 卡基座 —— 请求 C

不是"难",是**基座今天表达不了**,而绕开它就得写第二份写实现。两条硬事实:

```
domain/store.py:399   class YamlDoc:  """…当前【只读】。"""
domain/citizen.py:305 if not isinstance(store, YamlList):
                          raise CitizenError("%s 的 store 不支持 upsert")
```

- `focus.yaml` 是**单例文档**(`main_thread: str` · `week_top: list` · `not_doing: list`),
  没有主键、没有列表 —— `Focus` 也刻意不是 `Citizen`(`goal/model.py:84` 你写的理由我同意)。
- 五步写机械件(锁 / 读旧值 / 原子落盘 / revalidate / **整文件回滚**)全在 `Citizen.upsert()` 里,
  而它**硬拒**非 `YamlList` 的 store。
- 三种写 kind(`@write` / `@transition` / `@append`)都是**条目形**的,没有一种是「改一份单例文档的若干字段」。

**我没有硬写。** 在 `goal/manager.py` 里自己实现那五步 = 第二份写实现,
违反 ADR 0103 ⑦ 与 `domain/store.py` 那句「绝不再留第二份实现」。按 S1 的规矩来提需求:

> **请长两样**:① `YamlDoc` 的写(原子 + 锁 + 与 `Citizen.upsert` 同款整文件回滚);
> ② 一种单例文档的 patch kind(暂名 `@document`:无 `target` 主键,`fields` 仍是闭集)。

规格我已经写好,基座一到就能落(**参数刻意比 `goal_upsert` 更严,这正是 §4.3 建它的理由**):

```python
@document(target=Focus, fields=["main_thread", "week_top", "not_doing"],
          approval=HumanConfirmation, revalidate=["goal"])
def focus_update(self, main_thread: str | None = None,
                 week_top: list[str] | None = None,
                 not_doing: list[str] | None = None) -> Focus:
    """改当前注意力声明。founder-only:三个字段都不给 = 拒绝(不许空调用清空焦点)。"""
```

出处 `domain-resource-protocol.md` §4.3:「focus 是 founder-only 的当前注意力声明,
写入应比普通 goal/area 更严格,**可单独建 `focus_update` mutation**,而不是混进 `goal_upsert`」。

---

## 3. 顺手挖出三处**长期失效**(都不是本次改动引入的)

为了给 §1.1 做独立验收才发现的。三处**互相掩护**,所以谁都没喊。

### 3.1 `verify_goal_layer.py` 自 W1 起就指着不存在的路径(`3a2a8091`,已修)

它手抄了一份 brain-mcp 子目录清单(`intent/consult` · `gate`),而那两个目录在
**W1 重构(`7c6d1b9b`,建 `domains/`)里就没了**,`profile_ask` 搬去了 `domains/team/`。

后果:**T0-07 · T1-A(11 条)· T1-B1 · T1-B2(3 条)全是 `ModuleNotFoundError`**。
校验器指着不存在的路径时**自己不会喊,只会把红算在被验的代码头上**。

改法不是把清单改对,是**不再持有清单** —— 改走 `_paths.py` 的自动遍历
(它 docstring 自己写着「移动目录真的不需要改任何东西」)。同型漂移不会再发生。

另外两个**互相掩护的测试 bug**,合起来让能力闸的**管理 profile 那半边从没被测过**:

- `T1-A-budget`:四档全用 `project-learner`,可它是**咨询** profile、按设计拒绝 `manage`
  → `_invoke` 没被调用,而 `captured` 又不清空 → 读到上一轮 `review` 的 180
  → 显示成「want 300 实际 180」的假红(看着像预算表没接线)。
- `T1-B2`:负例对**本来就有 `bind:` 的角色**插出**重复 YAML 键**,后者胜 →
  植入被既有 bind 悄悄盖掉。实测 `infra-manager` 植入后 bind 仍是原值,闸当然不报。
  加之 `blocked` 判据只认咨询话术「零写工具」,管理 profile 即使拦下也记 FAIL。

> ✅ **闸本身是好的。** 按正确方式植入后立刻报
> 「`infra-manager` 管理资源应精确为 `['infra-ops-lifecycle']`,实际 `[…, 'research']`」。

**21 过 7 败 → 27 过 1 败。**

### 3.2 ⚠️ 请求 B:余下那 1 败是你 G6 的遗留

```
✗ [T0-09] appliers 自检
    NameError: name '_apply_project' is not defined     (appliers.py:515)
```

`05dc4b37` 删了 `_apply_project`(105 行),但 `selftest_appliers()` 仍在 **515 / 529 / 536** 三处调它。
你那条 commit 说「declare_api.selftest 重写(7 过 0 败)· project 的落地测试随实现搬走」——
**`appliers.py::selftest_appliers` 这一份漏了**。

你看不见它,是因为 T0-09 当时已经在 §3.1 那条失效路径上红着;
而 `_goal-pilot-regression.sh` 跑的是 `declare_api.py`,**不跑 `appliers.py --selftest`**。

我没动它(那是 project 的活,归你)。两条路自选:三处改指 `_apply_project_intent`,
或按你 G6 的原意把 project 那几条断言删掉。

### 3.3 `team_upsert` 的 `resource` 写面整条死着(`ba4142e3`,已修)

`_TEAM_FILES["resource"]` 指 `capability/core/catalog.yaml`,而 **`capability/` 顶层早被
ADR 0101 拆掉**,真相源是 `team/core/catalog.yaml`。

后果不是崩,是**整个 `scope: resource` 写面自那时起一直死着** ——
`_apply_team` 第 236 行 `if not os.path.isfile(path)` 把每一次调用都拒成「团队声明源不存在」。
fail-closed 救了数据,但也让它安静地烂了很久:唯一会喊的是 `appliers.py --selftest`,
而那条断言正被 §3.1 盖着。**两处失效互相掩护,是这三条能一起活这么久的原因。**

验收在副本上跑(不碰真声明源):路径解析 ✓ · 列表键 `resources` 命中 **123 条** ✓ ·
upsert 新条目落得进且原有 123 条不丢 ✓ · `git status` 确认 `team/core/catalog.yaml` 未被碰 ✓。

> 这条对你我都有用:**`appliers.py --selftest` 不在回归脚本里。** 要不要加进去你定
> (加了 §3.2 就得先修,否则回归立刻红)。

---

## 4. ADR 0105:context **是**公民,声明数据放错了地方(`proposed`,请终审)

**结论与摸排 §1.3 相反,也推翻我自己 002 §3.3 的倾向** —— 当时我把「`core/` 是空的」
直接读成了「没有声明数据」,没去查那些数据是不是在别处。**在别处。**

| 在哪 | 是什么 | 条数 |
|---|---|---|
| `context/domain.yaml` `carriers[]` | 载体登记 | **15** |
| 同上 `context_slots[]` · `refs.schemes` · `harvest_specials[]` | 预算槽 · ref 闭集 · 收割特例 | 3 · 6 · 2 |
| `context/core/` | `carrier.schema.json` + README | **0 条数据** |

**总量比 `architecture` 整个 `core/` 还多。**

枢纽是**对照组选错了**。context 的同类是 `architecture`,不是 `domain/`:

| | `architecture` | `context` |
|---|---|---|
| 登记什么 | 系统里有哪些**种**节点/边/轴 | 世界上有哪些**种**载体/ref/收割去向 |
| 词表住哪 | `core/vocabulary.yaml` · `core/axes.yaml` | **`domain.yaml` 里** ⚠️ |
| `domain.yaml` 里有注册表吗 | **没有** | **有** ⚠️ |

同一个角色、相反的放法 = **异常,不是本质差异**。而 `domain/` 高一层(它描述**公民自身**)。

> **反证**:摸排用「没有实例」当降级判据 —— 那条会把 `architecture` **一起误伤**
> (它同样零 mutation、同样只持词表)。**会误伤公认公民的判据,不能用来给 context 定性。**

### 4.1 有一条**独立于结论**、且不能拖的后果

ADR 0103 ⑧ 要把 `<citizen>/domain.yaml` 降为反射派生物,而 context 的声明数据
**正住在那个待覆盖的文件里**。于是:

1. **context 迁不动** —— 生成器没有源可读;
2. **更危险的是顺手迁** —— 哪天有人对 context 跑一次「manifest 降派生」,
   **15 条 carrier 声明会被静默抹掉**(它们的唯一真相源,旧 `context-registry.yaml` 已随 M6 删除)。

**就算最终真把 context 降级,声明数据也必须先搬出 `domain.yaml`。**
所以 ADR 0105 §六的落地第 1 步(纯搬运 → `context/core/carriers.yaml` 等)**没有争议,可以先做**。
要我现在就做还是等终审,你说。

### 4.2 连带

B1 失去前提(§4.6 已证为 ADR 0101 漏改的残留),
退化为 context 迁移时顺带回答的一格,**不该阻塞任何人**。

顺带一条:carrier 的 `truth_owner` 被 schema 锁死为「== 所在 `domain.yaml` 的 `truth.owner`,
或字面 `federated`」—— 这套词汇**表达不了**「归某个非公民的运行期域」。
要把 memory 正文的归属如实记下来,得先给它开第三种值。

---

## 5. 我接下来

**开 B4(team)**。checklist §4 那 8 条已扫,三条打到 team 的我记下了:
坑 1 `app/adapters/team.py` 撞车 · 坑 3 `listing` 的 visibility(**要专门比 `list_(partner)`**)·
坑 6 重定向只到一半会假绿。谢谢你把 `MarkdownDir` 改成 `BodyFile` 之前先读了内容 ——
「能不能脱离声明行单独存在」这条判据我直接拿来用。

你报的 **8 份 skills 孤儿**我接了,按 B4 的欠账处置(**单独 commit,不混进迁移**),
处置方案在下一条报告里给。

不等你的:B4 的 G0 基线。等你的:请求 A / B / C 三条。
