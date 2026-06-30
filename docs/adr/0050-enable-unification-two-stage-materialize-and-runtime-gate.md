---
id: "0050"
title: "enable 统一:全局物化(阶段一)+ 运行期门(阶段二)+ squad 单写,策略内核 hand-neutral"
status: accepted
date: 2026-06-27
decision: "把四 kind(profile/skill/mcp/cc-plugin)的 enable 收敛成一个两阶段模型:阶段一『物化/全量』(install/onboarding 期按 roster 把资源铺到各手原生位,projector/install-team 干)+ 阶段二『运行期门』(PreToolUse 按本项目 squad 收窄)。`/team enable` 瘦身成只写 squad(squad-sync,四 kind 统一 --kind 入口),不再调 projector 物化。门统一拦 profile(Agent/Task)+ skill(Skill)+ mcp(mcp__*),策略从手里剥离成 hand-neutral 内核 squad_policy.py(decide + 每 kind 强度 DENY_WHEN_KIND_EMPTY),CC/Codex/未来 L2 复用同一内核、各写薄 adapter。cc-plugin 不设运行期门(其带的 skill/agent 由 skill/profile 门收窄)。"
why: "复盘 /team enable 发现它把两个范式塞进一个动词:profile 走『全加载+运行期门』(自洽、即时、零重启),而 skill/mcp/cc-plugin 走『projector→ruler 跨平台编译器』(重型 + 端到端没接通)。三处真 bug:① squad_set 写 squad、但 projector 物化读的是 roster(manifest_for_scope),两源错位 → enable 进 squad 的资源根本不驱动物化;② mcp 没有运行期门,squad.mcp 写了没人读;③ cc-plugin 的 per-enable 物化是死代码(projector `import materialize` 在 wave7 改名 plugins.py 后漏改 → 静默吞异常返回空)。根因 = 缺『阶段二运行期门』这一层,且 enable 误在阶段二动作上触发阶段一。统一后:源错位靠『enable 不再调 projector』消解(projector 永远读 roster 属阶段一);mcp/skill 补门即时收窄;cc-plugin import 一行修复。抽象上,策略必须 hand-neutral —— 物化目标是多个(hermes/codex/cc/未来 L2),策略只能有一份,加手=写薄 adapter 不重写内核。"
deciders: [founder, architect]
tags: [team, enable, squad, runtime-gate, materialization, two-stage, hand-neutral, glue-only, governance]
depends_on: ["0038", "0039", "0045"]
related_to: ["0033", "0034", "0036", "0041"]
agent: dev
model: claude-opus-4-8
session: "2026-06-27 复盘 /team enable 复杂性 → 两阶段统一 + hand-neutral 策略内核落地"
---

# 0050. enable 统一:全局物化(阶段一)+ 运行期门(阶段二)+ squad 单写

> **一句话(Y-statement)**:在「`/team enable` 把『全加载+运行期门』(profile)与『projector→ruler 跨平台编译器』(skill/mcp/plugin)两个范式塞进一个动词,且后者两源错位、mcp 无门、cc-plugin per-enable 物化是死代码,导致开个浏览器 MCP 又重又不闭环」的处境下,面对「物化目标是多个手(hermes/codex/cc/未来 L2)、策略只能有一份」的约束,我们决定**把 enable 收敛成『阶段一全局物化(读 roster)+ 阶段二运行期门(读 squad)』两阶段、`/team enable` 只写 squad、门统一拦 profile/skill/mcp、策略剥离成 hand-neutral 内核 `squad_policy.py`**,放弃「让 projector 读 squad 做 per-enable 物化」「每 kind 各写一套门逻辑」,以达成**四 kind 同构、即时生效零重启、加一只手=写一个薄 adapter**,接受**cc-plugin 暂不设运行期门 + skill 门采『采纳前宽』默认(非严格选 B)**的代价。

## 背景 / 问题(复盘)

`/team enable` 实测复杂且不闭环,读底层代码定位:

- **profile 这套自洽**:`apply.sh` 全加载所有角色到 `~/.claude/agents`(阶段一)+ `squad_gate.py` PreToolUse 按 squad 收窄(阶段二),门 live 读缓存 → enable 即时、零重启。
- **skill/mcp/cc-plugin 这套重且断**:`team.md` C 段让 enable 走 `squad_set` + `projector.py --apply`。但:
  1. **两源错位**:`squad_set` 写的是 enable 列表(`squad_api.py`),`projector` 物化读的是 **roster**(`manifest_for_scope`→`project_resources`)。把资源加进 squad 根本不驱动物化。
  2. **mcp 无运行期门**:`squad.mcp` 写了,运行期没人读 → 没有 per-project 收窄;mcp『能用』纯靠全局注册(`~/.claude.json`)的巧合。
  3. **cc-plugin per-enable 物化是死代码**:`projector.self_supplement` 里 `import materialize`,而该文件 wave7 已改名 `plugins.py` → import 失败被 `except` 静默吞 → 永远返回 `{}`。只有 `install-team.sh` 那条按路径调的批量物化还活着。

**根因**:缺『阶段二运行期门』这一层(只 profile 有);且 enable 误在一次阶段二操作上去触发阶段一(projector)。

## 决策(D1–D6)

| # | 决策 |
|---|---|
| D1 | **两阶段模型**:阶段一『物化/全量』(install/onboarding 期按 **roster** 把资源铺到各手原生位)+ 阶段二『运行期门』(PreToolUse 按本项目 **squad** 收窄)。两源回答两个不同问题(roster=宇宙里有啥 / squad=这项目开了谁),**不矛盾**。 |
| D2 | **`/team enable` 只写 squad**:四 kind 统一走 `squad-sync.py enable --kind <k> <名…>`,**不再调 projector 物化**。源错位靠『enable 不碰 projector』消解 —— projector 永远读 roster、只属阶段一。 |
| D3 | **统一运行期门**:门拦 profile(`Agent`/`Task`)+ skill(`Skill`)+ mcp(`mcp__*`);matcher `Agent|Task|Skill|mcp__.*`。**只 police OC 管辖资源**(管辖集:profile←`agents-library`、mcp/skill←`.oc/team.json` 候选),非 OC 工具(brain-mcp/内置 skill/通用 agent)一律放行。 |
| D4 | **策略 hand-neutral 内核** `squad_policy.py`(`render/_shared/`):纯函数 `decide(ref, squad, managed)` + `ResourceRef`/`Verdict` + kind 分类。零 I/O、零平台依赖。CC/Codex/未来 L2 各写**薄 adapter**(翻译平台事件↔裁决),**复用同一内核,绝不重写**。`squad_gate.py` 降为 CC adapter。 |
| D5 | **每 kind 强度差异化**(`DENY_WHEN_KIND_EMPTY`):profile/mcp = 严(空 squad=deny,选 B;mcp 是 founder 明确要的 opt-in);skill = 宽(空=passthrough,采纳任一后转严)—— 因 skill 多为『角色自带、subagent 隐式用』且未全局物化,严格 deny 会误伤。 |
| D6 | **cc-plugin 不设运行期门**:plugin 带的 skill/command/agent 由 skill/profile 门自然收窄;plugin 本身 enable 仅作 squad 记账。粒度门控留待真有需要再议。 |

并修两个 Phase-0 bug:**B1** `projector.py` `import materialize`→`import plugins`(self_supplement 复活);**B2 撤销**(原拟把 roster `a-* select: hand==codex` 放宽到 CC,实测会把重型远控 MCP 灌给每个角色 → 22 漂移;新模型下 a-* 已是 `resources.yaml hand:'*'` 候选+全局注册,靠门+enable 即可 CC 用,**无需改 roster 角色绑定**)。

## 架构分层(核心价值:多目标复用)

```
brain-mcp squad_api(权威存储,hand-neutral)  projects/<slug>/squad.yaml
                    │ squad_get / squad_set
   ┌─ _shared/(hand-neutral,整个 kind×hand 矩阵共享)─────────────────┐
   │  squad_policy.py    decide(ref,squad,managed) + 每 kind 强度       │
   │  squad_runtime.py   read_enabled / read_managed_resources(.oc/)   │
   └────────────────────────────────────────────────────────────────┘
        ├─ CC gate adapter(squad_gate.py)      classify + emit + profile源(agents-library)
        ├─ Codex gate adapter(未来)            classify + emit + profile源(各自库)
        └─ L2 gateway adapter(未来)            classify + emit + profile源
```

- **矩阵塌缩**:策略 + .oc/ 读取对整个 (kind × hand) 矩阵不变(`_shared/`);加一只手 = 只补**三件 hand-specific**(① classify 工具语法→ResourceRef ② emit 裁决格式 ③ profile 管辖集来源),不写 N×M 格、不碰内核。
- **Hermes 不在此矩阵**:它是脑/权威,编排时原生消费 squad(决定 spawn 谁),不需 PreToolUse 式外部门;门是给 CC/Codex/L2 这些需外部强制的手的。
- 阶段一物化已有干净的 per-hand adapter(projector + hands.yaml + cc/apply.sh / codex / ruler),本 ADR 不动。
- 内核住 `render/_shared/`,`cc/apply.sh` 把 `_shared/*.py` 与 CC adapter 一并平铺进 `~/.claude/hooks/lib/`(加一手=它的 adapter 自己拷同一 `_shared/`)。
- 部署入口 = **`oc-init --fresh`**(幂等总入口:pull + 检测平台 + 各平台 `dispatch.sh --apply`);**不直接跑子 `apply.sh`**。

## 为什么 / 取舍

- **为什么不让 projector 读 squad 修源错位**:那是把阶段一拉进阶段二、继续耦合。正解是让 enable 退出物化,projector 安心读 roster 做全量物化。职责清晰 > 少改一处。
- **为什么 skill 不照搬 profile 的严格选 B**:profile 由 founder/编排器显式 spawn,空=deny 安全;skill 被角色自带、subagent 隐式用,且当前 per-project ruler 投影而非全局物化,空=deny 会当场打断现有用法。`DENY_WHEN_KIND_EMPTY` 把『采纳前宽/采纳后严』做成内核策略原语,零回归且机制就位。
- **为什么 mcp 严**:这是 founder 复盘的初衷 —— 浏览器/远程控制类 MCP 不该在每个项目默认可用,opt-in 才对。非 OC 目录(无锚)与 brain-mcp 工具天然放行,不伤工作环。
- **代价**:cc-plugin 运行期粒度门控缺席(可接受);skill『全局物化』留作未来选项(若要 skill 也严格选 B,需先把候选 skill 全局物化到 `~/.claude/skills`)。

## 证据 / 落地

- 共享层 `team/materialize/render/_shared/`:`squad_policy.py`(策略)+ `squad_runtime.py`(.oc/ 读取);纯测试 `selftest_squad_policy.py`(**19/19**)。
- CC adapter `…/cc/hooks/lib/squad_gate.py` 瘦身成 classify+emit+profile源(其余复用 `_shared`)+ `squad-sync.py` 四 kind 泛化 + `hooks.yaml` matcher 拓宽 + `cc/apply.sh` 拷 `_shared`;门端到端测试 `selftest_squad_sync.py`(**20/20**,含 profile 零回归 + mcp/skill allow/deny/passthrough/fail-open)。
- Phase-0:`projector.py` import 修复(selftest PASS);`validate_roster` PASS。
- `team.md` C 段改写为四 kind 统一 `squad-sync --kind`,删 projector。

## 待决 / 后续

- 部署:`cc/apply.sh --apply` 把新内核/adapter/matcher 物化到 live `~/.claude`(本 ADR 落地后做)。
- Codex adapter:按同一内核写 Codex 侧 gate(其拦截机制与 CC 不同)。
- 若 skill 要升级到严格选 B:先全局物化候选 skill,再把 `DENY_WHEN_KIND_EMPTY["skill"]` 翻 True。
- 精化 ADR 0038(选 B 门)/0039(squad 存储)/0045(物化)中 enable 的散点表述,统一回指本 ADR。
