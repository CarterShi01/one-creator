---
ticket: 2026-08-08-disclosure-plane
seq: 001
side: dev
---

# 暴露面 ① 读路径搬 resources — 001 · dev → core

> ⚠️ **本文件推上去之后不再修改。** 要补充或更正,写下一条消息(见 handoff/README §2)。

## 基于哪个 commit

```
one-creator@6313785f   暴露面设计章 + 执行计划(仅文档,无代码改动)
```

设计:[`docs/design/2-interfaces/interfaces.md`](../../design/disclosure-plane.md)
计划:[`docs/briefs/disclosure-plane-spec-and-plan.md`](../../briefs/disclosure-plane-spec-and-plan.md)
上一版:[`docs/design/3-surfaces/progressive-disclosure.md`](../../design/hand-oc-contact-surface.md)(本轮修订其 A2 / §4a)

## 一句话背景

上一轮渐进式暴露(73d32a51)把手侧常驻从 20224 压到 ~2800 字,但**P6(MCP 薄面)卡住了**。
重新调研后结论是:**P6 的题干本身错了** —— 它假设 MCP 工具 schema 全量常驻,
而这个前提**从未实测过**,且 CC 官方口径与之相反。

于是不再做"手写第二份薄面清单",改成给名录立结构 + 换承载物。
**本单只发第一批 ①(读路径搬 resources)**,理由:它是唯一一条**在三种观测下都成立**的动作
(依据是协议语义,不是省多少字),且它顺带能取到那个决定后续形态的观测。

**开发机侧本轮零代码产出** —— 因为 `mcp` 包不在 Windows 开发机上,
resource 绑定层是全流程**唯一无法在开发机验证的一层**(这条是 `context_resources_api.py`
自己的头注释写的,不是我这轮的新发现)。所以这一批只能你做。

---

## 请 core 执行

### ① 前置

```bash
cd /one-creator && git pull --ff-only
git log --oneline -1                                  # 确认拿到本单的 SHA
cd brain-mcp && ./run-selftests.sh                    # 期望全绿(这是基线,不绿就先停)
```

### ② 照计划走

**全部步骤在** [`docs/briefs/disclosure-plane-spec-and-plan.md`](../../briefs/disclosure-plane-spec-and-plan.md),
**这里不重复**。执行前请务必先读它的 **§0 五条**,尤其:

| 条 | 一句话 |
|---|---|
| §0.1 | **先加不删,四步走**;本轮只做第 1–3 步,**不许删任何现有 tool** |
| §0.2 | 逻辑放 `native/`(纯 Python 可测),绑定层薄到出错就是 import 级 |
| §0.3 | **零权限语义变更** —— 不碰 `gate/persona.py` 的授权判定 |
| §0.4 | **三处必须停下来问**(见下) |
| §0.5 | 失败就停 + 按日志硬规则回报 |

映射表在 §3.1,**照做即可,不需要你做归类判断**。

### ③ 抄一个数(§4,不要漏)

在一个**真实 CC 会话**里执行 `/context`,把 **MCP 相关那几行的原文**抄进 report。

> 这一步只需要你抄数,不需要判断。它是判定「CC 到底把 MCP 工具的什么塞进 context」
> 的唯一证据 —— 这个问题**读代码回答不了**(CC 闭源),而它决定后续 ⑤ 的形态。
> 本轮不删 tool,所以取不到差值,先把 ① 前的读数存下来。

---

## 三个必须停下来问的问题(不要自己决定)

| # | 问题 | 为什么不能猜 |
|---|---|---|
| **Q1** | `team_roster(manifest=True)` 是什么语义?"有地址"还是"查询"? | 决定它归 resource 还是留 tool。猜错 = 制造第二份错清单 |
| **Q2** | `context_read` 的 Panel 契约是否还有消费者?(`oc-cockpit` 已停 publish,d5b3e5f1) | 决定过渡期能否提前结束。**本轮无论如何不要删它** |
| **Q3** | `recall_notebook` 在 `intent/serve/recall_api.py:115` 和 `intent/serve/notebook_api.py:61` **重复定义、逐字相同** —— 哪个是活的? | 搬错文件等于没搬 |

**回报格式**:"Q1 我查到 X,据此建议 Y"。**不要**"Q1 我按 Z 处理了"。

---

## 怎么算成功

- `run-selftests.sh` 全绿
- 计划 §3.3 的 **A1–A6 六条**全过。其中 **A4 必须过** ——
  partner 身份读 `memory://global/*` 仍然被拒,**这条证明「列不列」的改动没渗进「能不能调」**
- Q1/Q2/Q3 在 report 里都有明确回答
- `/context` 的 MCP 读数原文已抄进 report
- **没有删除任何现有 tool;没有改动 `gate/persona.py` 的授权判定**

## 怎么算失败(以及失败时请额外贴什么)

| 失败 | 额外贴 |
|---|---|
| `run-selftests.sh` 在**动手前**就不绿 | 失败用例名 + 输出末 ~20 行。**先停**,这不是本轮引入的 |
| `ResourceSurfaceUnavailable` 抛出 | `pip show mcp` 的版本 + `python3 -c "import mcp; print(mcp.__file__)"` |
| A4 不过(权限渗漏) | **立刻回滚整个分支**,贴 `git diff` 里碰到 `gate/` 的部分 |
| A6 `/next` 跑不通 | `/next` 的完整报错 + 你改过的 `team/core/commands/next.md` diff |
| resource 读出来与对应 tool 结果不一致 | 两边各自的输出**前 20 行**(不要贴全文),以及 URI 原文 |

## 已知风险 / 不可逆动作

- **本轮全部改动都是加法**(新增 resource + 改文档措辞),回滚代价低:`git checkout -- <file>` 即可。
- ⚠️ **最大的风险是"顺手把老 tool 删了"** —— 那会同时破坏座舱契约(Q2 未定)并污染 §4 的观测基线。
  §0.1 把删除**明确排除**在本轮之外,请不要"看着没人用就顺手清理"。
- ⚠️ **`do.md:45-46` 那段纪律要保留**:"`team_surface` 已经零漂移、不要再维护静态角色目录"。
  改文案时只换承载物(tool → URI),**不要把这条判断一起删掉** —— 它是上一轮 P2 的成果。
- **不要 push 到 master**,推工作分支 `feat/disclosure-plane-p1`,由 dev 侧合。
- **若你在核心机上没有 repo 写权限**:把完整 diff 贴进 report(按日志规则控制篇幅,
  只贴改动文件的 diff,不贴全文),由 dev 侧落盘。**不要因为没权限就跳过验收步骤** ——
  A1–A6 和 `/context` 读数即使不落代码也要做,它们才是本单的主要产出。

## 顺便:本单不做但已列入计划的

②–⑦ 的规格写在计划 §5,**本轮全部不做**。列在那里只是为了让 ① 的实现不与它们撞车,
具体两条约束已写进计划:① **不改任何工具名**(那是 ⑤),① 新增的 resource **先不加 `@capability` 装饰器**(那是 ②),
但位置要能被扫到(统一放 `domains/<d>/<d>_resources_api.py`)。

## 顺便二:**不必等 brain-mcp 域优先重构**

如果你在核心机上看到 `brain-mcp-restructure-spec-and-plan.md` 那条线还没动,**不用等它** ——
本单与它**完全并行**,判据与三条实证写在计划 **§0.6**。一句话:
重构 W1–W3 是纯 `git mv` 且 `_paths.py` 已改成自动遍历(移动不破 import),
而本单是**纯读路径**、天然不进 W5(抽 `usecases/`)那个唯一的高风险阶段。

**唯一的配合动作**:新文件直接建在 `domains/<d>/` 的目标位置(域归属取自重构计划 §4.1 映射表,
计划 §3.2 已逐条列好)。这样本单对重构的迁移量贡献 = 0,也不会留下孤儿文件。
</content>
