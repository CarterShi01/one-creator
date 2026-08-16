# 手 ↔ OC 接触面 —— 执行计划

> 设计见 [`docs/design/3-surfaces/progressive-disclosure.md`](../design/hand-oc-contact-surface.md)。
> 审视证据见 [`docs/briefs/hand-materialization-surface-audit.md`](hand-materialization-surface-audit.md) §1–§8。
> 原则:**渐进式暴露** —— 常驻只留入口,内容在被需要的那一刻才进 context。

**分七阶段,每阶段独立可验、独立可回滚。P0–P3 有依赖顺序,P4–P6 可并行插入。**

---

## 账(逐阶段累计)

| 阶段 | 动作 | 常驻字数 | 累计省 |
|---|---|---:|---:|
| — | 现状 | 20224 | — |
| **P0** | 删恒定注入 + 已死机制 | 19064 | 1160 |
| **P1** | 压 agent description | 18952 | 1272 |
| **P2** | `/do` 角色目录(L1) | 18952 | 1272 |
| **P3** | 重跑 `--apply`(40 角色) | 18952 | 1272 |
| **P4** | statusline 接线 | 18952 | 1272 |
| **P5** | `CLAUDE.md` 切分 | 4720 | 15504 |
| **P6** | MCP 薄面(引用 `HAND_SURFACE` 32 个) | ~1805 | **~18419(91%)** |

> ⚠️ **P1 必须先于 P3**。roster 现有 40 角色、已物化 23 个。
> 不压 description 就重跑 `--apply` → frontmatter 从 **1611 涨到 4445**。
> **P1 是解锁 P3 的前置条件,不是可选优化。**

---

## P0 · 止血(零风险,可立即做)

全部是"理由已消失"或"纯重复",**删掉不损失任何在用功能**。

### 动作

| # | 文件 | 动作 | 依据 |
|---|---|---|---|
| 1 | `team/materialize/compile/cc/hooks/report-back.sh` | **删**(含 `resources.yaml` 注册项) | 恒定文本,零新信息;回写该由 `/do` 流程保证 |
| 2 | `team/materialize/compile/cc/hooks/equip-init.sh` | **删** | 同上 |
| 3 | `team/materialize/compile/cc/hooks/equip-suggest.sh` | **删** | 与 #2 逐字同义,纯重播 |
| 4 | `.../hooks/session-start.sh` | 删【面身份】整块(第 53–70 行) | **ADR 0091 accepted** 已退役 hand/orchestrator 双面 |
| 5 | `.../hooks/session-start.sh` | 删 `CTX` 的祈使句尾巴(第 50 行) | `additionalContext` 拼进用户发言,模型分不出人话 |
| 6 | `~/.claude/hooks/oc-reflux-deposit.sh` | **删**(孤儿,settings 未接) | projector prune 漏网 |
| 7 | `team/materialize/compile/cc/cc-headless-guard.sh` | **删**默认关 | 计费前提被 `cc.sh` 自己更正推翻;ADR 0092 superseded→0094 |

### 验证

```bash
# 注入面应只剩【项目】身份 + 漂移
cd <一个有 .oc 锚且板上有活卡的项目>
OC_SESSION=1 bash ~/.claude/hooks/oc-session-start.sh | python3 -c \
  "import sys,json;print(json.load(sys.stdin)['hookSpecificOutput']['additionalContext'])"
# 期望:无「面身份」、无「先调 work_next…等我说 /next」
```

### 回滚
`git revert`;hook 是声明层文件,重跑 `--apply` 即恢复。

---

## P1 · 压 agent description(解锁 P3)

### 现状

`apply.sh` 第 80 / 89 行**用同一个 description 串**写两处:

```python
fm = ["---", f"name: {name}", f"description: {(v['description'] or '')[:200]}", ...]   # ← 进常驻 context
...
f"职责与边界:{v['description'] or ''}\n")                                                # ← 只在 agent 被调用时读
```

而**OC 从不使用自动委派**(用户打 `/do`,`/do` 决定派谁)——
`description` 唯一的用途就是让模型自动匹配。**这笔钱买的是不用的功能。**

### 动作

1. **`apply.sh` 第 80 行**:frontmatter 改用**短名**;**第 89 行正文保持全量不动**。
2. 短名派生(无需改 roster,零声明层改动):

```python
def _short(desc: str) -> str:
    s = re.split(r'【', desc or '')[0]        # 砍【交付物】/【不做】
    s = re.split(r'[:：]', s)[0]              # 取角色名
    s = re.split(r'[(（]', s)[0]              # 砍括号补语(避免半截截断)
    return s.strip(' ;;')[:14]
```

3. 支持 roster 可选字段 `short:` 覆盖派生结果(派生不佳时人工兜底)。

### 实测收益(全 40 角色)

| | 字数 |
|---|---:|
| 现状 frontmatter 合计 | **4445** |
| 派生短名合计 | **333** |
| **省** | **4112(93%)** |

样例:`architect` 76→5(`系统架构师`)、`dev` 105→5(`后端/实现`)、`qa` 89→2(`测试`)。
本次派生 **0 个**角色需要人工兜底。

### 验证

```bash
python3 - <<'PY'
import os,re
d='/home/claude-user/.claude/agents'
tot=0
for f in os.listdir(d):
    t=open(os.path.join(d,f),encoding='utf-8').read()
    m=re.search(r'^description:\s*(.*)$',t,re.M); tot+=len(m.group(1)) if m else 0
    assert '职责与边界' in t, f'{f} 正文丢了全量边界!'   # 正文必须仍是全量
print('frontmatter 合计',tot,'字  (期望 < 400)')
PY
```

**关键断言:正文里的【交付物】/【不做】必须原样保留** —— 只搬位置,不删信息。

---

## P2 · `/do` 拿到角色目录(L1)

description 压短后,选角色的信息必须在 `/do` 被调用时可得。

### 动作

- `team/core/commands/do.md` 增一段**角色目录**:`name · 交付物 · 不做`,**从 roster 生成**,不手写。
- 生成器可复用 `team/materialize/api.py: role_view`。
- 只列**本项目 scope**(`labels.project ∈ {None,'*',<slug>}`),不铺全 40 个。

### 验证
`/do` 正文含当前项目可用角色及其边界;`/do` 能正确选角色(跑一次真实派工)。

---

## P3 · 重跑 `--apply` + 修 projector prune

**必须在 P1 之后。**

### 动作

1. 补 `apply.sh` prune:现在只清 `settings.json` 里的 `oc-*` 条目(第 148–151 行),
   **不清 `.sh` 文件** → 产生 P0#6 那种孤儿。补成同时清文件。
2. 统一 `board-feedback.sh` 的 `find_board()`(会上溯父目录)与 `oc_project.oc_slug()`(不上溯)
   —— 两者注释都自称"同一份判据 DRY",实际不一致。
3. 统一两道门对"**没锚**"的解释:`oc-gate` 判"静默不管"、`squad-gate` 判"一律拒"。
4. `git pull && bash team/materialize/compile/dispatch.sh cc --apply`

### 验证

```bash
cat ~/.claude/oc/harness-version          # sha 应 == 仓库 HEAD
ls ~/.claude/agents | wc -l               # 40
ls ~/.claude/hooks/*.sh                   # 无 oc-reflux-deposit.sh、无 equip-*/report-back
```

---

## P4 · statusline 接线(L3 人的通道)

**当前 `statusLine` 完全空置,OC 从未使用。** 这是"给人看的东西不进 agent context"的落点。

### 动作

1. 新增 `team/materialize/compile/cc/statusline.sh`,输出一行:
   `OC one-creator · 2 待你YES · ⚠物化漂移`
2. `apply.sh` 写 `settings.json` 的 `statusLine`。
3. **B7 漂移自检脱离 gate-B** —— 它是**纯本地 git 比对**,不需要 brain、不需要板。
   现在挂闸后面,brain 一挂**信号和噪音一起被关掉**。
   ⚠️ 原文举的例子("装 23 要 2 交集 0")经 2026-08-08 核心机复测证实是**误诊**
   (`oc-revolution`/`team-builder` 是 `hand:hermes` 原生角色,天然不该有 CC agent 形态,
   0 交集是设计使然;详见审视 brief §8 实测②③的更正)。但结构性论点本身不受影响——
   同一轮会话里**真实存在**的例子是 brain-mcp 注册端点本身坏了(占位符 `x` 主机名,
   被"尊重既有注册"逻辑原样保留了好几轮 `--apply`),而 gate-B 一旦判"brain 不可达"就
   连这条注册坏掉的诊断信号都一起噤声,得手动 curl/MCP 握手才挖得出来。改为无条件跑,
   输出到 statusline,论点仍然成立,只是换一个真实发生过的例子。

### 验证
断开 brain → statusline 仍能报漂移;agent 的 context 里 **0 字**。

---

## P5 · `CLAUDE.md` 切分(最大一块,15504 字)

**这是唯一没有 projector 的注入面** —— 没有声明层、没有闸、没有版本戳、没有漂移检测。

### 动作

1. 常驻只留**托管块种子**(~200 字):项目一行 + 指针("要活/上下文/队友 → `/next` `/do` `/brain`")。
2. 其余四段各转一个 **skill**(L1 按需读):
   - ① 使命 / 第一性(**注意**:这段可能仍需常驻,待判)
   - ② ADR 0081/0097 执行摘要 → `oc-execution-model`
   - ③ 跨机协作纪律 → `oc-cross-machine`
   - ④ 用户维度规格 → `oc-user-dimension`
3. 托管块由 `project/materialize/compile/apply.py --rules` 投,让它**可核算、可检漂移**。

### 未决(需创始人裁)
- ① 使命段留常驻还是也转 skill?**这是唯一真的"每个会话都为真"的内容**,建议留但压缩。
- 切分边界:按 ADR 主题切(现方案)还是按任务类型切?

### 验证
`wc -c CLAUDE.md` 常驻部分 < 2500;四个 skill 能被 `Skill` 工具正常调起。

---

## P6 · MCP 薄面(需 brain-mcp 侧配合,最重)

> ⚠️ **2026-08-08 重写。** 原计划第 1 步是「统计真实调用分布,定手面工具集」——
> **这条前提整条作废**,理由见设计文档 [§4a](../design/hand-oc-contact-surface.md#4a-a2-的判据引用既有声明不自造清单2026-08-08-定稿)。
> 一句话:**权威声明早已存在**(`brain-mcp/gate/persona.py:191` `HAND_SURFACE`,32 个,带具名常量判据),
> 不该由调用频次推导,也不该由我重新分类 —— 凭判断猜的 24 个与权威 32 个**差了 14 个(44%)**。

### 动作

1. **直接引用 `persona.HAND_SURFACE`(32 个)**作为手面工具集,**不自造第二份清单**
   (自造 = 第二份真相源,必漂移)。其余 55 个是管理面。
2. 管理面 → `/brain` 或 subagent inline(官方文档:subagent 内联定义 MCP,主对话不吃 tool description)。
3. **`recall_board` 需单独设计**:它 `view='mine'` 手可用、`view='list'/'boards'/'digest'` 仅座舱,
   **门控单位是「工具+参数」不是「工具」**,而它是调用量第一(22.2%)必须留在薄面 ——
   扁平的工具名清单表达不了这件事。这是 A2 省不到底的真实原因。

### 账(实测)

| | 字数 |
|---|---:|
| 87 全量(deferred 名单态) | 2704 |
| 32 `HAND_SURFACE` | **1008** |
| 省 | 1696(63%) |

### ⚠️ 必须写进 ADR 的澄清

**这是「清单」收窄,不是「权限」收窄。** ADR 0091 说"认证通过即全能力"——那是**权限**;
列不列在某个会话的 context 里是**上下文**。**不列 ≠ 拒绝**,手真要用照样能调。
这正是 0091 §4 自己给的 `denied → default`。

**不写清楚这条,P6 会被误读成恢复 0091 退役的能力分级。**

### ⚠️ `HAND_SURFACE` 今天已无强制力(实测,别当它还在生效)

`gate/surface.py::surface_for()` **无条件返回 `FULL_SURFACE`**、`is_cockpit()` **恒真** ——
这是 ADR 0091 的**正确实现**。于是 `server.py` 里所有 `PERSONA.X <= _surface` 恒真,
persona 的 frozenset 退化成**词汇**,闸已拆除。

所以 P6 要么把 `HAND_SURFACE` **复活成 listing 声明**(推荐:它已带判据与维护纪律),
要么明确接受它只是 advisory。**不能假装它还在生效。**

### ⛔ 未完成:P6 可能整条被 ADR 0091 堵死(2026-08-08 查到一半,待续)

查 CC 官方 MCP 文档后发现两件事,**足以动摇 P6 的可行性**:

**① tool search 默认开着,而且已经省掉了 89%。** 官方原文:

> Tool search keeps MCP context usage low by deferring tool definitions until Claude needs them.
> **Only tool names and server instructions load at session start.**

实测本会话(`ENABLE_TOOL_SEARCH` 未设 = 默认启用,工具确为 deferred):

| 态 | 字数 |
|---|---:|
| 仅工具名(**当前实际态**) | **2704** |
| + 全部 description(若不 defer) | 23690 |
| **tool search 已省** | **20986(89%)** |

也就是说 A2 那 2704 **已经是地板价**了 —— 贵的部分(schema/description)早就不在 context 里。

**② CC 没有「自建 MCP 服务器的按工具过滤」这个客户端机制。** 通篇只有:
- claude.ai **connectors** 的 org 级 per-tool 控制(`blocked` → filtered out before Claude sees it)—— **不适用于自建 server**;
- `allowed-tools`(skill)/ `tools`(subagent)/ permission 规则 —— 这些管**能不能调**,不管**列不列**。

**→ 于是 P6 的减法只剩服务端一条路:让 brain-mcp 少注册 55 个工具。
但 MCP 里「不在 tools/list」≈「调不到」—— 那就是权限收窄,正是 ADR 0091
「32 个面闭集塌成一份工具清单」明确退役掉的东西。P6 与 0091 在这里正面冲突。**

**待判(下次接着做)**:
1. 「管理面经 `/brain` → Hermes 仍可达」算不算保住了 0091 的"认证即全能力"?
   —— 若算,P6 可做但必须写 ADR 说清"能力经另一条路保留";若不算,P6 应**撤销**。
2. 若撤销 A2 这条:合计从 ~1805 回落到 **~2800 左右**(A2 保持 2704),省幅约 86% —— 仍然成立,
   只是 A2 不再贡献。**这不影响 P0–P5 任何已落地的部分。**
3. 可做且无争议的替代:给 brain-mcp 补 **server instructions** 字段(官方:
   "Server instructions help Claude understand when to search for your tools")——
   纯增益、不减能力、正是 tool search 时代的正确姿势。

### 交叉验证:做不了(如实记录,别当它通过了)

原想用审计日志验"有没有手调了 `HAND_SURFACE` 之外的工具"。**这个检查不成立**:
`hermes-home/audit/tool-calls.jsonl` 754 条的 `hand` 与 `principal` **全是 `(未声明)`**,
区分不出"手越界"与"座舱调座舱工具"。日志里确有 62 次落在 `HAND_SURFACE` 之外
(`team_discuss` 36 · `kanban_sweep` 10 · `memory_write` 9 · `squad_get` 6 · `kanban_claim` 1),
但**无法归因**,既不能判定漂移也不能判定正常。

> 归因缺口本身是已知在修的:`oc_usage.record()` 的 storage-convergence M4 改动
> 刚给用量信封补了 `user` 字段,理由原文是"**有 hand 没有 user**"。审计日志这边同款缺口尚未补。

---

## 建议起手顺序

**P0 → P1 → P2 → P3** 一条线走完(止血 + 解锁重物化 + 修漂移),这段风险最低、收益确定。
**P4** 可随时插入(独立)。
**P5 / P6** 各自有未决项,建议单独开工。

---

## 不做的

- **codex 侧验证**(创始人 2026-08-07 明确暂缓)。本计划只投 CC;
  codex 若只有 `AGENTS.md` 一条常驻通道,需另开一支。
- **B6 `~/.oc/runner/`**:ADR 0094 仍 proposed,另议。
- **B2/B3 两门合一**:实测每次 28ms / 26ms,**可忽略**,不值得为此改动。
