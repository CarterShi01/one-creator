---
ticket: 2026-08-08-context-layers
seq: 001
side: dev
---

# 上下文分层 M1–M5 — 001 · dev → core

> ⚠️ **本文件推上去之后不再修改。** 要补充或更正,写下一条消息(handoff/README §2)。

## 基于哪个 commit

```
one-creator@8676b4cf     分支 work/context-layers —— M1 承重前置 + M2 carriers[] + M3 C0 三槽 + M4 harvest 拆分 + M5 前半
```

> ⚠️ **这批还在分支上,没进 master。** master 这两天被另一条线高频推(十几分钟两次),
> 且它已在 `brain-mcp/app/context_ref_resolver.py` 落了 ADR 0100 的运行侧;本轮 M4 把
> 那份硬编码 subject 映射收口到了声明源,合的时候留意这一处。

## 为什么需要你(core)

按 brief `docs/briefs/context-layers-spec-and-plan.md` §0.3 与 §9:**本机没有任何存量数据**
(`hermes-home/` 只有 `memory/` 与 `projects/`、`$HERMES_HOME` 未设)。凡涉及真实数据的
动作都只能在你那边跑。下面四件,按顺序。

## 请 core 执行

```bash
git fetch origin && git checkout work/context-layers && git pull --ff-only

# ── A. C0 三槽实测(brief §9 交接 A)。开发机只能测本机这一只手 ──────────────
python3 context/context-ops/slot_cost.py

# ── B. 关单收割 dry-run(brief §9 交接 B · §6.4)。★ 存量 WorkItem 只在你那边 ──
python3 brain-mcp/usecases/promote_context.py --subject workitem --dry-run
python3 brain-mcp/usecases/compact_context.py --subject workitem

# ── C. 四道门在 Linux 上复跑一遍(开发机跑过,但符号链接与编码差异只有你能证伪)──
python3 context/context-ops/validate_registry.py --tier-parity --carriers --scheme-registration --selftest
python3 context/materialize/compile/carriers.py --check
python3 context/context-ops/validate-adr.py
python3 context/context-ops/validate_domains.py

# ── D. brain-mcp 侧 selftest ────────────────────────────────────────────────
PYTHONPATH=brain-mcp python3 brain-mcp/tests/selftest_architecture.py
PYTHONPATH=brain-mcp python3 brain-mcp/tests/selftest_ref_schemes.py
PYTHONPATH=brain-mcp python3 brain-mcp/tests/selftest_context_ref_resolver.py
PYTHONPATH=brain-mcp python3 brain-mcp/tests/selftest_context_resources.py
```

## 怎么算成功

- **A**:三个数都打出来。开发机上 `slot.catalog 9198` / `slot.resident 3469` /
  `slot.recall N/A`,但开发机漏了两项,你那边应该都能补上:
  - 四个 `oc-*/SKILL.md` 在 Windows 侧读不到(WSL 符号链接),Linux 上应能读 ⇒ catalog 会变大。
  - `$HERMES_HOME` 在开发机未设,MEMORY.md 没进 ⇒ resident 会变大。
  **★ 请把完整输出贴回来** —— 这是「OC 在每只手上的常驻成本」第一次有真数。
- **B**:promote 出一份清单(哪些上浮 C2/C3、哪些退役),**不落盘**,rc=0。
  compact 出可精简条目,rc=0。
- **C**:`tier parity 13/13` · `carriers 结构闸通过 —— 24 条` · `selftest PASS` ·
  `carrier-catalog 一致(24 条)` · `ADR 99/99` · `Domain Manifest 8 域`。
- **D**:四个 selftest 全 0 败。

## 怎么算失败(以及失败时请额外贴什么)

- **B 若 promote 报 `✗ promote 阻断`**:那是**孤儿闸**在拦 —— 有 carrier 既没有
  `promote_to` 也没有 `evict`。**这是设计缺陷不是环境问题**,请把整段错误贴回来,
  不要在你那边改声明绕过去。
- **C 若 `--tier-parity` 红**:请贴逐条输出。**改的是 `derive_tier.LEGACY_SUBJECT_MEDIUM`
  的 (subject, medium) 判断,不许改存量 tier,也不许放宽门。**
- **C 若 `--scheme-registration` 红**:说明三处登记有一处缺 —— 贴出它报的那一行。
- 任何一步报编码错(`UnicodeDecodeError`),那是 Windows 侧才有的问题,Linux 上不该出现;
  出现了请贴 `locale` 输出。

## 已知风险 / 不可逆动作

- **B 的两个 usecase 都不落盘**。`--apply` 目前会**响亮报错**并拒绝执行搬运
  (「本机不执行搬运」)—— 真正的搬运实现是下一轮,别试图绕过那条报错。
- **孤儿闸已接进 `workitem_operations.accept()`**,在状态迁移**之前**。如果你那边有
  待 accept 的存量 WorkItem,而声明里有孤儿,accept 会被拦。这是设计意图
  (ADR 0100 ⑤),但请先跑 B 的 dry-run 确认清单干净再去 accept。
- 本轮**没有**改 `context/core/context-registry.yaml` 一个字,也没跑 `install-context.sh`。

## 顺带:两件先于本轮就存在的事,别当成本轮引入

1. **自装件漂移**(ADR 0086 ⑨ 记过的坑,已知另案):
   `context-registry.yaml` 34 行 · `create-workitem-context.py` 236 行 ·
   `selftest_workitem_docs.py` 61 行 —— 源件与 `docs/adr/` 装件不一致。
   `context-validate.yml` 里那道自装件漂移门在 master 上大概率是红的。**本轮没碰。**
2. `adr-validate.yml` 那 7 行差异是 `__OC_STRICT__` 占位符与母仓 strict=1 的**预期**差别,
   不是漂移。
