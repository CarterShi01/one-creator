# dumper 并入 brain-mcp —— 结构重设计规格 + 迁移计划

> **这份文档给谁**:一个**逐步照做、不做设计判断**的实现者。按 §8 的顺序做,
> **只实现本文写死的东西**;遇到本文没规定的设计选择,**停下来回问,不要自己发明**。
>
> **来源**:2026-07-28 创始人提出两个判断 ——「dumper 现在的功能与名字不符」「它的功能属于
> brain-mcp,相当于三层之外的又一层」。核实后**两条都成立**,故做此重设计。
>
> **这是结构决策,需要一张 ADR**(它改变多份 ADR 引用的目录结构)。
> 本文是**实施规格**;决策记录与取舍另立 ADR,ADR 里必须带 §3 的路径映射表。
>
> **前置**:`2026-07-27-cockpit-freshness-refactor` 已在核心机落地并验收。
> **不要**在那次部署未验收时开工 —— 两轮改动叠在一起,出事分不清是谁干的。

---

## 0. 三条不可破的法则

1. **搬家与重构,绝不同一个 commit。**
   先纯 `git mv`(内容一字不改)+ 路径引用更新,验收通过再谈拆文件、改实现。
   混在一起做,git 的 rename detection 会失效,diff 变成不可读的一大坨,
   review 退化成"看不出来动了什么" —— 而这次动的是**安全边界**,看不出来 = 不能上。

2. **边界必须显眼。** 解散 `dumper/` 的最大风险是:那道「私域→公网唯一的减法关卡」
   从"一个显眼的目录"变成"某个文件里的一个函数"。
   **边界一旦不显眼,就迟早被绕过。** 故 §4 把三道边界收进 `gate/`,不散落。

3. **不新造分类学。** brain-mcp 已有一套按**架构角色**的分层
   (`native`=L3 适配 · `intent`=L2 工具面 · `serve`=HTTP · `gate`=边界 · `registry`=注册表 · `bridge`=桥)。
   搬进去必须顺着它,不许因为"dumper 原来是这么分的"而带一套平行的分类进来。

---

## 1. 为什么现在做:三条实证,不是审美

### 1.1 名字是 bus 时代的化石

`dumper` = "dump 快照到 bus"。**bus 已于 2026-07-26 完全退出(ADR 0072 §7),
它现在不 dump 任何东西。** 每个新来的读者(包括 agent)都要先误解一遍再纠正。

### 1.2 它宣称的核心纪律已经不成立 —— 这条比名字严重

`dumper/README.md` 开篇写着:

> ## 只读纪律(硬约束)
> **只读其他目录,不改其他目录。**

而 `apply.py`(47KB,该目录最大的文件)**在写** `project/core/*.yaml`、
`goal/core/goals.yaml`、`goal/core/areas.yaml`、`team/core/roster.yaml` ——
`docker-compose.yml` 甚至专门为此把 `./goal` 以**可写**方式挂进 orchestrator。

**一个目录的立身之本被自己最大的文件推翻,而 README 还在那么写。**
这与本季度一直在修的是同一类问题:**判据/文档撒谎,比没有更糟。**

### 1.3 消费方只有 brain-mcp,而且要靠三处手工 hack 才够得着

```
brain-mcp/serve/cockpit_routes.py:74      sys.path.insert(..., _REPO/"dumper")
brain-mcp/serve/admission_routes.py:47    sys.path.insert(..., _REPO/"dumper")
brain-mcp/intent/control/declare_api.py:31 sys.path.insert(..., _REPO/"dumper")
```

三个文件各自把 dumper 手动接进来。**这就是"它本来就该在里面"的物证** ——
搬完之后这三处 hack 全部消失。

### 1.4 那条"会引入外部耦合"的反对意见,查过了,不成立

搬进去会不会让 brain-mcp 多出对 `infra/` `team/` 的依赖?**它早就有了**:
`declare_api` 读 `project/` `goal/`、`profile_ask` 读 `team/core/roster.yaml`、
`bundle_routes` 读 `team/`、`projects_registry` 读 `project/.gen/`、
`audit` 读 `hermes-home/`、`lark_notify` 读 `.env` …… 至少 8 个文件各算各的 `_REPO`。

**dumper 的"伸到仓库别处取真相源"不是新问题,而是既有模式** ——
搬进去反而是**收编**它(见 §4 的 `_repo.py`)。

---

## 2. 命名原则(本次重设计的核心洞察)

> **名字只能绑在「它做什么」上;绑在「怎么传输」或「为谁做」上的名字,一定会烂。**

| 候选名 | 绑在什么上 | 会怎么烂 |
|---|---|---|
| `dumper`(现状) | **传输方式**(dump 到 bus) | ❌ 传输一换就成化石 —— **已经发生** |
| `cockpit/` | **消费者**(座舱) | ❌ 已经有第二个消费者(`project-ops/sensors.py` 直接调 `build()`),第三个迟早来 |
| `projection/` | **它做的操作**(投影/读模型) | ✅ 换传输、换消费者都不影响 |

`projection` 也不是生造词:本仓已经在用这套词汇 ——
"两个组织维度…各投各的"(ADR 0068 §6)、`infra_view` 的 "read-model"、
ADR 0069 的"派生视图"。**用团队已有的词汇,不引进新黑话。**

---

## 3. 现状拆解:`dumper/` 里其实是三个不同的职责

它们被塞进同一个目录,是 bus 时代的历史偶然(当时它们的共同点是"都是 bus 的端点"),
**不是内聚**。三者的依赖、生命周期、变更频率都不同:

| 职责 | 文件 | 依赖 | 谁消费 |
|---|---|---|---|
| **A 出境投影** | `adapters/`×9 · `snapshot.py` · `whitelist.py` | 重(读 12 个源) | `serve/cockpit_routes.py` · `project-ops/sensors.py` · `e2e/mock` |
| **B 入境写** | `intents.py` · `apply.py` | 中(`projects_registry` · `memory_tools` · yaml) | `intent/control/declare_api.py` |
| **C 准入** | `admission.py` | **零**(纯 stdlib) | `serve/admission_routes.py` |

> 实测依赖:`intents.py` 只 `import re`;`admission.py` 只 import stdlib。
> **这两个几乎可以原地拎走,零风险。**

### 路径映射表(ADR 必须收录这张表)

| 现在 | 迁往 | 备注 |
|---|---|---|
| `dumper/whitelist.py` | `brain-mcp/gate/egress.py` | **改名**:出境边界 |
| `dumper/intents.py` | `brain-mcp/gate/ingress.py` | **改名**:入境边界 |
| `dumper/admission.py` | `brain-mcp/gate/admission.py` | 原名 |
| `dumper/snapshot.py` | `brain-mcp/projection/snapshot.py` | 并入 `dump.py` 的 CLI |
| `dumper/adapters/*` | `brain-mcp/projection/adapters/*` | 整目录 |
| `dumper/fixtures/*` | `brain-mcp/projection/fixtures/*` | 整目录 |
| `dumper/apply.py` | `brain-mcp/intent/control/appliers.py` | 与 `declare_api.py` 并排(同 `work_api`+`work_lease` 先例) |
| `dumper/_bootstrap.py` | `brain-mcp/_repo.py` | 见 §4.4 |
| `dumper/.state/admission_keys.json` | `brain-mcp/gate/.state/` | 🔴 **不在 git 里**,核心机需手动搬(§6.0) |
| `dumper/.state/applied.json` | **不迁移** | 死数据:`load_state()` 只在 `run(bus,…)` 里用,而 bus 已退役 |
| `dumper/.gitignore` | `brain-mcp/.gitignore` 需含 `.state/` | 否则 token hash 可能误提交 |
| `dumper/focus.yaml` | `goal/core/focus.yaml` | 见 §5.3(可分离) |
| `dumper/dump.py` | **删**(CLI 并进 `projection/snapshot.py`) | bus 推送部分是死件 |
| `dumper/dump_bundle.py` | **删** | 纯 bus 死件 |
| `dumper/cron.sh` | **删** | 已挂退役横幅 |
| `dumper/README.md` | **重写**为 `projection/README.md` + `gate/README.md` | 现版本撒谎(§1.2) |

---

## 4. 目标结构

> **本节 2026-07-28 修订过一次。** 初稿新建了 `projection/` 与 `declare/` **两个**顶层目录;
> 创始人质疑"两个都是必须的吗、有通用性吗"。深入调研 brain-mcp 现有设计后确认:
> **`declare/` 不必要**(有现成先例),`projection/` 必要但**理由要换**。见 §4.2 / §4.3。

```
brain-mcp/
├── README.md          重写:补上漏记的 serve/ + 新的 projection/
├── run-selftests.sh
├── .gitignore          ★新  .state/(防 token hash 误入版本库)
├── _paths.py           包内扁平导入(加 projection · projection/adapters)
├── _repo.py            ★新  伸到 brain-mcp 之外的惰性挂载
├── server.py           装配器
│
├── gate/               前门 + 边界 ——「系统有哪些边界」看这一个目录
│   ├── persona.py · surface.py · audit.py          (既有)
│   ├── admission.py    ← 迁入  准入边界
│   ├── ingress.py      ← intents.py    入境边界
│   ├── egress.py       ← whitelist.py  出境边界
│   └── .state/         ← 迁入  admission_keys.json(gitignored)
│
├── intent/             手面(L2 意图工具)
│   ├── serve/          模式 A 资源中心
│   ├── control/        模式 B 控制中心
│   │   ├── work_api.py + work_lease.py       (既有:工具 + 它的实现助手)
│   │   └── declare_api.py + appliers.py      ★ appliers ← apply.py(同一个形式)
│   ├── cockpit/        座舱专属
│   └── consult/        咨询
│
├── projection/         ★新  **人面** —— `intent/`(手面)的对偶
│   ├── snapshot.py     ← 迁入  12 源聚合 + 逐源容错 + CLI
│   ├── adapters/       ← 迁入  9 个只读适配器
│   └── fixtures/       ← 迁入  契约样本
│
├── native/             Hermes 原生适配(L3,不变)
├── registry/           项目身份(不变)
├── serve/              HTTP 面(不变;三处 sys.path hack 消失)
├── bridge/             脑侧异步桥(不变)
└── tests/              全部 selftest(不变)
```

**顶层目录净变化 = +1**(只有 `projection/`)。`declare/` 已取消。

### 4.1 为什么三道边界收进 `gate/`,而不是各自跟着用它的人

这是本设计**最重要的一条**,也是唯一一处我不建议按"就近内聚"来放的地方。

按内聚,`egress.py` 应该住 `projection/`(只有 `snapshot.py` 用它)。
**但那会毁掉一个当前免费拥有的性质**:

> 今天想知道"私域数据出公网前经过了什么裁剪",答案是"看 `dumper/whitelist.py`" ——
> 一个显眼的、单一的、能被指着说的东西。

如果它变成 `projection/` 内部的一个模块,那么**下一个人加第二条投影路径时,
没有任何结构提醒他"你得过白名单"**。边界不显眼 = 迟早被绕过。

收进 `gate/` 之后,系统的四道边界并排站着,方向对称:

```
gate/persona.py    ── 谁能看到哪些工具   (面边界)
gate/admission.py  ── 谁能进门           (准入边界)
gate/ingress.py    ── 什么能进来         (入境:公网写的是提案,不是真相)
gate/egress.py     ── 什么能出去         (出境:构造式减法)
```

**代价**:`projection/snapshot.py` 要跨目录 import `egress` —— 在 flat sys.path 下
这是一行 `import egress as W`,零成本。**用一行 import 换"边界看得见",划算。**

### 4.2 为什么**不**建 `declare/` —— 初稿错了,有现成先例

初稿为 `apply.py` 新建了顶层 `declare/`。调研后发现 **brain-mcp 里已经有这个形式**:

```
intent/control/work_api.py       工具定义(@mcp.tool,注册进 server.py)
intent/control/work_lease.py     它的**实现助手** —— 不注册、不是工具、就住旁边
```

`work_lease.py` 是 `work_next` 的乐观租约实现,3.5KB,**没有出现在 `server.py` 的注册列表里**。
这与 `declare_api.py`(工具定义)+ `apply.py`(applier 实现)**是一模一样的关系**。

故:`apply.py` → `intent/control/appliers.py`。**零新目录,而且跟着现有惯例走。**

> 初稿的理由是"声明层写入与物化层 registry 不同类" —— 那个判断本身没错
> (所以不放 `registry/`),但结论跳到"那就新建一个顶层"是多余的 ——
> 它本来就该跟在它唯一的调用方 `declare_api.py` 旁边。

### 4.3 为什么 `projection/` **确实**需要一个顶层位置

初稿的理由("它不属于任何现有分类")太弱。真正的理由是:

> **`intent/` 是手面,`projection/` 是人面 —— 它们是对偶。**

CLAUDE.md 的核心命题就是【两种分辨率】:同一堆上下文要嗂给两个吸收力不同的接收者
(人要"少"、agent 要"意图保真")。而 brain-mcp 恰好同时服务这两个接收者:

| | 给谁 | 分辨率 | 目录 |
|---|---|---|---|
| 意图工具 `recall_*` / `work_*` | **agent** | persona-aware、失明、一次一类、私域全量字段 | `intent/` |
| 全景快照 | **人** | 12 源聚合、白名单裁剪、一屏可决 | `projection/` |

把这对偶写进目录结构,**系统的核心哲学就在目录树上可见** ——
而不是只写在 CLAUDE.md 里靠人记得。

**两条辅助证据**:
1. 它有**非 HTTP 消费方**:`project/project-ops/sensors.py` 与 ADR 0074 的 checkup
   直接当库调 `build()`。埋到 `serve/` 下面会把它误表达成"HTTP 实现细节"。
2. 它会长:源从 9 长到 12,消费方从 1 长到 3。

**被否决的替代:`serve/projection/`**(零新顶层)。
代价是把一个 11 文件的子系统埋到二级目录、并暗示它只服务 HTTP(不属实)。
若创始人坚持零新顶层,这是可接受的降级方案 —— **但要明确选,不要实施者自己改。**

### 4.4 顺手补两处既有漂移(调研中发现)

1. **`README.md` 的目录树里根本没有 `serve/`** —— 而它已经住着三个路由模块
   (`cockpit_routes` / `admission_routes` / `bundle_routes`)。本次重写 README 时补上。
2. **`intent/serve/` 与顶层 `serve/` 同名异义**:前者是"模式 A 资源中心(脑→手读)",
   后者是"HTTP 面"。同一个词两个意思。**本次不改**(会扩大改动面),
   但记进待办 —— 将来重命名候选:顶层 `serve/` → `http/` 或 `routes/`。

### 4.4 `_repo.py`:把"伸到仓库别处"这件事收编

dumper 的 `_bootstrap.py` 干两件事:①挂 dumper 自己的 flat 路径(搬完由 `_paths.py` 接管,消失);
②**惰性**挂 `infra/ops` · `team/team-ops/usage` · `team/materialize/state`,并给出 `REPO`。

②不能扔 —— 而且 §1.4 查到 brain-mcp 里**至少 8 个文件各算各的 `_REPO`**,
形态五花八门(`_REPO` / `REPO` / `_repo` / `_repo_root()`)。

故新建 `brain-mcp/_repo.py`:单一 `REPO` 定义 + 各 `ensure_*()` 惰性挂载。
**惰性且允许失败**是硬要求:裸 host 上 `infra/` 可能不存在,
必须让 `probe()` 兜成 `ok:false`,而不是 import 期就炸。

> ⚠️ **本次只新建并让搬进来的代码用它。**「把既有 8 个文件也统一过去」是**另一个 ticket** ——
> 违反法则 1(搬家不夹带重构)。

---

## 5. 三个附带决定

### 5.1 死件:删,不留

`cron.sh` · `dump_bundle.py` · `dump.py` 的 bus 推送部分。

ADR 0072 当时写"代码保留"是为了回滚,但同一份 ADR 也写了
「退回异步邮筒需要 revert 代码,**不再是改一个开关**」。
**既然回滚已经不是开关,留着源文件就不构成回滚能力** —— git 历史里有,够了。
留着的唯一效果是让人以为 bus 还活着。

### 5.2 `dump.py` 的 CLI 并进 `projection/snapshot.py`

`--selftest` / `--dry-run` 还在用(`doctor.py` 有一条 check 指着它),但 `dump` 这个名字
同样是化石。CLI 并进 `snapshot.py` 的 `__main__`:
`python3 brain-mcp/projection/snapshot.py --selftest`。

> ⚠️ **注意**:`snapshot.py` 一旦有了 `__main__`,它就成了"裸跑会建快照"的入口 ——
> 这正是 2026-07-27 fork bomb 的形态。`doctor.py::SNAPSHOT_ENTRYPOINTS` 必须
> **同步换成新路径**(见 §6.1),否则那道防线对新路径失效。

### 5.3 `focus.yaml` 搬去 `goal/core/`(可分离,建议一起做)

`dumper/focus.yaml` 是**创始人手写的真相源,住在投影层里** ——
`snapshot.py` 自己都注着"唯一无系统源的一块"。
投影层持有真相源是位置错配。焦点/不做清单与 `areas.yaml`/`goals.yaml` 是同一家族
(都是创始人关于注意力的声明),搬去 `goal/core/focus.yaml` 消除这个异常。

改动面:`adapters/focus.py` 的路径 + 挂载确认(`./goal` 已挂进 orchestrator,读得到)。
**如果想缩小本次范围,这条可以单独一个 ticket。**

---

## 6. 搬家会悄悄破坏什么(逐条,一条都不能漏)
### 6.0 🔴 运行态文件 `.state/` —— 搬错这个,公网所有手当场 401

`dumper/` 里除了代码,还住着**两份机器本地运行态**(`.gitignore` 了 `.state/`,
所以它们**不会跟着 commit 走**):

```
dumper/.state/admission_keys.json   ← 公网准入的活清单(sha256 列表)
dumper/.state/applied.json          ← applier 的 ack 台账
```

而 `admission.py:35` 是:

```python
DEFAULT_PATH = os.path.join(_HERE, ".state", "admission_keys.json")
```

**钉死在模块自己的目录上,没有任何环境变量兜底。** 搬到 `gate/` 之后 `_HERE` 变了,
它会去找 `brain-mcp/gate/.state/admission_keys.json` —— 那个文件不存在 →
`_load()` 对不存在的文件返回 `[]` → `export_public()` 给出 `{"keys": []}` → **HTTP 200**。

> ⚠️ **这是最坏的一种失败:不报错,只是"谁都进不来"。**
> `GET /admission` 依然 200、网关依然正常工作、日志里一片安静,
> 只是每一只手都拿到 401。而 401 会让人**去查自己的 token**,查错方向。

**必须做的两件事:**

1. **迁移步骤里显式移动文件**(而且是**在重启之前**):
   ```bash
   mkdir -p brain-mcp/gate/.state
   git mv dumper/.gitignore brain-mcp/gate/.gitignore      # 保住 .state/ 忽略规则
   mv dumper/.state/admission_keys.json brain-mcp/gate/.state/
   # applied.json 不搬 —— 死数据(只服务已退役的 bus 流程)
   ```
   ⚠️ 这两个文件**不在 git 里**,所以**核心机上必须手动做同样的移动** ——
   `git pull` 不会帮你搬。写进 handoff 的第一步。

2. **加一条 `.gitignore`**:`brain-mcp/.gitignore` 需含 `.state/`,
   否则 token hash 清单可能被误提交进版本库。

**验收必须包含**:`GET /admission` 返回的 `keys` 数组**非空**,且长度与迁移前一致。
「200 且 keys 为空」要当作失败,不是成功。
### 6.1 ⚠️ fork bomb 防线(最要紧)

`infra/ops/doctor.py`:

```python
SNAPSHOT_ENTRYPOINTS = ("dumper/dump.py", "dumper/snapshot.py", "/cockpit/snapshot")
```

**按路径字符串匹配。** 搬完不改 = 那道防线对新路径完全失效。
必须换成 `brain-mcp/projection/snapshot.py`(以及 `dump.py` 若删则移除该条)。

> ✅ **好消息**:它的自检写得够硬 ——
> `chk(..., st == "red" and "拒绝执行" in det)` 断言了 detail 里必须含"拒绝执行",
> 所以路径失配时命令会**真的被执行**、detail 里没有那句话 → **自检大声变红**,
> 不是静默失效。忘了改会被 `doctor.py --selftest` 抓住。

同时 `doctor.py::_selftest()` 里那条 `"cmd:python3 dumper/dump.py --selftest"` 也要换。

### 6.2 容器挂载(上周咬过一次的地方)

`docker-compose.yml` **两处** `- ./dumper:/one-creator/dumper:ro`
(`brain-mcp` 与 `brain-mcp-orchestrator`)。搬完这两行删掉 ——
代码已经在 `./brain-mcp` 里,而那个挂载本来就有。

> 挂载少一个,`/cockpit/health` 照样 200、`/cockpit/snapshot` 才炸 ——
> `selftest_mounts.py` 的开篇就是记这个坑的。**改完必须跑它。**

### 6.3 `brain-mcp/tests/selftest_mounts.py`

- `SCAN = ("brain-mcp", "dumper")` → 去掉 `dumper`
- 两条说明串引用 `dumper/apply.py::_apply_project` / `dumper/apply.py 写 goal/...` → 换路径

### 6.4 三处 sys.path hack → 删除

`serve/cockpit_routes.py` · `serve/admission_routes.py` · `intent/control/declare_api.py`。
删掉 `sys.path.insert(..., _REPO/"dumper")`,改成扁平 `import`。

### 6.5 仓外消费者

- `project/project-ops/sensors.py`(自己 `sys.path.insert(REPO/"dumper")` 后 `import snapshot`)
- `e2e/mock/mock_brain.py`(同款)

### 6.6 `infra/system.yaml`

- `host-cron-bus-sync` 组件:`doctor: backup-age:../oc-cockpit-bus:0.5` ——
  **它现在就是红的**(bus 最后提交 2 天前),而且会永远红。**顺手删掉这个组件。**
  > 永远红且红得没意义的指标,会训练你忽略所有红。与"假绿"是同一类病,方向相反。
- 任何 `declared_in: dumper/...` 的组件,路径同步更新。

### 6.7 跨仓镜像(只需知会,不改代码)

`gate/ingress.py` 的 `TARGETS` 闭集与 `oc-cockpit/panel/src/intents.ts` 是一对镜像
(多份 brief 里写着"必须一起改")。**本次不改闭集内容**,但那边注释里引用的
`dumper/intents.py` 路径过期了 —— 记进 oc-cockpit 的待办,不在本 ticket 动手。

### 6.8 文档

- `dumper/README.md`:**不是搬,是重写**(现版本描述的是 bus 时代 + 撒谎的"只读纪律")。
  拆成 `projection/README.md` 与 `gate/README.md`。
- ADR **不改**(不可变历史)。迁移 ADR 里放 §3 的映射表,让后来者能顺藤摸瓜。
- `docs/` 下引用 `dumper/` 路径的正文按需更新(briefs / design 可改,ADR 不可)。

---

## 7. 迁移后的依赖图(验收时对照)

```mermaid
flowchart TB
  subgraph SERVE["serve/ · HTTP 面"]
    CR[cockpit_routes]
    AR[admission_routes]
  end
  subgraph INTENT["intent/ · L2 工具面"]
    DA[control/declare_api]
  end
  subgraph GATE["gate/ · 边界(全在这)"]
    EG[egress<br/>出境减法]
    IN[ingress<br/>入境校验]
    AD[admission<br/>准入]
    PE[persona]
  end
  subgraph PROJ["projection/ · 读模型"]
    SN[snapshot] --> ADP[adapters ×9]
  end
  subgraph DECL["declare/ · 声明层写"]
    AP[appliers]
  end
  CR --> SN
  SN --> EG
  AR --> AD
  DA --> IN --> AP
  AP --> NAT["native/ · registry/<br/>声明层 yaml"]
  ADP --> NAT
```

**两条应当成立的不变式**(可断言):
1. `projection/` 的产出**只能**经 `gate/egress` 构造 —— 现有的脏数据测试继续守。
2. `declare/appliers` 只能被**过了 `gate/ingress`** 的意图调用 —— `declare_api` 里
   `validate()` 与 `_apply_*()` 成对出现。

---

## 8. 迁移步骤(严格按序,每步独立可验)

> 全程遵守法则 1:**这几步里一行实现代码都不改**,只有 `git mv` + 路径引用。

1. **建骨架**:`brain-mcp/projection/`;`_paths.py` 加 `projection` 与 `projection/adapters`;
   新建 `_repo.py`(把 `dumper/_bootstrap.py` 的 `ensure_*` 与 `REPO` 原样搬进来);
   **建 `brain-mcp/.gitignore` 含 `.state/`**(§6.0 第 2 条,先做,免得后面误提交)。
   > `declare/` 不建 —— 见 §4.2。
2. **`git mv` C 类(零依赖,先搬最安全的)**:`admission.py` → `gate/`。
   改 `admission_routes.py`,删 hack。跑 `selftest.py` + 手测 `GET /admission`。
3. **`git mv` B 类**:`intents.py` → `gate/ingress.py`;`apply.py` → `intent/control/appliers.py`。
   改 `declare_api.py`(`import ingress as I` / `import appliers as A`),删 hack。
4. **`git mv` A 类**:`whitelist.py` → `gate/egress.py`;`snapshot.py` + `adapters/` +
   `fixtures/` → `projection/`。`snapshot.py` 里 `import whitelist as W` → `import egress as W`。
   改 `cockpit_routes.py`,删 hack。
5. **CLI 合并**:`dump.py` 的 `--selftest`/`--dry-run` 并进 `projection/snapshot.py::__main__`;
   删 `dump.py` · `dump_bundle.py` · `cron.sh`。
6. **改仓外引用**:`doctor.py`(§6.1 两处)· `docker-compose.yml`(§6.2)·
   `selftest_mounts.py`(§6.3)· `sensors.py` · `mock_brain.py` · `system.yaml`(§6.6)。
7. **文档**:重写 README(§6.8)。
8. **删空目录** `dumper/`。

**每一步跑一次 §9 的自检**,红了就停在那一步,不要往下堆。

---

## 9. 验收清单

**本机**:

- [ ] `python3 brain-mcp/tests/selftest.py` rc=0
- [ ] `python3 brain-mcp/tests/selftest_layering.py` rc=0(分层断言没被搬坏)
- [ ] `python3 brain-mcp/tests/selftest_mounts.py` rc=0 ← **本次最关键**
- [ ] `python3 brain-mcp/projection/snapshot.py --selftest` rc=0(原 `dump.py --selftest`)
- [ ] `python3 brain-mcp/intent/control/appliers.py --selftest` rc=0(原 `apply.py --selftest`)
- [ ] `python3 infra/ops/doctor.py --selftest` rc=0 ← **§6.1 忘改的话这里会红**
- [ ] `python3 brain-mcp/serve/cockpit_routes.py` rc=0
- [ ] `python3 docs/adr/scripts/validate-adr.py docs/adr` rc=0
- [ ] `grep -rn "dumper" --include=*.py --include=*.yml --include=*.yaml .` → **零命中**
      (docs/adr 除外,那是不可变历史)
- [ ] **负向验证**:临时把 `doctor.py` 的 `SNAPSHOT_ENTRYPOINTS` 改回旧路径 →
      `doctor.py --selftest` 必须变红。**不能只看它绿。**

**核心机(经 handoff)**:

- [ ] 🔴 **先手动搬运行态文件**(§6.0),重启**之前**做
- [ ] `docker compose up -d brain-mcp brain-mcp-orchestrator` 后两个容器 Up
- [ ] `GET /cockpit/health` → ok · `GET /cockpit/snapshot` → 12 源齐全
- [ ] 🔴 `GET /admission` 的 `keys` 数组**非空**,且长度与迁移前一致
      —— 【200 但 keys 为空】**算失败不算成功**(§6.0)
- [ ] 手拿真 token 实调一次 `mcp.enjoyapier.cloud`,**不是 401**
- [ ] 手调一次 `project_upsert` 写通道通(声明层真的落盘)
- [ ] 面板一屏数据与搬迁前一致

---

## 10. 不做什么(边界)

1. **不拆 `appliers.py`**(47KB,内含 5 个 applier)。拆是好事,但**是下一个 ticket** —— 法则 1。
2. **不统一既有 8 个文件的 `_REPO`**。同上。
3. **不动 `oc-cockpit`**。那边只有注释里的路径过期,记待办。
4. **不改任何 ADR**。不可变历史;迁移 ADR 里放映射表。
5. **不改 `TARGETS` 闭集 / 白名单字段范围**。本次是**纯搬迁**,契约一个字不动。
6. **不删 `oc-cockpit-bus` 远端仓**。那是独立决定,与本次无关
   (删远端不可逆,而留一个死仓成本几乎为零)。

---

## 11. 一句话总纲

> **`dumper` 的名字绑在传输上,传输一死,名字就成化石。**
> 新结构按「它做什么」命名:`projection/` 投影、`declare/` 声明层写、`gate/` 守边界。
> **搬迁中唯一不许妥协的是:三道边界必须并排站在 `gate/` 里、看得见** ——
> 因为看不见的边界,迟早被绕过。
