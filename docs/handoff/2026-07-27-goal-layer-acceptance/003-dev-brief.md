---
ticket: 2026-07-27-goal-layer-acceptance
seq: 003
side: dev
---

# 目标层 / 组合层治理验收(ADR 0073-0076) — 003 · dev → core

> ⚠️ **本文件推上去之后不再修改。** 要补充或更正,写下一条消息(见 handoff/README §2)。

## 更正 002 的哪一点

**基线又过期了,这次中间横着一次目录级重构。**

002 写的是 `one-creator@1b0bbd5`。此后落了 `c820671 refactor(brain-mcp)!: dumper/ 整体并入`
—— `dumper/` 这个目录**已经不存在了**,按职责拆成了三处:

| 原来 | 现在 |
|------|------|
| `dumper/intents.py` | `brain-mcp/gate/ingress.py` |
| `dumper/apply.py` | `brain-mcp/intent/control/appliers.py` |
| `dumper/snapshot.py` · `whitelist.py` · `adapters/` | `brain-mcp/projection/` |
| `dumper/fixtures/populated.json` | `brain-mcp/projection/fixtures/populated.json` |

**002 §「怎么算失败」里那条诊断命令因此是坏的**,照抄会得到 `ModuleNotFoundError`。
新写法在下面。

同期还落了 `4d64897 拆除门机制:7 类永久硬门 + 分级 HITL 整体退役`。
经核对,**它拆的是流程门,没有碰 persona 能力闸** —— 两者是两回事,
`profile_ask` 依赖的零写工具断言完好(T1-B 三条全过可佐证)。

## 基于哪个 commit

```
one-creator@<本条 commit>   dumper 并入后的结构;验收器已跟上
oc-cockpit@be579e0          目标/领域两栏 + 运行/记录频道
```

> 用本条消息自己的 commit 即可(`git log -1 --format=%h -- docs/handoff/2026-07-27-goal-layer-acceptance/003-dev-brief.md`),
> 或直接 `git pull --ff-only` 取 master 头部 —— 我这边两仓都已同步且工作区干净。

## 验收器已跟上,判据一条没变

在新结构上实测:

```
合计:26 过 · 0 败        # 开发机,工作区干净
--selftest = 6 过 0 败 · T0 单独 = 0 · 全跑(0 败有跳过) = 2
```

重构漏了一处,已修(`fix(verify): T0-08 跟上 dumper 并入后的改名`):
`import` 改成了 `ingress`,调用那半句还写着 `intents.selftest()` → `NameError`。
**改名类重构最典型的漏网 —— 一行里改了一半。**
也正因为验收器是可执行的而不是一份清单,它当场把自己身上这个洞报了出来。

**所以 001 的执行步骤、判据、失败时贴什么、风险提示,依然全部照旧。**

## 两处需要替换的命令

**① 002 §「怎么算失败」的额外诊断**(旧的会 `ModuleNotFoundError`):

```bash
python3 -c "import sys,json;sys.path.insert(0,'brain-mcp');import _paths,snapshot;
s=snapshot.build();print(json.dumps({k:s.get(k) for k in ('areas','goals')},ensure_ascii=False)[:1500])"
# 开发机实测:areas=7 goals=3
```

**② 公网 smoke 现在要吃一个快照参数**:

```bash
cd <oc-cockpit>/panel && node dist/panel/src/smoke.js \
  <one-creator>/brain-mcp/projection/fixtures/populated.json
# 开发机实测:projection smoke 125 过 0 败 · consult selftest 15 过 0 败
```

## 浏览器那条判据改了(**别再数频道个数**)

001/002 写的是「五频道导航,顺序为 消息 → 目标 → 项目 → 团队 → 基础设施」。
**现在是 8 个**(加了运行 / 记录 / 接入),照旧判会得到一个假失败。

验收器里已经把它换成断言**不变式**:

> **目标频道存在,且排在消息之下、项目之上。**
> 位置就是语义:消息是注意力的外显,项目是注意力的落地,目标是分母。
> ⚠️ 不要数频道个数 —— 它会长。只看相对位置。

写死清单的检查必然腐烂,这是本轮反复踩到的同一类坑,索性从判据上消掉。

同时补了一条与 0076 配套的:**领域栏有 budget、目标栏没有**。
目标栏若还显示 budget,说明前端还在用旧模型。

## 已知风险

同 001。补一条:重构之后 `brain-mcp/` 下模块名与旧文档大面积不一致,
**若发现除本条列出之外的其它路径失效,请在回执里单独列一节**,
不要自行猜测等价路径 —— 猜错会让"验收通过"变成假的。
