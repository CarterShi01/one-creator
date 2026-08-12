# 旅程 e2e —— 以测试引导开发的验证面重构

> **状态:** ready-for-implementation（`J1`/`J6`/`X1` 已实施；`J2–J10`/`X2–X6` 待补）
>
> **一句话**:现有 e2e 按**模块**组织(kanban / cc-collab / team-mgmt),
> 那既不是边界也不是场景,是代码结构。本文加一根正交的**场景轴**(用户旅程),
> 并引入四类现在完全没有的断言 —— 其中最关键的一类是**调用序列**,
> 因为整套操作的一致性完全依赖每一次执行的精准性,而今天**没有任何东西在测它**。
>
> 上位:[`docs/design/verification-plane.md`](../design/verification-plane.md) ·
> 全景层 L5:[`panorama-e2e-l5-spec-and-plan.md`](panorama-e2e-l5-spec-and-plan.md) ·
> **姊妹篇(2026-08-12 并入)：[`e2e-persona-simulation-redesign.md`](e2e-persona-simulation-redesign.md)** ——
> 同一个 `journeys/` 目录、同一套 `lib/{llm,calls,budget,noise}.sh` 上加的**第二条轴**：
> 本文档的 `J/X` 矩阵是**深度优先**(把 `/do`+`/next` 摸穿：并发/跨面/负例)，
> 那份文档的 `M0–M9` 矩阵是**广度优先**(一个完全不懂的人把十个命令依次摸一遍，
> 从座舱接入页冷启动开始)。两条轴不重叠，前缀不冲突(`M` 未被本文档使用)。
>
> 被测对象:[ADR 0093](../adr/0093-command-surface-v2-do-next-two-faces.md)(`/do` × `/next`)·
> [ADR 0094](../adr/0094-runner-acp-first-kanban-glue.md)(runner 与待人项)

---

## 0. 为什么要重构验证面(三条实证)

| 现象 | 说明 |
|---|---|
| **没有任何东西在测「模型跟不跟指令」** | `selftest_do_next_manual_ux` 测的是 `do.md` 文本里**有没有某几句话** —— 那是在测我们 prompt 写得对不对,不是测模型跟不跟。而 `/do` 是一条 11 步、5-6 次工具调用的流程,**误差是乘的**。 |
| **调用序列今天不可观测** | 审计中间件(`gate/audit.py`)只记 `path`,而所有 MCP 调用的 path 都是 `/mcp`。**"谁在什么时候调了哪个工具"这个问题,审计面答不了。** 这既是测试的前置,也是审计本身的缺口。 |
| **"体验退化"没有任何闸** | 功能测试只能发现"坏了"。而 ADR 0093 的核心指标是**操作预算**(完成一件事人要做几次决定+输入),预算涨了、功能全绿,今天不会有任何东西红。 |

---

## 1. 两根正交轴,别混

现有的 L0–L5 分层是**按边界切**的(`panorama-e2e-l5` §2),那个抽象是对的,**保留**。
问题在于用例的**组织方式**是按模块。所以加一根正交的场景轴:

```
                     场景轴(新增,按用户旅程)
                D1a  D1b  D2ab  D2c  D3  X1…X6  负例
边界轴   L2 │    ·    ·    ·     ·    ·    ·     ·      手 ↔ brain-mcp wire
(已有)   L4 │    ●    ●    ●     ●    ●    ●     ●      人 ↔ 单入口(旅程)  ← 主战场
         L5 │              ●          ●    ●            人 ↔ 多入口穿插
```

**主战场是 L4**:一条旅程 = 一个 case,**从用户面进入**(命令 / 座舱),不是从 MCP 工具进入。
L2 的断言下沉成断言库被旅程复用,不再自成套件。

---

## 2. 四类断言(这才是本次重构的价值)

### 2.1 调用序列 —— 回答「怎么让 LLM 精准调用」

**判据:一条旅程的正确性,不只看最终状态,更要看它是怎么到那儿的。**

最终状态相同但路径不同,后果完全不同:一条旅程如果绕开 `work_pending` 自己扫评论,
状态可能一样,但**座舱那一面拿不到同样的结果** —— 那是两个面分叉的开始,
而它在状态断言下是隐形的。

```
journey: X1 处理待人项
expect_calls:
  - work_changes          # 对账永远先于正文
  - work_pending          # 只读预览
  - work_respond          # 一次答复搞定解阻+留痕+relay
forbid_calls:
  - agent_run_approve     # 绕开唯一真相
  - agent_run_clarify
  - kanban_unblock        # work_respond 内部已经做了,手不该自己再解一次
  - work_next             # 预览阶段不许领卡
order: work_changes < work_pending < work_respond
```

**这一类同时是「b:怎么让 LLM 精准调用」的答案**:你没法让模型永远听话,
但你可以让不听话**当场变红**,并且知道它是在哪一步偏的。

### 2.2 操作预算 —— 把体验退化做成能红的东西

每条旅程在头部声明预算,driver 记录**需要人输入的回合数**,超了就红并打印超在哪一步。

```
journey: D2ab 提一件要跨手的活并拆好图
budget: 2                # 说一句 + 一次回车
```

> **功能没坏但预算涨了,就是退化** —— 而功能测试对此完全失明。
> ADR 0093 §1 的那张对比表(6+ → 2)就是靠这类断言守住的,否则它只是一句宣言。

### 2.3 并发背景噪声 —— 默认开,不是单独的用例

**并发不是一个场景,是每个场景的运行条件**(ADR 0093 实施计划 §1.1 的五条不变式)。
所以不写"几条并发用例",而是给**所有**旅程加一层背景:

```
noise fixture(跑任何旅程时并行制造):
  ├─ principal=partner        建活 / 拆卡 / 领卡(持续)     → 测 I1
  ├─ principal=founder,第二只手  并行 work_next            → 测 I2 租约
  └─ 第二个项目 + 第三件活同时活跃                          → 测 I3 I4
```

每条旅程必须:① 在噪声下正常通过;② 断言噪声**一条都没漏进来**。

今天的做法(写几条并发用例)测不出真问题 —— 真问题是"某条正常流程在并发下悄悄错了",
不是"并发功能坏了"。

### 2.5 成本 —— 防 prompt 膨胀

L6 每条旅程声明成本量级,实际值从 `--output-format json` 的 `total_cost_usd` 取。

**它守的是一件功能测试永远看不见的事**:prompt 越长、roster 展开越多,
一条旅程越贵 —— 而贵不会让任何断言变红。成本断言让「context 污染」有了闸,
也让「a/b 那两个优化到底值不值」有了证据(而不是拍脑袋)。

### 2.4 负例 —— 守住被设计掉的东西

被设计掉的东西如果没有测试守着,会在某次"顺手加个功能"里被悄悄实现回来。

| 负例 | 断言 |
|---|---|
| D1c 不存在 | 没有任何路径能在**无 WorkItem** 时自动执行到完成 |
| 跨用户 | partner 的 `work_next` / `work_pending` / 座舱快照里,founder 的活**一条都没有** |
| 无锚目录 | hooks 不激活、OC 角色被 deny、行为等同原生 CC |
| 命令面封顶 | slash 命令恰好 4 个 |
| 板不猜名 | 给一个不存在的 board,报错而不是静默建空库 |
| **拆卡质量不可交易** | 见 §3 —— 本轮新增,判据来自创始人 2026-08-06 的硬约束 |

---

## 3. 一条特殊的断言:拆卡与组队的质量不可交易

创始人 2026-08-06:

> **我不想在解决调用的精度时,损失拆卡的质量,比如损失上下文这种,我是接受不了的,
> 因为拆卡是非常关键的步骤。team 组队也一样。**

这条必须变成**可测的闸**,否则它只是一次口头共识,下一个做性能优化的人不会知道。

```
journey: D2ab 拆图
assert_routing_context:
  - 落卡前的那次路由,读到的必须是**完整角色描述**
  - 具体:team_surface 的返回里,每个候选角色的 description 非空且未被截断
  - 若实现哪天改成"先给一行摘要挑角色、再展开" → **当场红**
forbid:
  - 拆图发生在拿不到当前会话的执行体里(subagent / 服务端 aux)
```

判据的来处:`team_read.py:16` 自己写着「路由面 = **描述本身**(ADR 0033/0016),
改描述 → 路由随之变」。**拿摘要做路由 = 拿一个被压缩过的路由面做路由**,
是一种藏得很深的上下文损失。

---

## 4. 前置:让调用序列可观测(必须先做)

§2.1 依赖一件今天不存在的东西:**知道每次调用打的是哪个工具**。

`gate/audit.py::record` 只记 `path`,而 MCP 的 path 恒为 `/mcp`。
所以要在**注册期**加一层薄记录:

```
server.py 注册每个 intent 时包一层 → 记 (ts, principal, hand, tool, ok/err, ms)
落点:hermes-home/audit/tool-calls.jsonl(随 hermes-home 备份)
开关:OC_TOOL_AUDIT=1(默认关 —— 生产不该为测试付常驻写盘成本)
```

**这不只是测试设施** —— 「谁在什么时候调了哪个工具」是审计面本该回答而今天答不了的问题。
ADR 0091 §6.5 把审计列为"仍然保留的五件事"之一,但它现在的粒度答不了这个问题。

⚠️ 三条纪律:
1. **永不抛** —— 与既有审计同款,记录失败绝不带停真实调用;
2. **不记参数** —— 只记工具名与结果。参数里有卡正文/答复文本,记了就是第二份数据驻留面;
3. **默认关** —— 打开是测试与排障时的显式动作。

---

## 4.5 L6:**真模型**旅程(创始人 2026-08-06 追加)

前面 §1–§4 的旅程是**工具级**驱动 —— 确定性、零 token,验的是「系统能不能」。
但整套设计的一致性依赖**模型会不会照着 prompt 走**,而那件事工具级驱动**测不到**。

所以加一层:

| 层 | 驱动者 | 验什么 | 成本 |
|---|---|---|---|
| L4 | 脚本直调 MCP | **系统能不能** | 零 |
| **L6** | **`claude -p` 真跑 `/do` `/next`** | **模型会不会** | **真 token** |

**两者不可互相替代**:L4 全绿而 L6 红 = prompt 写得不对;L6 全绿而 L4 红 =
模型碰巧绕过去了(下次换个模型/换个措辞就不灵)。

### 4.5.1 成本纪律(先定,否则这一层活不长)

1. **opt-in**:tag `llm`,`run.sh dry` **绝不跑**;要 `run.sh llm` 显式点。
2. **尊重既有的闸**:`team/materialize/compile/cc/cc.sh` 的 headless toggle 是
   创始人控制的**预算闸**。它 OFF 时 L6 **明确跳过并说明**,
   **绝不自己打开** —— 打开是人的显式动作。
3. **每条旅程声明 `max_turns` 与预期成本量级**;跑完从
   `--output-format json` 的 `total_cost_usd` 打印实际值。
   **成本本身就是一条断言**(§2.5)。
4. **禁止 `--dangerously-skip-permissions`**。用 `--allowedTools` 白名单 +
   `--permission-mode acceptEdits`;越界即中止,那正是我们要观察的行为。
5. **`ANTHROPIC_API_KEY` 必须不存在**(ADR 0018 的计费坑)——跑前断言,存在就拒跑。

### 4.5.2 调用序列有两个源,互补不重复

| 源 | 看得见什么 | 用在哪 |
|---|---|---|
| `claude -p --output-format stream-json` | **手侧**每次 `mcp__brain-mcp__*` 调用 **+ 参数 + 成本** | 验模型跟不跟指令 |
| `gate/tool_audit.py`(§4) | **全局**调用(含座舱触发的) | 验两面对等、跨面对账 |

手侧那份**带参数**,所以 L6 能验 L4 验不了的东西 ——
例如「`work_next` 传的 project 是不是锚里那个」。

### 4.5.3 真实项目:`algorithm_practice`

不用造 fixture,用真项目(创始人指定):

- **真代码**(C++/CMake),`local_workdir: /home/claude-user/workspace/algorithm_practice`
- 已有 board 与 registry 记录
- **自带一个真实缺陷可以当负例**:影子板 `algorithm-practice`(连字符)与
  `algorithm_practice`(下划线)**并存** —— 这正是 panorama brief 记的 F16
  (「`team_commit` 无 slug 校验 → 一个连字符 typo 静默开影子板,dispatcher 照常在上面派工烧 token」),
  三周未修。**拿它当负例比造一个假的强得多。**

### 4.5.4 场景矩阵(按复杂度递增;标出发点)

| # | 出发点 | 场景 | 复杂度来源 | token |
|---|---|---|---|---|
| **J1** | hand | `/do` 一句话 → 落图 | 拆卡质量(§3)+ 预算 2 | 中 |
| **J2** | hand | `/next` 领卡 → 干 → 回写 | 完整执行闭环 | 中 |
| **J3** | **交叉** | CLI `/do` 落图 → **座舱**改派 → CLI `/next` **必须对账报出来** | 面间对账(X6,今天完全没有) | 小 |
| **J4** | **交叉** | 手提 HITL → **座舱**答 → CLI `/next` 看到已答 | 两面对等 | 小 |
| **J5** | **交叉** | 座舱提出的改动 → CLI 侧执行 → 座舱看到结果 | 反向 | 小 |
| **J6** | hand | **跨项目误领** → project-gate 拒 | 负例,**零 token** | 零 |
| **J7** | hand | **影子板**:落卡到 `algorithm-practice`(连字符) | 负例,真实缺陷 | 零 |
| **J8** | 并发 | 两只手同时 `/next` | 租约(I2) | 中 |
| **J9** | hand | 多卡 DAG + 混合手 | 覆盖率响亮回报 | 大 |
| **J10** | **交叉** | 活干完 → 验收 → 座舱 records 有回执 | 验收闭环 | 小 |

**交叉场景占一半** —— 那正是创始人指出我第一版完全忽略的那一半。

> **M 轴指针**：这张矩阵不覆盖 `/ask`/`/ocgoal`/`/project`/`/result`/`/learn`/`/brain` ——
> 那六个命令的真手覆盖在 `e2e-persona-simulation-redesign.md` 的 `M0–M9`。

### 4.5.5 座舱那一侧怎么驱动

不走 Playwright(慢、且它测的是渲染不是契约),走 **panel 的 HTTP API** ——
与浏览器点按钮打的是**同一个端点**(`/api/board/action`、`/api/cockpit`)。
只有在验"人看得见吗"时才上 Playwright(L3 已有那套)。

---

## 5. 套件重构

```
e2e/
  journeys/                    ← 新:按旅程,主战场
    d1a-consult.sh             D1a 咨询(不给命令,直接说话)
    d1b-equip.sh               D1b 配队
    d2ab-do.sh                 D2a+b `/do` 一次摊开一次点头   ← 预算 2
    d2c-next.sh                D2c `/next` 领人工卡
    d3-auto.sh                 D3 全自动               ← 随 runner 转绿,先放 pending/
    x1-hitl.sh                 X1 待人项(两面对等)     ← 调用序列断言的样板
    x2-accept.sh               X2 验收 / 打回
    x3-undo.sh                 X3 撤销
    x4-onboard.sh              X4 接一台机器
    x6-reconcile.sh            X6 面间对账
    neg-*.sh                   §2.4 负例
  lib/
    calls.sh                   ← 新:调用序列记录与断言
    budget.sh                  ← 新:操作预算记账
    noise.sh                   ← 新:并发背景
    assert_board.sh            ← 从 cases/kanban.sh 下沉
    assert_workitem.sh         ← 从 cases/cc-collab.sh 下沉
  cases/                       保留为断言库的宿主,不再是套件入口
```

**现有 73 条不删** —— 它们的价值在"这个契约长什么样",丢了要重新发现;
但它们的**组织方式**退居二线。

---

## 6. 实施步骤

### W0 —— 前置:工具调用可观测(§4)

`server.py` 注册期薄包装 + `OC_TOOL_AUDIT` 开关 + `selftest_tool_audit`。

**验收:** 开关打开后跑一次 `work_pending`,`tool-calls.jsonl` 里出现一行含
`tool=work_pending` 与 principal;关掉后零写入;记录失败不影响调用返回。

### W1 —— 三个 lib(`calls.sh` / `budget.sh` / `noise.sh`)

**验收:** 三个 lib 各自有一条自测(喂固定输入验断言会红也会绿)。

### W2 —— X1 待人项旅程(样板)

它是**四类断言全都用得上**的那一条:序列(§2.1 的例子)、预算(每条 1)、
噪声(partner 的待人项一条都不许漏进来)、两面对等(CLI 答完座舱看到已答)。

**验收:** 旅程绿;把 `next.md` 里"不要自己调 agent_run_*"那句删掉后**当场红**
(证明它测的是行为不是文本)。

### W3 —— D2ab `/do` 旅程 + §3 的拆卡质量断言

**验收:** 预算实测 = 2;`team_surface` 返回的角色描述非空未截断;
把路由改成只看摘要后当场红。

### W4 —— 其余旅程 + 负例套件

### W5 —— `run.sh` 收口

`journeys` 进默认套件;`pending/` 目录放"随功能转绿"的旅程(如 D3),
默认跳过并打印原因 —— **长期红的套件等于没有套件**,这条已经吃过一次亏。

---

## 7. 闸

```
bash e2e/run.sh dry            # journeys 的 auto 档
bash brain-mcp/run-selftests.sh
```

> ⚠️ 环境:座舱 Playwright 默认走 `edge` project,**本机没装 Edge 时会全体 4ms 失败**
> (`browserType.launch` 找不到浏览器,与代码无关)。用 `CI=1 npm run e2e` 走 chromium。
> 这一条被误判过一次,写在这里省下次的时间。

---

## 8. 相关文档

- 命令面:[ADR 0093](../adr/0093-command-surface-v2-do-next-two-faces.md) ·
  [`command-surface-v2-do-next-spec-and-plan.md`](command-surface-v2-do-next-spec-and-plan.md)
- runner 与待人项:[ADR 0094](../adr/0094-runner-acp-first-kanban-glue.md)
- 分层轴的来处:[`panorama-e2e-l5-spec-and-plan.md`](panorama-e2e-l5-spec-and-plan.md) §2
- 使用深度二维网格:[`usage-depth-and-command-surface-spec-and-plan.md`](usage-depth-and-command-surface-spec-and-plan.md) §1
