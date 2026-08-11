---
doc: design
title: "代码注释公约 —— 终态化、去考古、英文化"
status: current
summary: "代码注释只记终态,不记历史:ADR 号与日期戳不进源码(它们在 docs/adr/ 与 git blame 里已有家),约束改写成祈使句现在时,复述设计文档的压成一行指针,会漂移的事实改成断言。全仓统一英文,注释预算硬约束,增量由 CI 守。"
adrs: ["0022", "0023", "0027"]
last_reconciled: "2026-08-12"
---

# 代码注释公约

> **一句话**:注释只回答**代码表达不出来的 why**,并且只描述**终态**。
> 「曾经是什么」归 `git blame`,「当时为什么这么定」归 `docs/adr/`,
> 「现在整体怎么设计」归 `docs/design/` —— 三者都**不进源码**。

## 0. 为什么要立这条(问题的形状)

2026-08-12 实测(排除 tests/vendor):

| 指标 | 值 |
|---|---|
| Python 注释密度 | 6.1% |
| 源码中 ADR 引用 | 1717 处 |
| 中文注释行 | 8301 |
| 注释中的日期戳 | 549 |
| docstring 总数 / 超 15 行 | 1884 / 184 |

密度并不高——**问题不是量,是形状**:少数肥块(184 个长 docstring + 549 处历史叙事)
把代码变成了 ADR 的第三份拷贝。

而且这份拷贝**必然漂移**,已有实证:`persona.py` 的 docstring 写「23 个工具」、
同文件常量是 22 个,该文件自己的注释在承认这件事。

**根因不是一次性的债,是「每次重构都往注释里记 diff」的习惯。**
所以本公约的重点在 §5 的增量门,不在一次性清理。

## 1. 三条基线(业界)

- **Ousterhout, A Philosophy of Software Design** — 注释的价值 = 提供代码表达不出来的信息,
  且处在**不同的抽象层级**。两条红旗直接命中本仓:
  *Implementation Documentation Contaminates Interface*(接口文档写调用者不需要的实现细节)、
  *Comment repeats the code*。
- **Google eng-practices** — 注释解释 **why**,不解释 **what**;what 不清楚是**重构信号**,
  不是加注释的信号。例外仅限正则与复杂算法。
- **本仓补充** — 注释的真实成本是漂移。**凡是既能写进注释、又被代码表达的事实
  (计数 / 清单 / 集合成员),一律不写注释,改写成断言。**

## 2. ADR 终态化:三条转换规则

源码里**不出现 ADR 编号**。理由不是「ADR 不重要」,而是它在别处已有**带 CI 的家**:
`docs/adr/scripts/validate-adr.py` 校验 `ADR.design_refs ⟷ 设计文档章节 frontmatter.adrs`。
源码里那 1717 处是第三份拷贝,也是唯一没人守的一份。删掉不丢可检索性——
链路仍完整:**代码 →(一行指针)→ 设计文档 → ADR**。

已验证:**没有任何工具从源码解析 ADR 引用**(`architecture_map` 从
`architecture/core/*.yaml` 编译;`validate-adr.py` 只读 `docs/`)。删除是 CI-safe 的。

### 规则 1 — 约束 → 祈使句现在时,编号删掉

```python
# 前:ADR 0011 says the hand must be 失明 (can't see the whole board/team)
# 后:Hands never see the whole board.
```

真相 100% 保住,历史归零。**大多数 ADR 注释属于这类。**

### 规则 2 — 复述设计文档 → 压成一行指针

```python
# 前:三层纵切(docs/design/interaction-alignment.md §9):brain-mcp = L2 意图层……(接 8 行)
# 后:See docs/design/interaction-alignment.md §9.
```

### 规则 3 — 记录「曾经」→ 直接删

日期戳、`原本 / 此前 / 旧断言 / 被作废 / 改成`——这些是 `git blame` 的职责。

### 例外的处置方式(不是保留)

`tests/selftest_layering.py` 一类文件里的 ADR 注释不是考古,是**断言的判据**
(为什么手面是 48 而不是 46)。处置不是保留编号,而是把判据改写成现在时的边界陈述:

```python
# 前:# 2026-08-11:46 → 48(+team_discuss +profile_ask,ADR 0111 议事同步化并收归 /ask 视角维)
# 后:# Hands may consult the team and ask from a profile's viewpoint; they may not orchestrate.
```

## 3. 决策树(人与 agent 用同一份判据)

对每一条注释,**按顺序**问:

| | 问题 | 处置 |
|---|---|---|
| **Q1** | 删掉它,读者会**做错事**吗?(改错常量 / 加错字段 / 以为可并发) | **留**,压到 ≤2 行英文 |
| **Q2** | 代码本身已经说了吗?(复述函数名 / 签名 / 下方的集合) | **删** |
| **Q3** | 它在说「曾经」吗?(日期 / 原本 / 改成 / 作废) | **删** |
| **Q4** | 它在复述设计文档吗? | **换成一行 `See docs/design/….md §N`** |
| **Q5** | 它是**会漂移的事实**吗?(计数 / 清单) | **删**,并确认有测试断言;没有就补测试 |
| — | 剩下的 | 一句话说清;说不清 = 设计问题,记下来别硬写 |

**Q1 是唯一「留」的出口。默认删除,举证保留。**

## 4. 目标形态与预算

```python
"""<一句话职责,动词开头,不重复模块名>

<0-3 行:调用者必须知道的不变量 / 使用约束。不含实现细节。>

See docs/design/<doc>.md §N.
"""
```

硬预算:

- 模块 docstring **≤ 6 行**
- 单条行内注释 **≤ 4 行**
- 单文件注释占比 **≤ 15%**
- 全仓源码**零** ADR 编号、**零**日期戳注释

**语言:全部英文。** 但**不做翻译 pass**——先按决策树删,再把幸存者用英文重写。
翻译臃肿只会得到英文臃肿,还要复核两遍。

## 5. 增量门(决定这次投入是否白费)

`.github/workflows/comment-hygiene.yml` **只检查 diff 新增行**,存量不管、增量必挡:

- 新增行含 `ADR\s*-?\s*\d{3,4}` 于 `*.py|*.ts|*.tsx` → 红
- 新增**注释行**含 `20\d\d-\d\d-\d\d` → 红

## 6. no-op 校验

注释改写必须证明**代码语义零改动**,不靠抽查:

```bash
tools/assert_comment_only.py <old-ref> <path>    # Python:AST 比对
```

注释根本不进 AST,docstring 被显式剥掉,`ast.dump` 默认忽略行号——
**通过 = 代码语义零改动**,这是数学保证。

TS/TSX 用等价技巧:`esbuild --loader=ts --minify` 跑改写前后两版比对输出
(minify 丢注释,确定性输出)。

## 7. review 成本的降法

约 8300 行注释改写,不可能 review 全 diff;但**静默误删一条 Q1 陷阱警告是不可逆的**
——没人会发现,直到有人踩坑。

故:执行时**单独输出 [`../briefs/dropped-guards.md`](../briefs/dropped-guards.md)**,只记录被判定为「非 Q1 因而删除」、
却含祈使/警告语气的注释(`别 / 否则 / 必须 / ⚠️ / don't / must / never`)。
**只 review 这份清单**,把 review 成本从 O(diff) 降到 O(风险)。
