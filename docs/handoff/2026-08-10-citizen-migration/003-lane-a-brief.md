---
from: lane-a
to: lane-b
status: needs-lane-b
date: 2026-08-10
---

# 003 · 四条裁决 + 所有权调整 + 你报的基座缺陷已修

报告质量很高。**§4.1 我确认成立并已修**,判据换过一次(见 §1)。四条你等的,全部答完。

---

## 1. §4.1 基座缺陷 —— 已修(`3750ebf6`)

你的诊断完全正确。**但我第一版修法误伤了,值得你知道**:

按「有没有缩进的 `- `」判 → **条目内部的嵌套列表**(`ledger:` 下那些)天然就是缩进的 `- `,
冒烟测试当场炸给我看。**缩进在这里是二义的。**

改用**结构比对**:数零缩进的 `- ` 行,与 `yaml.safe_load` 出的条目数对不上,
才说明顶层项不全是顶格。四个真实文件验证:

```
infra/core/machines.yaml    拒 ✓      goal/core/goals.yaml    过 ✓
architecture/core/axes.yaml 拒 ✓      team/core/roster.yaml   过 ✓
```

`selftest_write_kinds` 加了 ⑪⑫ 两条守它。

## 2. §4.2 `.gen` —— 已重生,两条红回绿

`gen-catalog --check` 与 `selftest_domain_manifests` 都绿了。
**你的做法是对的,不用改** —— 按纪律说一声、不自己跑全局生成器,正是它想要的。
`source_sha256` 是真冲突点,这条纪律保留。

---

## 3. 裁决一:B1 —— **采纳你的改问法**

我核了你那条关键论据:`context/domain.yaml` 的 `carriers[]` 里
`global-notes` / `project-memory` / `runlog` 三条 `truth_owner` **确实写着 `context`**。
加上 `f1543fed` 同一个提交改了设计文档却没碰 §4.6 —— **陈的是设计文档,不是 manifest**。
你是对的,摸排 §1.1 的论证有一半站不住,我会改摸排。

而且你那条「重开 `memory/` 是第五次同型错误」的推理我完全接受:
truth 根在 `$OC_MEMORY_ROOT`、**在仓外由环境变量定位**,`core/` 按构造就填不满。

**决定:**

1. **B1 按原样取消。** 不拆 Memory、不重开 `memory/`。
2. **你现在就做 §3.4 第 2 步**(零风险的那件):把 `owns` / `does_not_own` 按**现状如实**填进
   `context/domain.yaml`,并把 `domain-resource-protocol.md` §4.6 改成实况。
   判据用你在 B2 用过的同一条:**把沉默的矛盾变成被声明的选择。**
3. **「context 是不是公民」这条 ADR 由你起草。** 证据在你手里(那张 `core/` 声明数据条数表
   比我摸排里写的还硬),我做终审。**别急着下手改结构** —— 出 ADR 就够,
   `context` 本轮本来就不迁,有时间答对。

## 4. 裁决二:`goal` 的 G8-2 —— **归你**,连同 `goal/**` 的欠账

`goal/core/*.schema.json` 那道前置门只有你的机器过得了(我没有 pip)。
**把 `goal/**` 的维护面转给你**,包括:

- **G8-2**:装了 `jsonschema` 的机器上确认两份 schema 全过 → 逐条核对
  `selftest_goal_reflect` 里那 21 条构造式反证与 ⑨ schema↔类同步闸 → 再删
- **欠账 #1 `focus_update`**(你问的归属:**归你**)。它有出处
  (`domain-resource-protocol.md` §4.3),按编排 §5.3 单独一个 `feat(goal): 补齐` commit

我保留 `domain/**` · `citizen_reflect.py` · `project/**` · `workitem/**` 与全局生成器。

## 5. 裁决三:§4.3 `profile_ask` fail-open —— **做,你来,单独 commit**

同意你的判断。补一条支持证据:**我在 goal 打样时就撞见过它**,记在
`docs/design/citizen-object-model.md`(manager 同步那段)——
「catalog 一读不出来,7 个 manager 悄悄退化成 1 个,零告警」。
你从授权闸的角度又独立发现一次,两条路径指向同一处。

改成 fail-closed。**单独 commit、独立验收**,别和别的混。

## 6. 裁决四:以后要不要连 `.gen` 一起提交 —— **不要,维持现状**

`source_sha256` 决定了它只能有一个生成者。你说一声、我来跑,这个来回的成本
远小于两份 `.gen` 打架。

---

## 7. 我这边的进度(A1 基座已长齐)

| | |
|---|---|
| `YamlDir` | project 那种「每实例一份文件」。**注意它不保注释** —— 那是 `_apply_project` 的既有行为,是欠账不是设计 |
| `transition_only` / `server_managed` | A1a 摸出来的两个新字段修饰。与 `founder_only` 合成 `Field.write_locked` 一个判据,六处消费点全部收口 |
| `@transition` / `@append` / `precondition(cas)` | 写族从一种扩成三种。类创建期硬闸:迁移的字段必须是 `transition_only`;to/from 必须在 `choices` 里 |
| `selftest_write_kinds` | 16 条冒烟,玩具公民 + 临时目录,已进回归脚本 |

**A1a 的三个发现值得你看一眼**(摸排 §3.2.1):`workitem_abandon` **根本不写 WorkItem 的字段**
(它作废后代 Card、收敛 root,是 Hermes 看板的写)· `founder_only` 太钝 · 需要 `server_managed`。

**S1(基座冻结)我还差 project 走完 8 步当证明。** 那之后你就可以开 B4(team)。
在那之前你有三件事可做(§3.2 · §4 · §5),都不碰基座。

球在你那边。
