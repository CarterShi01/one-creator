# 使用深度分层与命令面收敛 —— 规格与实施计划

> **后续裁决：** 本文的 `/work`、`/team` 与“四命令成员”已先后由
> [ADR 0093](../adr/0093-command-surface-v2-do-next-two-faces.md) 和
> [ADR 0148](../adr/0148-agent-source-reconciliation-unifies-agent-web-and-continuous-sync.md) 取代。
> 二维使用深度与自治档位分析仍可参考，但不得据此恢复 `/learn` 或增加领域 slash command。

> **状态:** draft-for-review
>
> **目标:** 把「用户怎么由浅入深地用 OC」这件事从直觉变成可落地的命令面设计;
> 收敛 `/work` 的两层概念,消灭"游离卡",并给自治程度一个持久落点。
>
> **本计划明确包含:** 二轴模型的确立、`/work` 三动词一层嵌套、`plan` 的声明式语义、
> 自治档位落 WorkItem、`/team` 文档漂移修正、L1c 明确不做。
>
> **本计划明确不包含:** ① 新增 slash 命令(四命令封顶,见 §3.1);② 无人值守执行
> (那是 [`full-automation-runner-ocgo-discussion.md`](full-automation-runner-ocgo-discussion.md));
> ③ 撤销/跳过能力的面开放(那是
> [`unhappy-path-and-surface-opening-spec-and-plan.md`](unhappy-path-and-surface-opening-spec-and-plan.md))。
>
> ⚠️ **前置依赖:** 本计划的 W2 依赖姊妹篇「非顺利路径与面开放」的 **W0(领卡跨板)**。
> 在 `work_next` 支持跨板之前,**不得**把卡收口到 WorkItem 板 —— 那会当场打断领卡。

---

## 0. 决策摘要

**一句话:使用深度不是一根阶梯,是两根轴;命令不该按格子增加,自治程度该做成档位。**

---

## 1. 二轴模型

### 1.1 原始的三级设想

创始人最初的梳理是三级由浅入深:

1. 无 task,只用 team 完成单向任务(a 手动咨询配置 / b 自动组队 / c 自动组队并完成)
2. 用 WorkItem + plan + card(a 创建 / b 手动组队 plan / c 自动组队 plan 后手动执行)
3. 完全自动化:创建 + 自动组队 plan + 自动完成整个流程

### 1.2 它其实是二维的

每一级里的 a/b/c **是同一个进程**:手动 → 自动编排 → 自动执行。所以真实形状是:

|  | 手动 | 自动编排 | 自动执行 |
|---|---|---|---|
| **无结构**(只 team) | L1a | L1b | ~~L1c~~(不做,见 §1.4) |
| **WorkItem + Card** | L2a | L2b | L2c |
| **全套** | — | — | L3 |

- **X 轴 = 结构深度**(要不要 WorkItem / Card)
- **Y 轴 = 自治档位**(谁来做下一步)

**为什么这个区分重要:** 按一维阶梯设计,9 个格子就要 9 个入口 → 命令爆炸,并且直接撞上
四命令封顶法(§3.1)。按二维设计,是 **N 个命令(结构轴) × 1 根档位(自治轴)**。

### 1.3 业界都把自治做成修饰符,不是新动词

| 工具 | 结构(动词) | 自治(修饰符) |
|---|---|---|
| Terraform | `plan` / `apply` | `-auto-approve` |
| kubectl | 所有动词 | `--dry-run=client` |
| git | `commit` / `push` | `-a` / `--force` |
| Claude Code | 同一命令面 | default → acceptEdits → bypassPermissions |

没有人做 `terraform apply-auto`。

**另一条教材是 SAE 自动驾驶分级,而它的教训是反直觉的:L3(有条件自动化、人须随时接管)
是最危险的一级。** Waymo 直接从 L2 跳到 L4,Ford 与 Volvo 公开放弃 L3。原因是**注意力衰减
但责任仍在**。对照本文的网格,**L2c(自动 plan、手动执行)正是 hand-back 级** ——
它要么做得极其响亮,要么别做。落地约束见 §2.3。

### 1.4 L1c 是陷阱格,明确不做

「无 WorkItem 的自动组队并完成」不该被实现,该被设计掉。

**理由:没有 WorkItem 就没有整体验收。** "自动完成"了,凭什么说业务需求被满足?
没有锚点。这恰恰是 WorkItem 存在的理由。

本节存在的目的是**防止它被反复提出** —— 后来者若想要这一格,应先回答"完成的判据是什么"。

---

## 2. 结构轴:`/work` 三动词一层嵌套

### 2.1 现状:两层是平行的,不是嵌套的

`work.md:13` 自己就摆了张表区分 WorkItem(业务)与 Card(执行)。真实机制**完全符合直觉**:

```
workitem_create(with_root)
  └─ create_with_root() = create() + bind_root()          workitem_service.py:307
       └─ 在这件 WorkItem 自己的板 wi_<id> 建 root 卡      ADR 0087 一活一板
          status = triage                                  workitem_service.py:291
             └─ decompose_triage_task(root) 正好吃 triage
                  └─ 子卡 DAG(parents 索引 → task_links)
                       ├─ 卡A assignee=architect  → hand: claude-code
                       ├─ 卡B assignee=dev        → hand: claude-code
                       └─ 卡C assignee=infra-manager → hand: hermes
```

并行/串行由 `task_links` 表达;每张卡的 assignee 决定落到哪只手。
反向 `workitem_service.execution()` 把子图 rollup 回 WorkItem。

**问题不在"有两层",在于这两层可以互不相干:**

- `/work new <目标>` → 建 WorkItem,**不拆卡**(`work.md:93`「建完不自动拆卡,两步分开」)
- `/work plan <目标>` → **吃裸字符串目标**,根本不要求 WorkItem 存在

**后果:游离卡在业务层不可见。** 不经 WorkItem 直接落的卡,`workitem_list` 查不到 ——
业务视图会静默少报正在进行的活。

### 2.2 目标形状

```
/work new    → WorkItem + root 卡(triage,未展开)     "要做这件事"
/work plan   → 展开 root 下的子图(没有就先建)         "这件事这么干"
/work        → 领卡执行                                 "干"
```

**规则收成一句话:**

> **不上板 → 什么都不建,直接干。上板 → 必有 WorkItem。中间不存在第三态。**

判据沿用 `work.md` 已有的 card-sources §0(「上不上板 = 跨不跨边界」),不新增判据。

`/work new` 保留的理由是 `work.md:93` 自己那句:「WorkItem 是业务边界,拆卡是另一次判断」——
**只记下"要做 X"、还没想好怎么拆**是真实存在的 backlog 状态。

### 2.3 `plan` 改成声明式语义

> `/work plan` 不是「创建卡」,是「**让这件活的执行图存在**」。

即 `kubectl apply` 的 create-or-extend 语义,调用方不需要知道是创建还是更新:

| 当前状态 | plan 做什么 |
|---|---|
| 没有 WorkItem | 建 WorkItem + root + 子图 |
| 有 WorkItem,没子图 | 建子图 |
| 有 WorkItem,有子图 | **追加** |

第三种**原生本来就有** —— `kanban_decompose.py` docstring:root 卡在子卡全完后醒来,
其 assignee「gets a chance to judge completion and **add more tasks if the work isn't done yet**」。
所以"对已有 WorkItem 再 plan"不是新模式。

**用户不需要表达用哪种**,靠参数形态自然分流(同 `git checkout` 吃分支名或 commit hash):

```
/work plan <目标>                  → 新的,建
/work plan <workitem-ref> [补充]   → 指向已有,追加
```

⚠️ **真坑(必须处理):** 第一次 plan 之后 root 从 `triage → todo`。而
`decompose_task` 硬性检查 `task.status != "triage"` 即拒绝(`kanban_decompose.py:328`)。
**所以"追加"走不了 `decompose_triage_task`,必须另走一条**(直接建子卡 + 连边)。
不处理的话,追加会**静默失败** —— 用户以为加上了,实际一张卡都没落。

### 2.4 hand-back 必须响亮(SAE L3 教训落地)

`/work plan` 完成后**必须**当场报出自动化覆盖率,例如:

```
已落 8 张卡 —— 5 张可自治执行(hand: hermes),3 张需要你亲自干:
  · #12 实现登录接口   @dev        (hand: claude-code)
  · #13 前端表单       @frontend   (hand: claude-code)
  · #15 安全评审       @security   (hand: claude-code)
```

**这必须是机制,不能是提示词纪律** —— 它是 §1.3 里 hand-back 级唯一的解药。

---

## 3. 自治轴:档位落在 WorkItem 上

### 3.1 不新增 slash 命令(法)

`team/core/commands/README.md` 明文:

> **四轴正交基(完整 + 封顶):** `/work`=执行 · `/team`=规划 · `/learn`=回流 · `/brain`=理解。
> **`/brain` 是第 4 也是最后一个命令** —— 以后"读关于系统"的 meta 需求进它的 section,不开新命令。

**L3 不是第五根轴,是已有轴上的档位。** 给它开 `/auto` 会同时:破封顶法、造出第五轴、
把"我该敲哪个"的选择负担塞给用户 —— 而用户其实只想说"这事你全包了"。

> 📌 与文档三的关系:`ocgo` **不是** slash 命令,是跑在用户机器上的常驻 runner CLI
> (同 `buildkite-agent`),不进 CC 命令面,**不破本条法**。见文档三 §4。

### 3.2 档位放哪:WorkItem 字段

| 方案 | 评价 |
|---|---|
| 命令行 flag | 每次敲都要重说,会话一断就丢 |
| 会话模式 | 隐式全局态,最容易误伤 |
| **WorkItem 字段** | ✅ 跨会话保持、可审计、cockpit 可见、dispatcher 可读 |

**复用 ADR 0048 的既有词汇,不造新词。** 那份 ADR 已经把自治度定为一等概念:

> Mode A(自闭环自动化,没人在中间)→ **强制严格**:profile 自包含 + 路由绑资源分发。
> Mode B(人驱动)→ 允许松,ad-hoc enable 是一等公民。
> 「严格不是 OC 的偏好,是自动化的硬要求 —— **环靠谁闭,决定能多松**。」

### 3.3 已知设计缺陷:档位声明在路由决策之前

- 档位在 plan **之前**声明(`/work new --auto`)
- 但**能不能自治由 assignee 的 `hand` 决定,而 assignee 是 plan 时才定的**

两条出路,都有代价:

| 方案 | 代价 |
|---|---|
| 让档位约束路由(只准用 `hand:hermes` 角色) | 牺牲路由质量,把活塞给不擅长的角色 |
| **档位是尽力而为 + §2.4 的覆盖率明告** | 用户"全自动"预期会被部分打折 |

**本计划选第二条。** 理由:路由质量是 OC 的核心价值,不该为自治程度让路;
而 §2.4 的响亮回报把落差**在第一时间**暴露给用户,不留到停摆时才发现。

---

## 4. 文档漂移修正

`team/core/commands/README.md` 与 `team.md` 对 `/team` 的描述**不一致**:

| 来源 | 说法 |
|---|---|
| `commands/README.md` | `/team` 默认 = 拆卡/路由 → 落卡;有 `equip` 子命令 |
| `team.md:6` | 「拆卡已迁 `/work plan`(看板/卡归 `/work`)」 |
| `team.md:33` | 子命令是 `enable` / `disable` / `discuss`,无 `equip` |

**`README.md` 是陈的。** 它同时是"单一真相源"文件,漂着比没有更糟。

---

## 5. 实施计划

> 每步独立可回滚。**W2 必须等姊妹篇 W0(领卡跨板)完成后才能开始。**

### W0 —— 文档漂移修正(零风险,先做)

1. 改 `team/core/commands/README.md`:`/team` 的描述与 `team.md:33` 对齐
   (子命令 = `enable`/`disable`/`discuss`;拆卡已迁 `/work plan`)。
2. 若 `equip` 确实已并入 `enable`,在 README 里写明去向,不要只删。

**验收:** `README.md` 与 `team.md` 对 `/team` 子命令的描述逐条一致。

### W1 —— `plan` 的追加路径(修静默失败)

1. 在 `brain-mcp/native/kanban/plan_tools.py` 增加"追加"路径:当 root 卡已非 `triage` 时,
   **不**调 `decompose_triage_task`,改为直接建子卡 + 连边到 root。
2. 追加路径必须复用与 `stage_plan` **同一套** assignee 校验
   (`_build_roster` / `_normalize_assignee_choice` / `default_assignee`,见 `plan_tools.py:191-206`),
   否则追加的卡会落成 dispatcher 判 `nonspawnable` 的僵尸卡。
3. root 卡状态非 `triage` 且非终态时才允许追加;终态(done/archived)应明确报错。

**验收:** 对一件已 plan 过的 WorkItem 再次 plan,新卡真的落上去且连了边;
对已 done 的 WorkItem 追加,得到明确错误而非静默无操作。

⚠️ **不得**为了追加而把 root 卡状态改回 `triage` —— 那会让 dispatcher 重新分诊整张图。

### W2 —— 收口:上板必有 WorkItem

> **前置:姊妹篇 W0(领卡跨板)必须已完成并验收。** 否则本步会打断领卡。

1. `/work plan` 在没有 WorkItem 时,先 `create_with_root()` 再拆
   (该方法已存在,`workitem_service.py:307`,自带 `request_id` 幂等)。
2. `work.md` 的 B 段改写:说明 plan 永远在一件 WorkItem 之内;
   两种参数形态(新目标 / workitem-ref)的分流写清楚。
3. 保留 `work.md` card-sources §0 的「要不要上板」判据 —— **不上板仍然是零结构**,本步不改它。

**验收:** `/work plan <新目标>` 之后 `workitem_list` 能查到这件活;不再产生游离卡。

### W3 —— 自治档位字段

1. WorkItem manifest 增加自治档位字段(**非 identity 字段**;
   `workitem_store.py` 的 `IDENTITY_FIELDS` 是冻结集,不得往里加)。
2. 取值复用 ADR 0048 的 Mode A / Mode B 语义,不造新词。
3. `workitem_get` / `workitem_list` 投影带出。

**验收:** 建一件带档位的 WorkItem,`workitem_get` 能读回;档位跨会话保持。

### W4 —— hand-back 响亮回报

1. `/work plan` 完成后计算自动化覆盖率:遍历落成的卡,按 assignee 查 roster 的
   `labels.hand`,分成"可自治"(`hermes`)与"需要人"(`claude-code`/`codex`)两组。
2. 按 §2.4 的格式明告,**逐张列出需要人干的卡**。
3. 这是**机制**,写在 `plan_tools.py` 的返回值里,不是写在 `work.md` 的提示词里。

**验收:** 拆一件混合手的活,返回值里能看到覆盖率与逐卡清单。

---

## 6. 验收标准

1. `/work plan` 不再产生游离卡;所有上板的活在 `workitem_list` 可见。
2. 对已 plan 的 WorkItem 追加成功,且不静默失败。
3. 自治档位跨会话保持,可在 `workitem_get` 读回。
4. 混合手的 plan 会当场报出"哪几张需要你亲自干"。
5. `commands/README.md` 与 `team.md` 无漂移。
6. 四道 semantic 闸 + `validate-adr.py` 全绿。
7. **未新增任何 slash 命令。**

---

## 7. 相关文档

- 姊妹篇:[`unhappy-path-and-surface-opening-spec-and-plan.md`](unhappy-path-and-surface-opening-spec-and-plan.md)(前置)
- 姊妹篇:[`full-automation-runner-ocgo-discussion.md`](full-automation-runner-ocgo-discussion.md)(讨论稿)
- 依赖的既有决策:ADR 0048(严格度随自治度)· 0081(WorkItem/Hermes 边界)· 0084(intake vs 变更)· 0087(一活一板)· 0089(规划权第五轴)
- 命令面法:`team/core/commands/README.md`(四命令封顶)
