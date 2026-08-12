# e2e 重设计 —— persona 全旅程与命令面全覆盖 · 规格与执行计划

> 当前设计：[`e2e/DESIGN.md`](../../e2e/DESIGN.md) · 验证面全局：[`verification-plane.md`](../design/verification-plane.md) ·
> 手的接触面：[`hand-oc-contact-surface.md`](../design/hand-oc-contact-surface.md) ·
> 命令面 spec：[`team/core/commands/README.md`](../../team/core/commands/README.md) ·
> **姊妹篇（先并入、后一起改）：[`journey-e2e-spec-and-plan.md`](journey-e2e-spec-and-plan.md)**
>
> **状态(2026-08-12)：提案 → 与既有 L6 规格合并后的第二版。** 现状诊断部分全部经代码实测，不引文档结论。

## -1. 并入说明(2026-08-12 补记 —— 这段解释为什么本文档中途改了编号)

本文档第一版写完、创始人已批准架构裁决(§2.0 两层)之后，实施中才发现
[`journey-e2e-spec-and-plan.md`](journey-e2e-spec-and-plan.md) 是一份**已批准、状态
`ready-for-implementation`、且已经真实部分实施**的规格 —— `e2e/journeys/` 目录已存在
三条真旅程(`j1-do-real-llm.sh` / `j6-project-boundary.sh` / `x1-hitl.sh`)，配套
`e2e/lib/{llm,calls,budget,noise}.sh` 四个断言库已经能跑。**这不是本文档发明的 L6，
是同一层的另一半**，初版调研没查到，是本文档的失误，不是设计分歧。

两份规格**编号直接撞车**：那份规格自己的场景矩阵(§4.5.4)用 `J1`(`/do`)–`J10`(多卡 DAG
+混合手)、`X1`(HITL)–`X6`(面间对账)，与本文档第一版的 `J0`(接入页)–`J9`(跨手)**字面同名、
语义完全不同**。创始人裁决(2026-08-12)：**合并为一份，本文档重新编号**，
不占用已被那份规格实际使用的 `J`/`X` 前缀。

**合并后的关系**（两条轴，同一层，同一套 lib，不是两个系统）：

| 轴 | 编号 | 回答什么 | 深度 vs 广度 |
|---|---|---|---|
| 既有(`journey-e2e-spec-and-plan.md`) | `J1–J10` / `X1–X6` | `/do`+`/next` 精不精准、并发下会不会串、跨面(座舱↔CLI)对不对账 | **深**:一条命令链的多种病理 |
| 本文档(下称"M 轴") | `M0–M9` | 一个完全不懂的人，从接入页开始，把十个命令依次用一遍会不会卡住 | **广**:十个命令各摸一遍 |

`M` 轴**复用** `e2e/lib/{llm,calls,budget,noise}.sh` 的四类断言(调用序列/操作预算/
并发噪声/成本)，不重造；`M` 轴独有、`J/X` 轴没有的是：**persona 声明**(演员=裁判同源)、
**冷启动/接入页作为被测项**、**portal 作为一等验证通道**、**三桶反馈归类**。
这四条会反过来**回补**进 `journey-e2e-spec-and-plan.md`(见 §7 末尾)。

以下正文除已标注"并入后更新"的段落外，保留第一版原文（含诊断部分——那些都是实测，不受此次合并影响）。

## 0. 目标与完成定义

让 e2e 能回答一个现在答不了的问题：**一个不懂 OC 怎么用的初级开发工程师，
从座舱「接入」页开始，把整套系统用一遍，会不会卡住、卡在哪、系统够不够用。**

完成定义（五条，缺一不算完）：

1. 起点是**冷启动**：他的全部信息只有「接入」页，装手不许在脚本里硬编码；
2. 10 个命令在 **CC 与 Codex 两只手上都被真手真敲过**，且有闸保证新命令不能零覆盖上线；
3. 每个 hand 侧动作都有**对应的 portal 状态验证**（不是人肉 record）；
4. 跑完产出一条**可视化时间线**：每步敲了什么 → 系统状态怎么变 → portal 上看到什么 → 判定；
5. 反馈分三桶落地：**bug（直接修）· gap（功能不够要补）· friction（能用但费解）**。

## 1. 现状诊断（全部经代码实测）

### 1.1 已有三层与 lib 资产 —— 健康，不推倒

| 层 | 位置 | 实测规模 | 回答什么 |
|---|---|---|---|
| 功能断言层 | `e2e/cases/` | 11 个 `.sh`，~105 个 `tc_*` | 这个工具还能不能用 |
| 旅程层 | `e2e/scenarios/s0–s9` | 10 个 `journey.sh` | 一条流程能不能走通 |
| 全景层 | `e2e/scenarios/p0–p4` | 5 组 + 完整 lib | 多入口穿插是否自洽 |

`scenarios/lib/` 里已经有的件（**都验证过，重设计一律复用，不重造**）：

| 件 | 它已经解决了什么 |
|---|---|
| `actor.sh` | 真 `claude -p` 盲测 actor：session 续跑、成本三重门、persona 注入位已预留 |
| `codex-actor.sh` | Codex 手 |
| `live-panel.sh` | **真前端 + 真 panel + 真脑**，登录用自签口令（不碰生产口令）——「portal 可自动验证」的前提已就绪 |
| `browser-probe.mjs` | 浏览器臂 |
| `judge.py` | 独立 judge（跨厂 8317，降级 claude 独立会话，如实标注 model） |
| `preflight.sh` | 能力探活，导出 `CAP_*` 决定 run/skip |
| `wipe.sh` | 卸载（= 缺失动词 `oc leave` 的原型） |
| `aggregate.py` | 汇总 |

> **判断：不推倒重来。** 三层结构与 lib 都健康且被验证过（glue-only 纪律）。
> 缺的是**一层贯穿的 persona 旅程**，和**三个把已有资产接起来的闸**。

### 1.2 缺口一 —— 命令面有一半覆盖是假的（最严重）

命令闭集经**真实投影器**取得（`emit.commands_for_hand()`，非文档清单）：
三只手都是同一组 10 个，形态由 capability-matrix 决定 ——
`claude-code: native`（`~/.claude/commands/*.md` slash）·
`codex: degrade`（`$CODEX_HOME/oc-commands/*.md` + AGENTS.md 指针，**无 slash**）·
`hermes: skip`（直接用 Brain MCP 工具面）。

实测「被真手敲过」的覆盖：

| 命令 | 真手旅程覆盖 | 备注 |
|---|---|---|
| `/team` | ✅ 6 个旅程 | |
| `/work` | ✅ 5 个旅程 | |
| `/brain` | ✅ 4 个旅程 | |
| `/learn` | ✅ 2 个旅程 | |
| `/project` | ⚠️ 1 个（s0，仅安装期） | |
| **`/ask`** | ❌ **0** | 使命 2×2「人→agent · 编译」 |
| **`/do`** | ❌ **0** | README 明写的**默认人机入口** |
| **`/next`** | ❌ **0** | README 明写的**默认人机入口** |
| **`/result`** | ❌ **0** | 使命 2×2「agent→人 · 编译」 |
| **`/ocgoal`** | ❌ **0** | 全仓零出现 |

这五个命令在 e2e 里的**全部**存在形式是：

```bash
[ -f "$REPO_DIR/team/core/commands/do.md" ] || ok=0      # 文件在不在
printf '%s' "$next" | grep -q "$must"                     # prompt 正文有没有这句话
```

**只验了「命令文件存在且说得对」，从没验「敲下去会发生什么」。**
而 `/do`+`/next` 是默认人机入口，`/ask`+`/result` 是使命 2×2 里「编译」那一列的两格 ——
等于 **OC 作为上下文编译器的主干，从来没有被真人旅程验过一次**。

这正是本仓自己反复警告的形状（`verification-plane.md`：判据说谎比没有判据更糟；
ADR 0112：一条没人跑的回滚路径不是安全网）。

### 1.3 缺口二 —— portal 那一跳靠人肉

旅程层**完全没有浏览器**；全景层有浏览器臂，但按「面」组织（三面同真 / 一张卡的生命周期 /
红队 / 两种分辨率 / 降级），不是「我刚在 hand 侧做的这件事，portal 上应该长什么样」。
`run.sh record <id> pass|fail` 的人工回填至今仍是 browser 用例的主路径。

`DESIGN.md` 自己写明了原因：bash 起得了 `claude -p`，但调不了 a-browser。
**但 `live-panel.sh` 已经把这个前提改掉了** —— 真前端 + 真 panel + 真脑 + 自签登录已经跑通，
Playwright 也已在 `cockpit/web/node_modules` 里（`preflight` 的 `CAP_BROWSER` 就在探它）。
缺的只是把这两件接起来的那一步。

### 1.4 缺口三 —— 没有 persona，judge 的分没有标尺

`actor.sh` 注入的是**最小身份**（"你在用 one-creator + 有这些入口"），没有能力档位。
于是 `judge.py` 的 `usability` 分没有标尺：**对谁易用？**
一个不知道自己是谁的 actor，给出的摩擦反馈无法归因 —— 是系统难用，还是这个 actor 恰好不懂。

### 1.5 缺口四 —— preflight 探「能不能连」，不探「跑的是不是这份代码」

2026-08-12 实测：容器 bind-mount 源码但**不热重载**，`brain-mcp-orchestrator` 跑的是
8 小时前启动的进程，而当天 06:33 有一次改动 Storage 语义的提交。
**前半程测试结论全部作废、重跑。**

`cockpit/DEPLOY.md` 的排障表里有「跑的是旧进程」这一条（且注明它历史上出现过），
**e2e 没有继承这条判据**。`preflight.sh` 现在只探端点可达性。

## 2. 重设计

### 2.0 架构终局：**两层，journeys/ 内部两条轴**（创始人授权本人裁决，2026-08-12；并入后修订）

判据回到使命句：`s-*` 按**功能面**切（安装面/资源面/流程面），`p-*` 按**穿插形态**切
（三面同真/红队/降级）—— 这两种都是**按系统内部结构切的**。
而 `CLAUDE.md` 第一性写着接收者是人，且明确批评「要求用户先给自己做内部分类」。
**按人的时间线切才是第一性的**。

`journeys/` 已经是那一层（`journey-e2e-spec-and-plan.md` 立的），只是目前只有一条轴
（`J/X`，深度优先：把 `/do`+`/next` 摸穿）。本文档加**第二条轴**（`M`，广度优先：
把十个命令依次摸一遍），**同一个目录，同一套 lib，不是两个系统**：

```
e2e/
├── cases/       回归层 —— 机器判据 · 免费 · 无 LLM。答「还能不能用」  ← 不动
├── persona/     persona 声明(演员 = 裁判同源)                        ← 新增，M 轴专用
├── journeys/    L6 真模型旅程层 —— 两条轴，同一套 lib(llm/calls/budget/noise)
│   ├── j*.sh x*.sh   既有:`/do`+`/next` 深度矩阵(不改名、不移动)
│   ├── m0–m9.sh      新增:persona 广度矩阵(本文档主线，避开已占用的 J/X 前缀)
│   └── neg-*.sh      两条轴共用的负例(既有规划)
└── scenarios/   s0–s9 / p0–p4 —— 保留原样，不移动、不改名(§4 标注与 journeys/ 的关系)
```

**迁移策略：`s-*`/`p-*` 原地保留，不做一次性大搬迁** —— 仓里有「搬家不夹带重构」的纪律，
一次性搬会让 rename detection 失效、diff 变成不可读的一大坨。

### 2.1 主线 `journeys/m0–m9.sh`（M 轴）—— 一条有因果的时间线

**前提（创始人设定）**：这个人的**全部**起点信息 = 座舱的「接入」页。
他照页面把手装上，然后用 `/brain` 问怎么用。**除此之外什么都不知道。**

> ⚠️ 这条前提让**「接入」页本身成为被测项**。
> 现有 `s0-onboard` 是在脚本里**硬编码** `curl -fsSL http://<脑>:8932/oc | sh` ——
> 那等于把被测的那一页跳过去了。M0 必须让 actor **读页面、照页面做**；
> 页面说不清楚 → 他第一步就卡住 → 那是 bug/gap，不是他笨。

| 步 | 命令 | 这个人在干什么 | portal 侧应看到 |
|---|---|---|---|
| **M0** | —（浏览器） | 打开「接入」页，**照页面指引**装手 + join 项目 | 接入频道；装完后自己是可见的手 |
| **M1** | `/brain` | **「我完全不懂这东西，怎么用？」** | —（**可发现性第一道判据**：他不懂，系统接不接得住） |
| M2 | `/ocgoal` | 我该往哪使劲 | 目标频道 |
| M3 | `/project` | 这个项目在 OC 里是什么 | 项目频道 |
| M4 | `/ask` | 有个想法，落地前先推敲 | —（零存储，这是判据本身） |
| M5 | `/do` | 同一句意图 → WorkItem + DAG；**`/team` 咨询配队作为子项** | 任务频道看到图 |
| M6 | `/next` | 现在轮到我什么 → 领卡执行 | 收件箱 |
| M7 | `/result` | 按 **M4 写下的关注点**逐条判定 | 任务频道终态 |
| M8 | `/learn` | 沉淀回流 | 收件箱出现审批项 |
| M9 | 跨手 | Codex（**无 slash**，读 `oc-commands/` spec）接同一块板上一张卡 | 任务频道 holder 变化 |

> ★ **M4 的关注点 → M7 的判定，是同一条数据的往返。**
> 这直接测使命句的「两种分辨率」：人写下的关注点，能不能在结果侧被**保真地**还回来。
> 这是 `p3-two-resolutions` 想测、但没落到具体命令上的那件事。

> ★ **M9 的价值在形态差异**：同一套命令语义，CC 有 slash、Codex 只有本地 spec + 指针。
> 「两只手拿到的是同一套语义」这条不变量，只有跨手同板才验得到。**M9 与既有 `J9`(多卡 DAG
> + 混合手)测的是同一个方向的不同粒度** —— M9 只验"语义一致"，J9 验"DAG 正确性"，
> 不重复、互补。

> **`/team` 不在主线单列**（创始人裁决）：它是 `/do` 流程里的子项
> （装备推荐与配队已折进 `/do`，见 `cases/equip.sh` EQ09）。
> 作为**独立域入口**的 `/team` 另开一条测试脚本单测(执行时定)。
>
> **2026-08-12 补记(执行时的取舍)**：`/team` 作为独立域入口的真手覆盖，
> `s1-team-learn`(咨询→enable→隔离→deposit→ack promote→install→新会话验证角色真变强)
> 已经摸得很深，`/do` 的配队子项也在 M5 里间接验过(拆图时读 `team_surface` 挑角色)。
> 鉴于 M0/M1/M2-M7/M8-M9 已经产出了足够扎实(且足够贵)的发现，`/team` 专属 M 轴脚本
> 本轮**不再单独写**——不是被遗忘，是显式判断"边际收益不够高、已有 s1 覆盖"后的取舍。
> 留给下一轮：若要补，判据是"s1 没摸到但 M 主线摸到的那类东西"(比如 `/team` 在
> `/do` 里被临场调用、而不是显式敲 `/team` 时，行为是否一致)。

> **M 轴复用既有 lib，不重造**：需要调用序列断言时用 `e2e/lib/calls.sh`
> (`calls_expect`/`calls_forbid`/`calls_order`)；需要操作预算时用 `e2e/lib/budget.sh`；
> 成本上限用 `e2e/lib/llm.sh` 的 `llm_cost_under`。M 轴的驱动机制仍走
> `scenarios/lib/actor.sh`(session 持久、`--resume` 续跑)而不是 `lib/llm.sh`(单发)——
> 因为 M0→M9 是一条连续的人物故事，需要跨步骤记住上下文，这是 `actor.sh` 而非
> `llm.sh` 的强项；但断言技法(序列/预算/成本)两边共用同一套 lib。

### 2.2 手的范围：只测 CC + Codex，Hermes 不在本轮

创始人裁决：**Hermes 作为平级手本轮不测。**

这与命令面的事实一致 —— `hands.yaml` 里 `hermes.projection.emit.command = skip`，
**Hermes 侧根本不存在 slash 命令**（它在常驻 loop 里直接用 Brain MCP 工具面）。
所以「模拟用完所有命令」这件事在 Hermes 上不成立，本轮排除它没有覆盖损失。

| 手 | emit.command | 本轮 | 形态 |
|---|---|---|---|
| `claude-code` | `native` | ✅ 测 | `~/.claude/commands/*.md` slash |
| `codex` | `degrade` | ✅ 测 | `$CODEX_HOME/oc-commands/*.md` + AGENTS.md 指针，**无 slash** |
| `hermes` | `skip` | ⏸ 不测 | 无 slash；直接用 Brain MCP 工具面 |

### 2.3 persona 成为一等声明 —— `e2e/persona/junior-dev.yaml`（已实现，冷启动版）

> 这段 2026-08-12 按创始人裁决改过一版:persona 从「对 OC 有一定了解」改成
> **「完全不懂 OC 怎么用」**——一个已经会用的人测不出可发现性。
> 实际内容以 `e2e/persona/junior-dev.yaml` 为准(本节只摘要,别在这里维护第二份)：

```yaml
id: junior-dev
title: 初级开发工程师(完全不懂 OC 怎么用)
starts_from:               # 他的全部起点信息,不许在别处偷偷多给
  surface: cockpit portal 的「接入」频道
  then: 照页面指引装手 → 敲 /brain 问「这东西怎么用」
knows: [...]                # 会写代码/git,仅此而已
does_not_know: [...]        # 十个命令干嘛的、WorkItem vs Card、board 两段式……
stops_when: [...]           # 报错没给下一步 / 同件事两个入口 / 系统说完成但界面找不到证据
judges_by: [...]            # judge 的标尺 = 同一份(演员与裁判同源)
finding_kinds: {bug, gap, friction}   # 三桶反馈的归类判据
```

**同一份 persona 三处消费**（actor 演什么 / judge 按什么打分 / findings 怎么分类），
经 `e2e/persona/render.py` 统一渲染，不各写一份措辞。`actor.sh`/`codex-actor.sh` 的
`--persona-id` 已接线；`judge.py` 的 `--persona`(或自动从 `results.jsonl` 探测)已接线。

### 2.4 三个闸

**闸 A · 命令覆盖闸**（扩展 `run.sh audit`）
闭集从 `emit.commands_for_hand(hand)` **代码派生**（不是手写清单），
对照 m-* 旅程步骤声明的 `uses:` 字段，**少一个就红**。
新加命令没有真手旅程覆盖 = 编译失败。
这复用仓里已验证的「声明↔现实漂移即红」纪律（`run.sh audit` 现有的 `CASES.md ↔ tc_` 对齐是同一形状）。

**闸 B · 代码新鲜度闸**（`preflight.sh`）✅ **已实现**
判据用**文件 mtime**，不用 `git log` 的 commit 时间——commit 时间是坏判据
（`git rebase`/`checkout` 会改写它而内容没变，实现时真被这坑撞过一次）。
`preflight_freshness` 比对 `$PF_FRESH_PATHS`(默认 `brain-mcp storage`)下最新文件 mtime
与被测容器 `StartedAt`；`preflight_require_fresh` 作为闸，未过默认 block，
`OC_E2E_ALLOW_STALE=1` 可显式豁免但**报告里必须标注「测的是旧进程」**。
判据来源：`cockpit/DEPLOY.md` 排障表已有的同名故障（2026-08-12 本人也真撞过一次）。

**闸 C · 双通道闸**（step 的标准形状）
每个 m-step 必须同时给出：
- **Zone-0 断言**（MCP 真值，免费）
- **portal 断言**（`live-panel.sh` 起真前端 + Playwright 截图 + DOM 断言）

两者缺一，该步只能记 `partial`，**不能记 pass**。

### 2.5 产物：可视化时间线

每步落 `{hand 动作, Zone-0 快照, portal 截图, judge 判定}`，聚合成一个 HTML 时间线。
人扫一眼就知道：哪一步敲了什么 → 系统状态怎么变 → portal 上他看到了什么 → 判官怎么说。

这是「可视化整个过程」的落点，也是这套 e2e 唯一给**人**看的产物
（其余产物都是给机器/judge 的）——符合两种分辨率的纪律。

### 2.7 反馈分三桶（扩展 `judge.py`）✅ **已实现**（判据在 persona 声明里，见 §2.3）

judge 原来出 `correctness / usability / as_expected` 三个分 + 一句 `verdict`。
现在给 `--persona` 时额外要求结构化 `findings[]`：

```json
"findings": [
  {"kind": "bug",      "step": "M3", "what": "...", "evidence": "..."},
  {"kind": "gap",      "step": "M5", "what": "功能不够，需要补", "evidence": "..."},
  {"kind": "friction", "step": "M2", "what": "能用但要懂内部概念", "evidence": "..."}
]
```

三种不同**行动**：bug→直接修 · gap→补功能 · friction→改提示词或文档。
归类判据来自 persona 的 `finding_kinds`（演员与裁判同一份，不会各判各的）。
不给 `--persona` 时仍走原来的自由文本 `notes`，向后兼容。

### 2.8 顺带收的四条（2026-08-12 实测暴露，创始人已批）

| # | 问题 | 处置 |
|---|---|---|
| ③ | harness 内两条 CC 调用路径分叉：`actor.sh` 设 `OC_SESSION=1`，journey 里裸 `claude -p` 不设 → 后者 MCP 鉴权直接失败 | CC 调用收敛到 `actor.sh` 唯一入口，禁裸 `claude -p` |
| ④ | 19 位 `run_id` 模型抄错（haiku 抄错，Sonnet 连抄错三次）—— 结构性风险，非模型档问题 | harness 提供脚本化回写，大整数 ID 不经模型手抄；`DESIGN.md`「mock 覆盖能力（诚实边界）」表加一行 |
| ⑤ | 判据随迁移腐烂（本轮修了 4 处：`recall_board(project=)`、`team_commit(board=)`、`hand=none`、隔离变量新名） | 同闸 A 思路：跨仓判据一律从代码派生，不手抄 |
| ⑥ | 三手矩阵前提在当前环境不成立（远程机 SSH 全部不可达，本轮用本机 codex 代跑） | `SCENARIOS.md` 写明降级路径；报告如实标注「跨手是本机代跑」 |

> **不做**：生产数据隔离（创始人 2026-08-12 裁决：现阶段不担心污染）。
> `oc_paths.oc_ledger()` 系列缺隔离逃生舱的事实已记录在案，但不作为本次改造范围。

### 2.9 重置粒度：把「wipe」这个词拆成三个，冲突就没了 ✅ **已实现**（`reset_project`/`reset_project_verify`，`journey-common.sh`）

创始人裁决：项目**可以跨旅程持续演进**，但要严谨。

原以为这与 `SCENARIOS.md` 的「每场景开跑前 wipe」冲突 —— **其实不冲突**，
是「wipe」一个词被用在两件事上。`wipe.sh` 自己的注释写得很清楚：
它只动**手侧物化产物**，**绝不碰**登录凭证、用户自有文件、项目代码、脑侧数据。

于是三种粒度必须分开命名、分开声明：

| 粒度 | 动什么 | 谁用 | 现有实现 |
|---|---|---|---|
| `reset:hand` | 手侧安装痕迹（命令/agents/hooks/MCP 注册/oc 客户端/项目锚） | **M0 必用**（冷启动的前提就是手上什么都没有） | `lib/wipe.sh --yes` ✅ 已有 |
| `reset:project` | 项目业务数据（卡 cancel + 归档、squad 还原） | 只有需要干净板的 variant 用 | 现散在各 journey 的 `*_CLEANUP` 步，**未收口** |
| `reset:none` | 什么都不重置，**跨旅程累积** | 主线默认 —— 真人的项目是攒起来的 | — |

**主线用 `reset:hand` + `reset:none`**：手是新装的（他第一次用），项目数据是累积的（像真人）。
每条 journey 在自己的场景卡里**显式声明**用哪一档，不再靠"惯例"。

> ⚠️ 严谨性要求：`reset:project` 现在散在各 journey 的 `_CLEANUP` 步里、各写各的
> （S2 的 `S2_CLEANUP` 只还原 git 工作树 + cancel 探针卡）。要跨旅程累积，
> 就必须先把它收成一个具名动作，否则"累积"与"没清干净"分不开 —— 那正是不严谨。

## 3. 执行顺序（有硬约束）

| # | 做什么 | 状态 |
|---|---|---|
| 1 | **闸 B（代码新鲜度）** —— 其余一切的前提。不先有它，后面所有结论都可能是对旧进程测的 | ✅ 已完成并验证（含豁免路径） |
| 2 | **persona 声明** —— 无 persona 则 judge 无标尺 | ✅ 已完成（冷启动版 + 三视图渲染器） |
| 3 | **actor/judge 接线 persona** —— 一份声明真正流到两处 | ✅ 已完成（`actor.sh`/`codex-actor.sh --persona-id`，`judge.py --persona` + 自动探测） |
| 3.5 | **reset:project 收口**（§2.9）—— M0 依赖"项目可累积"这条前提站得住 | ✅ 已完成并用真实卡验证过 cancel 全流程 |
| 4 | **`journeys/` 目录核实**（本次发现既有 `J/X` 轴，见 §-1）—— M 轴文件直接放同一目录，不建子目录 | ✅ 已完成（撤销了误建的 `main/`/`variants/` 子目录） |
| 5 | **M0 + M1**（接入页 → `/brain`）—— 冷启动可发现性，最该先测的两步 | ⬜ |
| 6 | **闸 C（双通道）** —— 接 `live-panel.sh` + Playwright，portal 验证自动化 | ⬜ |
| 7 | **M2–M7 主干**（`/ocgoal`→`/project`→`/ask`→`/do`→`/next`→`/result`），含 M4→M7 关注点往返 | ⬜ |
| 8 | **M8–M9** + `/team` 单域负例 | ⬜ |
| 9 | **judge 三桶 + 可视化时间线** —— 产物层（三桶归类判据已随 persona 接线完成，剩可视化聚合脚本） | 部分完成 |
| 10 | **闸 A（覆盖闸）** —— 放最后 | ⬜ |

> ⚠️ **不要先立闸 A。** 现在 5 个命令零覆盖，闸一上来就红；
> 而一个从第一天起就红的闸会立刻被当成「已知失败」忽略 —— 那比没有闸更糟。

> ⚠️ **M0/M1 优先于其余旅程步**：整条主线的前提是「他不懂、从接入页开始」。
> 如果接入页 + `/brain` 这两步接不住他，后面 M2–M9 全部是在一个不成立的前提上跑的。

## 4. 与既有文档的关系

| 文档 | 关系 |
|---|---|
| [`journey-e2e-spec-and-plan.md`](journey-e2e-spec-and-plan.md) | **姊妹篇，本文档并入的对象**。§4.5.4 场景矩阵注明"M 轴另见 e2e-persona-simulation-redesign.md"；§5 目录结构图补 `m*.sh` 一行 |
| [`e2e/DESIGN.md`](../../e2e/DESIGN.md) | 实施后就地更新：§5 harness 分层把 L6 拆成 J/X(深) + M(广)两条轴；§7 加本轮实测发现；「mock 覆盖能力」表加大整数 ID 一行 |
| [`verification-plane.md`](../design/verification-plane.md) | §5「e2e：两层，别混」实为三层（功能/旅程/全景），且旅程层内部两条轴，实施后一并更新 |
| [`e2e/scenarios/SCENARIOS.md`](../../e2e/scenarios/SCENARIOS.md) | 标注 `s-*`/`p-*` 与 `journeys/` 两条轴的关系(各自覆盖什么，不重叠在哪)；三手矩阵补降级路径 |
| [`team/core/commands/README.md`](../../team/core/commands/README.md) | 命令面 spec，**本设计的闭集来源**。经代码核对无漂移（投影策略与 Codex 降级形态均与 `hands.yaml` / `codex/apply.sh` 一致） |
