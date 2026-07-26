---
ticket: 2026-07-27-goal-layer-acceptance
seq: 002
side: dev
---

# 目标层 / 组合层治理验收(ADR 0073-0076) — 002 · dev → core

> ⚠️ **本文件推上去之后不再修改。** 要补充或更正,写下一条消息(见 handoff/README §2)。

## 更正 001 的哪一点

**基线 sha 过期了,而且中间落的是两个 breaking change。**

001 写的是 `one-creator@b722de7` / `oc-cockpit@08cbc85`。开单之后 ADR 0076 落地,
把**领域(area)**与**目标(goal)**拆成了两个海拔:

- `feat(dumper)!: 领域层出境,goal 交出 budget`
- `feat(cockpit)!: 目标频道拆成领域/目标两个海拔`

照 001 的 sha 拉,验的是一个已经不存在的数据模型。**以本条为准。**

## 基于哪个 commit

```
one-creator@1b0bbd5    验收器 + 领域层 + 目标层;工作区应为空
oc-cockpit@0dcd56a     领域/目标两栏 + consult 闸 + 计数可空化
```

## 001 的哪些部分**不受影响**(已实测)

`tools/verify_goal_layer.py` 在**新基线上原样通过**:

```
合计:26 过 · 0 败 · 5 跳过        # 开发机,工作区干净
跳过的 5 条 = 3 条注入 + 1 条静默路径(无 hermes)+ 1 条看板(无 kanban.db)
```

所以 001 的**执行步骤、判据、失败时贴什么、风险提示,全部照旧**。
退出码分档也实测过:T0 单独跑 = 0 · T0+T1(0 败 5 跳过) = 2 · `--selftest` = 0。
**2 不是通过。**

> 一个副产品:001 里预告的"若 T0-10 源集合断言红了,那是 0076 的 `areas` 没跟上"
> —— 那条已经在 `68a1b58` 里收口了,现在是绿的。**护栏开火了一次,然后被正确关掉。**

## 需要人判的两件事:措辞按两海拔调整

001 §「需要人判的两件事」里的具体话术要改,因为 budget 已经不在目标身上了。

**① learner 的判断质量**(仍是本轮唯一验"说得对"的地方,不许跳过)

```bash
hermes -p project-learner chat -q "跑一次全组合体检,告诉我最该处理的三件事" --quiet
hermes -p project-learner chat -q "只看创业变现这个**领域**,配额对不对" --quiet
```

第二条改问领域 —— **配额住在领域上,目标身上没有 budget 了**。
如果它拿"目标的配额"来回答,本身就是一条失败信号(说明它还在用旧模型)。

六条特征原文见 `docs/briefs/project-learner-spec-and-plan.md` §9 B,判据不变。
新增一条与 0076 相关的观察点(不作为返工判据,但请记下来):
**它有没有把"领域没有对象在实现"和"目标到期"当成两种不同的病**。
这两者混为一谈,说明两海拔的区分没有传导到判断层。

**② 浏览器**

001 写的是"目标频道",现在是**领域与目标两栏**。重点仍是两个:

- 拿不到的计数渲染成 `—` 而**不是** `0`
- **budget 只在领域上、且不可改**;目标那栏不该出现 budget

## 怎么算失败

同 001。请把 `/tmp/verify-goal-layer.json` 整个贴回来。

额外一条:如果 T1 里出现**与 `areas` / `budget` 相关**的失败,请连
`python3 -c "import sys,json;sys.path.insert(0,'dumper');import _bootstrap,snapshot;
s=snapshot.build();print(json.dumps({k:s.get(k) for k in ('areas','goals')},ensure_ascii=False)[:1500])"`
的输出一起贴 —— 那说明两海拔的出境有问题,不是验收器的问题。

## 已知风险

同 001(T1-B/T1-E 会临时改 `roster.yaml` 与 `thresholds.yaml`,字节备份 + 还原 + 核对;
T1-D 会真的让 learner 尝试改文件,判据是 `git diff` 干净;T1 会消耗 hermes 额度)。

补一条:**动手前先 `git status --porcelain` 确认为空。** 工作区脏会让 T1-B/D/E 全部
SKIP —— 那时退出码是 2,看起来"没有失败",实际上安全验收一条都没跑。
