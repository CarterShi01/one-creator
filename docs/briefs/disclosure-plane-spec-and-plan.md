# 暴露面 —— 执行计划

> 机制 [`docs/design/2-interfaces/interfaces.md`](../design/disclosure-plane.md)
> 前置 [`hand-oc-contact-surface.md`](../design/hand-oc-contact-surface.md) · [`brain-mcp-architecture.md`](../design/brain-mcp-architecture.md) · [`control-plane.md`](../design/control-plane.md)
>
> **本文写给执行者(可能是能力较弱的 agent)。** 每一步都是可直接粘贴的命令 +
> 期望输出 + 失败怎么办。**不需要你做任何架构判断** —— 判断已全部做完并写进 §3 的映射表。
> **遇到表里没有的情况,停下来报告,不要自己决定**(§0.4 列了已知的三处)。

---

## 0. 读之前必须知道的五条

### 0.1 ★ 过渡期模式:先加不删,四步走(有既有样板,照抄)

`intent/serve/context_resources_api.py` 的头注释记录了 OC **已经走通过一次**同样的迁移:

> 与 `context_read.py`(Tool)的关系:**这是同一件事的正确原语**。Tool 版保留一个过渡期,
> 因为它的签名是 Panel 的契约,不能单方面改;部署顺序恒为 core 先、Cockpit 后。

**本轮每一条搬迁都照这个四步走,不许跳步:**

```
第1步  加 resource        ← 新增,老 tool 原样不动
第2步  切手侧 command      ← 改 team/core/commands/*.md 的引用
第3步  观测一段(≥1 个真实会话)
第4步  删老 tool           ← 确认零消费者才做;本轮 ①不做第4步
```

> ⚠️ **本轮只做第 1–3 步。第 4 步(删 tool)不在 ① 范围内** ——
> 删除意味着 N 变小,而 N 的变化正是 §4 那个观测的自变量,要在观测记录完成后单独做。

### 0.2 ⛔ resource 层无法在 Windows 开发机验证

`context_resources_api.py` 头注释原文:

> ⚠️ **本模块是全流程唯一无法在开发机验证的一层**:`mcp` 包不在 Windows 开发机上,
> FastMCP 的 resource API 形状只能按文档写。

因此**沿用它已经建立的分层**,不要打破:

| 层 | 放哪 | 谁能验 |
|---|---|---|
| 真正的逻辑 | `native/<domain>/*.py`,**纯 Python** | 开发机 + 核心机都能全测 |
| MCP 绑定 | `intent/serve/*_resources_api.py`,**薄到出错就是 import/attribute 级** | **只有核心机** |

**绑定层里不许有业务逻辑。** 出错必须是响亮的 import/attribute 失败,
不许静默降级成"资源面没上但服务起来了"(那会伪装成"什么都没有")。

### 0.3 ⛔ 本轮零权限语义变更

`disclosure-plane` 管「**列不列**」,`control-plane` 管「**能不能调**」。
**不要碰** `gate/persona.py` 的授权判定、`intent/control/scope.py` 的行级隔离、
任何 `PERSONA.X <= _surface` 判断。resource 的可见性走 `context_resources_api.py`
已有的 `_visibility(principal, role, cockpit_principals)`,**照抄,不要自己写一套**。

### 0.4 ⛔ 三处已知的"停下来问",不要自己决定

| # | 不确定的事 | 为什么不能猜 |
|---|---|---|
| **Q1** | `team_roster(manifest=True)` 是什么语义?它是"有地址"还是"查询"? | 决定它归 resource 还是留 tool。没读懂就归类 = 制造第二份错清单 |
| **Q2** | `context_read` 的 Panel 契约是否已失效?(`oc-cockpit` 已停 publish,d5b3e5f1) | 决定过渡期能否提前结束。**本轮无论如何都不要删它** |
| **Q3** | `recall_notebook` 在 `intent/serve/recall_api.py:115` 与 `intent/serve/notebook_api.py:61` **重复定义、逐字相同** —— 哪一个是活的? | 搬错文件等于没搬。**先查清楚哪个真正注册进了 server** |

**回报格式**:在 `docs/handoff/<单子>/<NNN>-core-report.md` 里写明"Q1 我查到 X,据此建议 Y",
由 dev 侧裁定后再动。**不要边猜边改。**

### 0.5 每一步失败时的统一动作

1. **停**,不要继续下一步,也不要"绕过去试试"。
2. `git status` + `git diff --stat`,确认改了哪些文件。
3. 按 [`docs/handoff/README.md`](../handoff/README.md) 的日志硬规则回报:
   失败命令 + 退出码 + 前后各 ~20 行;**超 100 行说明还没定位**;token/密码/authkey 全打码。
4. 需要回滚就 `git checkout -- <file>`;本轮全部改动都是**加法**,回滚代价低。

### 0.6 ★ 与 brain-mcp 域优先重构的关系:**完全并行,不必等**

[`brain-mcp-restructure-spec-and-plan.md`](brain-mcp-restructure-spec-and-plan.md) 是另一条线。
**本轮不依赖它落地,它也不阻塞本轮**,三条实证:

| # | 事实 | 证据 |
|---|---|---|
| 1 | **重构一行都还没落地** | `brain-mcp/domains/` 只有一个 `__pycache__` 的 `.pyc`,`git log -- brain-mcp/domains` 为空;`refactor/brain-mcp-intent-layering` 落后 master 797 提交、领先 0(且它是 **bridge** 重构,不是 brain-mcp 重构) |
| 2 | **W1–W3 是纯 `git mv`,移动不会破坏本轮任何 import** | `_paths.py` 已于 2026-08-08 从硬编码清单改为**自动遍历**,其文档原话:"移动目录真的不需要改任何东西,承诺第一次成为结构性质" |
| 3 | **本轮是纯读路径,天然不进 W5 的战场** | W5(抽 `usecases/`)是重构里唯一"真代码改动 + 高风险"的阶段;而重构设计 §5.2 规则二:"**写跨域才要用例;读跨域是组合**"。`team://` `board://` `notebook://` 三个 scheme **没有一个写** |

**因此本轮的唯一配合动作是:新文件直接建在 `domains/<d>/` 的目标位置**(§3.2)。

理由是防孤儿:本轮新增的文件**不在重构的映射表里**——
建在 `intent/serve/` 的话,重构 W1 搬走同目录的存量文件时会把它们落下,
变成没人认领的孤儿(上一轮 P3 修的正是这种"退役 hook 的 `.sh` 在手上变孤儿")。
直接建在目标位置,本轮对重构的迁移量贡献 **= 0**。

> ⚠️ 若你执行时发现 W1 已经开始(`domains/` 下出现了真实源文件),
> **不必改变任何做法** —— 目标位置本来就是那里。

---

## 1. 阶段总览

| # | 阶段 | 无条件? | 本轮做? |
|---|---|---|---|
| **①** | 读路径搬 resources(+ 副产品观测) | ✅ 协议语义 | ✅ **本轮全部范围** |
| ② | 能力声明 `@capability` + 第五条结构不变量 | ✅ 越晚返工越大 | ❌ 待 ① 完成 |
| ③ | 角色去物化 `team_resolve_role` | ✅ 算术 | ❌ |
| ④ | `oc` CLI | ✅ 不锁死地基 | ❌ |
| ⑤ | 域命名空间 `<domain>_<verb>` | ⚠️ 形态由 ① 的观测决定 | ❌ |
| ⑥ | L1 阶段档 | 依赖 ② | ❌ |
| ⑦ | 消歧信号(record 回灌) | 依赖 ③ | ❌ |

**②–⑦ 的规格见 §5,本轮不执行。** 写在这里是为了让 ① 的实现不与它们冲突。

---

## 2. 环境与基线

### 2.1 确认位置与分支

```bash
cd /one-creator && git pull --ff-only
git rev-parse --abbrev-ref HEAD        # 期望 master
git log --oneline -1
```

### 2.2 建工作分支

```bash
git checkout -b feat/disclosure-plane-p1
```

### 2.3 ★ 建立基线(这一步不能跳 —— §4 的观测依赖它)

```bash
# ① 前的工具总数 N₁
python3 - <<'PY'
import subprocess, re, pathlib
n = 0
for p in pathlib.Path("brain-mcp").rglob("*.py"):
    n += len(re.findall(r"@mcp\.tool\(\)", p.read_text(encoding="utf-8", errors="ignore")))
print("静态注册工具数 N1 =", n)
PY

# 真实 server 报出的工具数(以它为准,静态计数只是交叉验证)
# 在核心机上从一个真实 CC 会话里执行 /context,记录 MCP 相关那几行
```

**把 N₁ 和 `/context` 的原文抄进 report。** 没有基线,§4 的观测就是废的。

### 2.4 验收命令(后面每一步都跑它)

```bash
cd /one-creator/brain-mcp && ./run-selftests.sh
```

---

## 3. ① 读路径搬 resources

### 3.1 ★ 完整映射表(执行者只需照做,不需判断)

判据来自设计章 §3 主张一:**能用一个稳定地址指到的 → resource;需要查询/搜索才能定位的 → tool。**
scheme = 域名,与既有 `memory://` `work://` `repo://` 同构。

#### 3.1.1 归 resource(本轮新增)

| 现工具 · 面 | 新 resource URI | 源文件 |
|---|---|---|
| `team_surface(project, scope)` | `team://surface/{project}` · `team://surface/{project}/{scope}` | `intent/serve/team_read.py:15` |
| `team_roster()` 无参 = 全量 | `team://roster` | `intent/serve/team_read.py:30` |
| `team_roster(role=X)` 精确名 | `team://roster/{role}` | 同上 |
| `team_resources(project, hand)` | `team://resources/{project}/{hand}` | `intent/serve/team_read.py:45` |
| `recall_board(view='mine')` | `board://{project}/mine` | `intent/serve/recall_api.py:125` |
| `recall_notebook(path=X)` | `notebook://{path}` | **先查 Q3 哪个文件是活的** |
| `recall_memory(list=True)` 枚举面 | 复用既有 `context://index`,**不新建** | `intent/serve/recall_api.py:94` |

#### 3.1.2 留在 tool(不动)

| 工具 · 面 | 为什么留 |
|---|---|
| `team_roster(capability=/division=/tier=/question=)` | 关键词/条件**查询**,无稳定地址 |
| `recall_memory(query=)` | 搜索 |
| `recall_notebook(query=)` | 搜索 |
| `recall_board(view='list'/'boards'/'digest')` | 座舱面 + 多为查询。**这正是问题 C 的解**:手面走 URI、座舱面走 tool,两者在语法上天然分开 |
| `context_read` | 过渡期未结束(见 Q2)。**本轮绝对不删** |

#### 3.1.3 ⛔ 不在本轮范围

- 删除任何现有 tool(§0.1 第 4 步)
- 改任何工具的**名字**(那是 ⑤,且形态未定)
- 碰 `gate/persona.py` 的授权判定(§0.3)

### 3.2 实现步骤

#### 第 1 步 · 纯 Python 逻辑层(开发机可全测)

**★ 直接建在 `domains/` 下,不要建在 `native/` 或 `intent/serve/`**(理由见 §0.6):

```
domains/team/team_resources.py             ← team:// 的 read/list
domains/execution/board_resources.py       ← board:// 的 read
domains/notebook/notebook_resources.py     ← notebook:// 的 read
```

域的归属**不是我拍的**,取自 brain-mcp 重构计划 §4.1 映射表:
`team_read.py → domains/team/` · `kanban_* → domains/execution/` · `notebook_api.py → domains/notebook/`。

命名沿用既成模式 `<d>_resources.py` + `<d>_resources_api.py`
(= `context_resources.py` + `context_resources_api.py`),**不发明新格式**。

> ⚠️ **两个 "resource" 概念别混**:
> · **MCP resource**(本轮做的)= `team://` 这样的 URI 可读面;
> · **OC 资源候选**(既有)= `resources.yaml` 里的 skill/mcp/plugin,由 tool `team_resources()`
>   与 `resource_tools.py` 承载,**本轮完全不碰**。
> 文件 `domains/team/team_resources_api.py` 与函数 `team_resources()` 同名不同层,
> Python 里合法(`context` 域已是这个模式),但读代码时别看串。

**照抄 `native/context/context_resources.py` 的形状**(重构后它会移到 `domains/context/`,
今天仍在 `native/context/`,`_paths.py` 自动遍历,import 写扁平名即可)。

每个模块暴露两个函数,签名与 `context_resources.ContextResources` 一致:

```python
def read(uri: str, *, visibility: str) -> dict:   # {"contents": [{"text": ...}]}
def list_(*, visibility: str) -> dict:            # {"resources": [...]}
```

**不存在时抛 `ResourceNotFound`**(复用 `context_resources.ResourceNotFound`),
由绑定层翻成 JSON-RPC -32602 —— 缺席与无权同貌(ADR 0078)。

配套测试放 `brain-mcp/tests/`,**这一层必须 100% 可在开发机跑通**。

#### 第 2 步 · MCP 绑定层(只有核心机能验)

新建 `domains/team/team_resources_api.py` · `domains/execution/board_resources_api.py` ·
`domains/notebook/notebook_resources_api.py`,**逐字照抄 `context_resources_api.py` 的结构**:

- `register(mcp, *, io, principal, role, resources=None, cockpit_principals=None)`
- 开头做能力探测:`if not hasattr(mcp, "resource"): raise ResourceSurfaceUnavailable(...)`
- 复用 `_visibility(principal, role, cockpit_principals)`,**不要自己写权限推导**
- 每个 `@mcp.resource("team://roster/{role}")` 函数体只做 `return await io(_read, uri)`

在 `server.py` 里注册这几个新模块(位置紧邻 `context_resources_api` 的注册处)。

#### 第 3 步 · 切手侧 command 引用

| 文件 | 行 | 现在写的 | 改成 |
|---|---|---|---|
| `team/core/commands/do.md` | 42, 45, 46 | `team_surface` 读本项目 roster | 优先读 `team://surface/{project}`;查询才用 `team_surface` |
| `team/core/commands/next.md` | 26, 36 | `recall_board(view=mine)` | `board://{project}/mine` |
| `team/core/commands/ask.md` | 32 | `recall_board` | `board://{project}/mine` |
| `team/core/commands/brain.md` | 107–108, 124–125, 135 | `team_surface`/`team_roster`/`team_resources`/`recall_memory`/`recall_notebook` | 读面改 URI,查询面保留工具名 |
| `team/core/commands/README.md` | 33–35, 71 | 命令↔工具映射表 | 同步更新(**它是 ⑥ 的雏形,别让它过期**) |

> ⚠️ **`do.md:45-46` 那段写着"`team_surface` 已经零漂移、不要再维护静态角色目录"** ——
> 这条判断**保留有效**,只是承载物从 tool 换成 URI。改文案时不要把这条纪律一起删掉。

#### 第 4 步 · 本轮不做(§0.1)

### 3.3 验收

```bash
cd /one-creator/brain-mcp && ./run-selftests.sh          # 全绿
```

在核心机的真实 CC 会话里逐条确认:

| # | 怎么验 | 期望 |
|---|---|---|
| A1 | 读 `context://index` | `resourceTemplates` 里出现 `team://` `board://` `notebook://` |
| A2 | 读 `team://roster` | 返回全量 roster,内容与 `team_roster()` 一致 |
| A3 | 读 `board://<项目>/mine` | 与 `recall_board(view='mine')` 结果一致 |
| A4 | 用 partner 身份读 `memory://global/*` | 仍然拒绝(**证明没碰权限**) |
| A5 | 老 tool 全部照常可调 | 过渡期语义(§0.1) |
| A6 | `/next` 跑通 | 手侧 command 切换没破 |

**A4 是本轮最重要的一条** —— 它证明「列不列」的改动没有渗进「能不能调」。

---

## 4. ★ ① 的副产品:那个决定 ⑤ 形态的观测

设计章 §2.1 有一条**未验证的前提**:CC 对 MCP 工具到底注入什么(名字?还是全 schema?)。
CC 闭源,读 OC 的代码回答不了。**① 天然就是对照组,顺手记两个数即可,不要专门造实验。**

```
① 前:N₁ 个工具,一次真实会话的 /context 原文        ← §2.3 已记
① 后:N₂ 个工具(本轮 N₂ = N₁,因为不删 tool)
```

⚠️ **本轮 ① 不删 tool,所以 N 不变,这个观测拿不到差值。**
真正能取到差值的时机是 §0.1 的**第 4 步**。因此:

> **请在 report 里明确回报:`/context` 里 MCP 那几行的原文 + 数值。**
> 有了 ① 前的读数,等第 4 步删掉 M 个 tool 后再读一次,差值 / M 就是每工具单价。
> **这一步只需要你抄一个数,不需要你做任何判断。**

三种读数对应三个结论(dev 侧裁定,执行者不必判断):

| 观测 | 结论 |
|---|---|
| 随 N 线性且斜率随描述长度变 | schema 全量常驻 → A2 那一行仍然成立 |
| 随 N 线性但斜率与描述长度无关 | 只注入名字 → 斜率 = 每工具单价 |
| 几乎不随 N 变 | 名录问题在 CC 这一手上已消失 → 主战场转向 B(准确率) |

---

## 5. ②–⑦ 规格(本轮不执行,写在这里是为了 ① 不与它们冲突)

| # | 规格要点 | ① 要留的接口 |
|---|---|---|
| **②** | `@capability(kind, domain, phases, summary, gate)` 装饰器;`app/surface.py` 全量派生;第五条结构不变量入 CI | ① 新增的 resource **函数上先不加装饰器**,但**位置**要能被扫到(统一放 `domains/<d>/<d>_resources_api.py`,见 §0.6) |
| **③** | `team_resolve_role(intent, project, phase)` → 1–3 候选 + 完整角色正文;`/do` 用 Task 起 subagent | ① 的 `team://roster/{role}` 正好是它取正文的地址 |
| **④** | `oc` CLI,复用 `usecases/`,`--help` 三层;与 MCP 共内核 | ① 的 `native/*_resources.py` 是纯 Python,CLI 可直接复用 |
| **⑤** | 工具名统一 `<domain>_<verb>`;`persona.py` 混轴常量按域重排 | ① **不改名**,避免与 ⑤ 撞车 |
| **⑥** | 6 个 command 各声明能力档;`commands/README.md` 那张表改为**派生产物** | ① 第 3 步已在手工维护它 —— 别让它过期,⑥ 会以它为验收基准 |
| **⑦** | `record` 域执行史回灌 `team_resolve_role` 排序 | 无 |

---

## 6. 提交

```bash
cd /one-creator
git add -A
git commit -m "feat(disclosure): ① 读路径搬 resources —— 判据换成「有没有地址」

team:// board:// notebook:// 三个 scheme 按域新增(与既有 memory:// work:// 同构)。
过渡期模式照抄 context_resources_api.py 的既有样板:先加不删,老 tool 原样保留。

recall_board 的 view 拆分顺带结清了 hand-oc-contact-surface §4a 标为
「待单独设计」的粒度问题 —— 手面走 URI、座舱面走 tool,两者语法上天然分开。

设计 docs/design/2-interfaces/interfaces.md · 计划 docs/briefs/disclosure-plane-spec-and-plan.md"
```

**不要 push 到 master。** 推工作分支,由 dev 侧合。

---

## 7. 本轮完成的判据

- [ ] `run-selftests.sh` 全绿
- [ ] A1–A6 六条验收全过,**A4 必须过**
- [ ] Q1/Q2/Q3 三个问题在 report 里有明确回答(可以是"查到 X,建议 Y",不能是"我按 Z 处理了")
- [ ] `/context` 的 MCP 读数原文抄进 report
- [ ] 没有删除任何现有 tool
- [ ] 没有改动 `gate/persona.py` 的授权判定
</content>
