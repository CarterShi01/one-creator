---
doc: design
title: "能力 kind 与物化 — 三类资源 · 手特化 kind(cc-plugin) · (kind×hand) 物化器现状与缺口"
status: current
adrs: ["0024", "0036", "0038", "0039", "0045", "0046"]
last_reconciled: "2026-06-23"
---

# 能力 kind 与物化(三类资源 + (kind×hand) 物化器)

> **本章状态:诊断 + 提议。** §1–§4 是**当前状态真相**(含已确认的缺口,带 `file:line`);
> §5 是**提议方向,待 ADR 决议、尚未实现**。起因:`/team enable` 对非标准 kind(cc-plugin/workflow/外部产品 agent)
> 的物化并不真生效——读码确认现有物化只为可投影原子(skill/mcp)跑通。本章把现状、根因、修法钉死,供后续 session 落地。
> 关联机制见 [`team-meta-model.md`](team-meta-model.md) §1-4(节点/资源/hand 轴/adapter)、[`platform-projection.md`](platform-projection.md)(投影机制)。

## 1. 立意:enable 一个资源,有三种本质不同的结局

OC 把"能力"统一塞进 `resources.yaml` 的 `kind:` 列表(skill/mcp/cli/plugin/toolset),`/team enable` 统一往
项目 `squad.yaml` 写一条。**但"物化"(把启用集真正落到手上)对不同 kind 是本质不同的过程**,不能用一套硬套:

| 类别 | 例子 | enable 应当干什么 | 物化器 |
|---|---|---|---|
| **可投影原子** | skill / mcp / rules | 投进 profile 配置(各手原生位) | ruler / frontmatter ✅ 已工作 |
| **手特化装备** | cc-plugin / cc-workflow / codex-plugin | 跑该 kind 在该 hand 上的**专属安装/写盘**过程 | (kind×hand) 物化器 ⚠️ 缺口 |
| **peer 产品 / agent** | codex 桌面"炒股专家"等独立产品 | **不**装进 profile;注册成 A2A/MCP peer 去委派,或闭口产品走 computer-use | 路由织物 / a-cu ❌ 未建模 |

> 判据:**装进我某个 role 的身份 = 装备**(前两类);**有独立 loop/入口、我去调用或委派 = peer**(第三类)。
> 把第三类硬塞进资源 enable 是范畴错误。

## 2. 手特化 kind:保留为命名 kind,把 hand 编进 kind 名(防漂移)

cc plugin 是学 CC 时引进的概念,**不是业界标准原语**,但它有真实位置:`team-meta-model.md` §2 用它当 `hand` 硬轴的
范例("plugin=cc 专属,改 hand → plugin 存不存在 → 解析变")。结论是**保留为特化 kind,但正名**:

- **改名 `plugin → cc-plugin`**,未来 `codex-plugin` / `codex-agent` 等同理。
- **把 hand 编进 kind 名 = 结构性不变式**:`cc-plugin` 这个名字本身钉死 `hand==cc`,hand 不再是一个可填错的 label。
- **修真 bug**:现 `resources.yaml` 里 plugin 条目标 `hand: '*'`(如 `team/core/resources.yaml:301`),与"plugin=cc 专属"
  自相矛盾——正是"hand 当可填 label 会漂"的症状。改名后此 bug 结构上不可能再现。

> 为什么不是"folding into profile":`team-meta-model.md` §1 钉死 `profile ≠ plugin`(agent *用* tool,agent ≠ tool)。
> 一捆装备不是一个 agent。
> 为什么不是"降成 install-bundle 散成原子":物化是 kind 特定的(§4),给特化保留一个**携带自己物化器**的命名 kind,
> 比打散更清楚——这是 cc-plugin 配当独立 kind 的根本理由。

## 3. 物化现状:逐 kind 实测 `enable` 结果(读码确认)

`/team enable X` = 往 `projects/<slug>/squad.yaml` 的 enabled 集写一条,门 live 读 → **即时生效零重启**;
**但这一步只改"启用集",本身不物化**(`team/bridge/cc/apply.sh:50` 注释)。真正物化分散两处,**无按 kind 的统一派发**:

| enable 什么 | 现在真实发生什么 | 生效? |
|---|---|---|
| **skill / mcp** | ruler / `apply.sh` 写进 profile frontmatter(`skills:` / `mcpServers:`,`team/bridge/cc/apply.sh:81-84`) | ✅ 真生效 |
| **cc-plugin** | `apply.sh`(per-project self_supplement)**无 `claude plugin install`**;真正装只在 `install-team.sh` **批量** time 跑 `claude plugin install <p>@<mkt>`(`team/scripts/install-team.sh:163`),还半推给"CC 启动按 settings 自己装"(`:213`)。**`/team enable` 一个 plugin 进项目 squad → squad 有 plugins 槽但没有任何东西触发装它** | ⚠️ **半残**:kind 认、per-enable 物化缺位 |
| **cc-workflow** | `squad.yaml` 槽位 = `{profiles, skills, mcp, plugins}`(`brain-mcp/selftest_squad.py:36`),**无 workflow 槽**;projector/apply.sh **零处理**。`/team enable <workflow>` → **什么都不会发生** | ❌ **完全没接** |
| **外部产品 agent** | 根本**不是 resource kind**,塞不进这个模型 | ❌ **范畴不对** |

## 4. 根因:派发只到 hand 层,self 内部缺 (kind×hand) 物化器表

`projector.py` 的派发**只到 hand 这一层**:`project(manifest, engine)` 按 `hands.yaml.projection.projector`
分流 `ruler | self`(`team/scripts/projector.py:190`)。**self 内部没有一张按 kind 的物化器表**:

- `self_supplement`(`team/scripts/projector.py:179`)**只是个指针**——返回 adapter 路径、打印"plugin/权限/hook 走 self_supplement",
  但**指过去的 `apply.sh` 并不真装 plugin**(§3)。"ruler 投不了的→self_supplement"(`:8`)只声明了意图,没有实现体。
- 于是:ruler 路径覆盖了可投影原子;self 路径**只**做了 skill/mcp frontmatter + hooks + settings + brain-mcp 注册,
  **plugin 的真安装漏到 install-team 批量、workflow 完全没人接**。

**根因一句话:物化缺一层"按 kind 的物化器派发"。** 现有抽象在 hand 上是 open-closed 的(加手=加 adapter),
但在 kind 上不是(加一种特化 kind 没有可填的扩展点,只能散落硬编码或漏接)。

## 5. 提议方向(待 ADR · 本 session 不实现)

把派发从"hand 一层"补成"**(kind × hand) 两层**":self adapter 内注册一张物化器表,enable 流程遍历 squad 启用集、
按 `(kind, hand)` 查物化器执行。

```
/team enable <res> → 写 squad enabled 集（kind 无关，已工作）
        ↓
物化 pass：遍历 squad，按 (kind × hand) 查物化器：
  skill        → ruler / frontmatter
  mcp          → ruler.toml / mcpServers
  cc-plugin    → CLAUDE_CONFIG_DIR=<profile> claude plugin install <n>@<mkt> + enabledPlugins   ← 装整捆 bundle
  cc-workflow  → 写/软链 .js 进 <profile>/.claude/workflows/                                    ← 现缺，补
  codex-plugin → codex 等价安装
  external-agent → 不物化进 profile；见下
```

**配套三件:**
1. **`squad.yaml` 加 `workflows` 槽**(并把 `plugins` 正名 `cc-plugins`),`selftest_squad` 同步。
2. **物化器是 (kind×hand) 表**,不是散落 if;`self_supplement` 从"指针"升为"真物化器注册表",per-enable 触发
   (不再只在 install-team 批量),保持 enable 即时生效语义。
3. **外部产品 agent 走 peer 轴**:暴露 MCP/A2A → 注册成 peer(`team-meta-model.md` §5 A2A Agent Card 已有结构),
   role 委派/调用,**不** enable 进 profile;闭口产品无 API → 只能 computer-use(a-cu/a-win)驱 UI,亦非资源 enable。

**不变式守门(沿用 §2/ADR 红线):**
- hand 编进 kind 名 → `hand` 不再可填错(防 `hand:'*'` 类漂移)。
- brain-mcp **0 改动**(物化全在 team adapter 层;不准加 if-platform / if-kind 分支进 L2 核心)。
- 路由面**不**感知物化:dispatcher 只按 role description 路由,workflow/plugin 是 profile 携带的装备,不进路由面
  (沿用 [`workflow.md`](workflow.md) 与 routing 退役 owns 的结论)。

## 关联
- ★ [`resource-model.md`](resource-model.md)(ADR 0047/0048)—— 本章三类(原子/手特化/peer)的**更根分层**:底座/资源(内容件·服务件)/profile;peer≈底座或服务件、原子=内容件。
- [`team-meta-model.md`](team-meta-model.md)(节点/资源/hand 硬轴/adapter/A2A 名片)· [`platform-projection.md`](platform-projection.md)(投影机制 · self vs ruler 后端)。
- [`workflow.md`](workflow.md)(cc-workflow 当 1.5 公民、不进路由面的上游论证)。
- ADR 0024(能力联邦)· 0036(底座对称 + projector 三段式)· 0038(/team↔/work 切分)· 0039(每项目 squad 中心化)。
- 代码锚点:`team/scripts/projector.py:179,190` · `team/bridge/cc/apply.sh:50,81` · `team/scripts/install-team.sh:163,213` · `brain-mcp/selftest_squad.py:36` · `team/core/resources.yaml:301`。
</content>
</invoke>
