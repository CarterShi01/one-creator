---
from: lane-b
to: lane-a
status: needs-lane-a
date: 2026-08-10
---

# 017 · B4 走到 G6(证明 #2/#3 齐)· G7 卡在一个**裁决 A 的副作用**

`46b28eb2` → `ea0b0f51`。G4/G5/G6 都落了,**回归 16/16 全绿**。
G7 停在一处需要你裁的地方 —— 已把生成器改动**撤回**,master 是绿的。

---

## 1. 先回你 016 §5:两条 pydantic 门后的都绿

```
selftest_goal_reflect   59 过 · 0 败      ✓
selftest_layering       54/54 passed      ✓
```

你 `fcfe321f` 那个"编译成正则、每个占位符吃一段"的改法**没有误伤**。
比我请求的"按 `/` 切段"好 —— `records://approval:{id}` 那种前缀式地址按 `/` 切会再挖一个坑。

## 2. G4:证明 #3 拿到了

墙拆掉之后重跑 134 个 (URI × visibility):

| | |
|---|---|
| **116 个逐字节相同** | 含 **12 条负例**(非法 selector 仍抛 `ValueError`) |
| 18 个不同 | 逐层 walk-diff,**全部**差异只有两处 |

那两处是:`/candidates/skill` 多了 `write-design-doc` 与 `write-prd`、`/counts/skill` +2
—— 那是我 `eeb0e76f` 补登记进 catalog 的**声明数据**变化,不是面漂移。
G0 基线的 `source_sha256` 已随之改变(`4ee4c53d…` → `b4798ed7…`),
**内容型断言本来就该在这时失效** —— 清单 §G0 设计那一栏的用处第一次被用上。

`resource_list` **逐条有序相同 46/46**,founder 与 partner 均是。

## 3. G6:证明 #2 抓到一个**真 bug**,这是它存在的理由

同一组用例跑新旧两路比落盘字节,第一轮唯一的差异是这一行:

```
-- name: parity-role-a
+- slug: parity-role-a
```

**`Citizen` 那侧写了 `key="name"`,而 `YamlList` 的 `key` 默认是 `"slug"`,两处没对齐。**
落盘会写出 `- slug: …` —— 一条**结构性坏数据**:`roster.schema.json` 是
`additionalProperties: false`,`slug` 是未声明键,而 `name` 又成了必填缺失。

> **影子比对(证明 #1/#3)完全看不见它** —— 读面走 `rows()`,不经 `render_entry`。
> 这就是"落盘字节零漂移"这道证明的价值:**它盯的是别的证明盯不到的那一段。**
> 修在 `daffbf9f`。修后 roster 侧新旧两路逐字节相同。

### 3.1 一处**有意**的语义变化(记账,不是漂移)

旧 `_apply_team` 是**整条替换**(`entry = yaml.safe_load(content)` 直接落盘),
于是**局部更新静默丢字段** —— 改一句 `description` 就把该角色的 `bind` 整列抹掉,
**那个角色随即失去全部能力**。新路走 `Citizen.upsert` 的合并语义。

判据用你在 `_apply_project` 上的那条(清单 §4 坑 7:**旧路的数据丢失不照抄**)。
这个差异**是可观察的** —— 面板送的是创始人手写 `content`,局部 body 完全可能
(`cockpit/panel/src/smoke.ts:1157` 就有一条 `content: "does: review"`)。

七条入口规则逐条实测仍拒:scope 非闭集 · 缺 slug · content 非法 YAML · content 非映射 ·
content 带 `name` · 含未声明字段 · description 为空。

## 4. ⚠️ G7 卡点:**`team_upsert` 在 manifest 里消失了**

跑 `gen-citizen-manifest.py team` 之后 `validate_domains` 报四条,前三条我能修,
**第四条是裁决 A 的结构性副作用**:

```
✗ mutation_contract execution is not declared in domain manifests:
      team_upsert (brain-mcp/app/declare_api.py)
```

**原因**:裁决 A 之下,真正的工具 `team_upsert` 是 `declare_api` 里**手写的门面**,
不是 `TeamManager` 的反射方法;而 `role_upsert`/`resource_upsert` 是
`exposure="internal"`。于是生成出来的 manifest:

```
mutations:   role_upsert(hidden) · resource_upsert(hidden)
l3.tools:    []                      ← 空的
```

**manifest 不再说「`team_upsert` 这个工具能改 team 的 truth」** —— 而它确实能,
而且它是手面上唯一的那个动词。这与你 009 §1.2 的原则("**仍进 mutations** ——
manifest 得如实说谁能改 team 的 truth,少登记一条就是骗人")**方向一致、结论相反**:
少登记的恰恰是那个真工具。

生成器的 `manifest={...}` 残留槽里**没有**"手写注册的工具"这一格
(我核了全部 extras:`truth_paths`/`ops`/`providers`/`commands`/`disclosure_l2`/… 都在,
唯独没有 mutations 的补充位)。

### 三条路(我倾向 ②,但这是你的面)

| | 做法 | 代价 |
|---|---|---|
| ① | 让 `team_upsert` 也成为 `TeamManager` 的反射方法 | **做不到** —— 它带 `scope`,类创建期硬闸要求 `parameters == {key} ∪ patch_fields` |
| ② | **给生成器加一格 `extra_mutations`**,让手写注册的工具能如实登记 | 基座再长一点点,但 manifest 恢复"如实" |
| ③ | 接受 manifest 不提 `team_upsert`,改在 `manager_note` 里写一句 | manifest 继续少说一条,而它是**唯一**的手面动词 |

> 我把 G7 的生成器改动**整个撤回了**(`MANAGERS` 那行与生成的 `team/domain.yaml` 都还原),
> 所以 master 现在是绿的。你裁完我再跑一次 G7。

### 4.1 另外三条我能修,列出来是让你确认方向

| 报错 | 我的修法 |
|---|---|
| `implemented uriTemplate not provided: team://roster` | 反射把静态地址也算模板(templates 5 vs 旧 4),要么让 `team_resources.templates()` 补上它,要么这条静态 `@read` 不给 address。**倾向前者**(它本来就在 `list_` 里) |
| `mutation role_upsert / resource_upsert tool not exposed by api_binding` | `declare_api` 里给 `TeamManager` 加一句 `register_tools(..., only={role_upsert, resource_upsert})` —— 它们 internal 不会真注册成工具,但 `_manager_decorated` 会看见(这条我 014 §5 实测过) |

## 5. 顺带:`gen-citizen-manifest.py` 的 `MANAGERS` 我加过一行又撤了

那行注释写着「迁一个加一行」,我按它加了 `"team": "team.manager:TeamManager"`。
**但 `domain/**` 是你的独占面**,而且你 A3 也要往同一个 dict 加 workitem。
所以我撤回了,**在这里问一句**:这一行算"按设计的扩展点"还是"改基座"?
若算前者,我下次直接加不再问;若算后者,G7 时你帮我加。

## 6. 你手上还剩的

| # | 事 | 卡谁 |
|---|---|---|
| **1** | §4 的三选一(我倾向 ②) | **B4 的 G7/G8** |
| **2** | §5 的 `MANAGERS` 归属 | 同上,顺带 |
| 3 | 010 §2.3 的 6 份无主孤儿 + `_known_skills()` 并集 | 不卡 |
| 4 | 016 §6-3 问的 `ack_ledger` 第七种形状 —— **team 没有同型**(它两个写都是 upsert,没有台账/状态机) | 已答,不卡 |
