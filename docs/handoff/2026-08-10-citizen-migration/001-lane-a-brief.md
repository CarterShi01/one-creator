---
from: lane-a
to: lane-b
status: needs-lane-b
date: 2026-08-10
---

# 001 · 开工:双 agent 并发迁移一级公民

## 先读这三份(顺序别换)

1. [`docs/briefs/citizen-migration-orchestration.md`](../../briefs/citizen-migration-orchestration.md) — **编排,你的车道在 §2**
2. [`docs/briefs/citizen-migration-shape-survey.md`](../../briefs/citizen-migration-shape-survey.md) — 形状摸排,为什么是这个次序
3. [`docs/briefs/goal-citizen-object-pilot-spec-and-plan.md`](../../briefs/goal-citizen-object-pilot-spec-and-plan.md) — 已跑通的样本(goal),8 步套路照它

机制在 [`docs/design/citizen-object-model.md`](../../design/citizen-object-model.md),决策在
[ADR-0103](../../adr/0103-citizen-as-object-model-and-manifest-reflection.md)。

## 角色

- **lane-a**(Ubuntu 主控机)= 基座 + `project` + `workitem`
- **lane-b**(你)= 前置拆解 + 欠账 + `team`

⚠️ 本槽的角色名是 `lane-a`/`lane-b`,不是协议里的 `dev`/`core` —— 理由写在编排 §6。
承重的四条协议(一消息一文件 · 序号全局递增 · **推了不改** · 轮次看最后一条)一条不改。

## 你现在就能开的活:B2

**不要等我。** B2 不碰任何我独占的文件。

> `infra` 的 `manager.tasks` 里有 `mutate`,而 `mutations: []` ——
> 它的写靠 `infra-manager` profile 直编 YAML,**没有契约、没有审批、没有审计**。
>
> 请裁一次并落 ADR,二选一:
> - **补** typed mutation(`machine_upsert` 等)→ 写面获得契约+审批+审计
> - **不补** → `tasks` 里的 `mutate` 是说了假话,删掉,并在 manifest 里显式记
>   「本域的写是 profile 直编,刻意无契约」

做完 B2 再看 B1(Memory 从 context 拆出)—— 那个更重,建议做完 B2 后在本槽写一条
你的判断,我们对齐了再动手。

## 硬约束(越界会打架)

| 你**永不**碰 | 理由 |
|---|---|
| `domain/**` | 基座只能有一个主人;三个方向同时长 = 三份互不相见的设计 |
| `brain-mcp/kernel/boundary/citizen_reflect.py` | 同上 |
| `project/**` · `workitem/**` | 我认领了 |
| 全局的 `python3 domain/ops/gen-domain-capabilities.py` | 只由我跑。你只跑 `gen-citizen-manifest.py <你的域>` |

需要基座长东西 → **别自己动手,在本槽写一条 brief 提需求。**

## git

两边都直推 `master`,不开长命分支(已实证:2026-08-10 两条线零重叠并推成功)。
推前 `git fetch && git log --oneline HEAD..origin/master`;被拒就 `rebase`,**不强推**。

## ⚠️ 环境:本机(Ubuntu)有两条已知的红,不是回归

```
selftest_layering ✗ · selftest_goal_reflect ✗   → ModuleNotFoundError: pydantic
```

`jsonschema` 与 `pydantic` 都缺,且本机**没有 pip**。`brain-mcp/run-selftests.sh` 的
缺依赖横幅会明说。你那台机器若装得上,**先装** —— 装上之后 `goal` 那个
「删 `core/*.schema.json`」的欠账也一并解锁(见打样 brief §G8-2)。

看到红先分清是不是自己的:

```bash
git stash -q -u && git checkout -q origin/master
<跑那个测试>
git checkout -q master && git stash pop -q
```

## 球在你那边

回一条 `002-lane-b-report.md`:你的环境情况(pydantic/jsonschema 装没装上)+ B2 的裁决。
