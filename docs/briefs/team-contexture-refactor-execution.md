---
doc: work
title: "Team 域 Contexture 化 —— 重构执行计划"
status: planned
owner: architect
workitem_ref: ""
---

# Team 域 Contexture 化 —— 重构执行计划

> 基线：`one-creator@0ba610c5` · `contexture@ff8f443`(v0.6.0)。
> 实施 Session 必须重新记录实际 SHA 与工作区状态，不得把本文日期当未来事实。
>
> **取代** `team-on-contexture-design.md` 与 `team-contexture-subtree-and-gateway-execution-plan.md`
> 的目录与实现部分（那两份假设「数据驱动 + 独立服务」，两个前提都已被推翻）。
> ADR 0118 的网关与 Channels 部分仍成立，profile 组织部分待改写。

---

## 0. 决定

| | |
|---|---|
| **位置** | **原地**：`oc_app/domains/team/`。不拆独立服务，不新建顶层目录 |
| **形态** | 一个 profile 一个类；`Role` / `Skill` / `Tool` 之外**不造任何基类**，唯一例外是 `Profile`（只持标签，不发装备） |
| **真相源** | 类即声明。`roster.yaml` / `catalog.yaml` / `hands.yaml` / `labels.yaml` 翻译完删除 |
| **正文** | 留 markdown，与类同名并排（`architect.py` + `architect.md`）。实测正文中位 3.2 KB，内联不现实 |
| **不拆服务的理由** | Team 的技能与 oc_app 的一级公民操作**本来就不该有关系**；现有的跨域引用是历史债、要删。既然不需要跨森林引用，拆服务只剩成本 |

### 0.1 roster 与 squad：概念留下，文件不留

ADR 0038 早就把这两个分清了：

> **enabled 集不进 roster**：squad 真相在脑侧 `projects/<slug>/squad.yaml`（ADR 0039），
> **不回写 as-code `roster.yaml`** —— **roster 是「队伍池子的真相」，squad 是「这项目开了谁」**。

本次重构不改这个区分，只改 roster 的**载体**：

| | 是什么 | 之前 | 之后 |
|---|---|---|---|
| **roster** | 队伍池子的真相；变更走 PR | `roster.yaml`（as-code 的 YAML） | **`profiles/` 下的类**（as-code 的代码）+ `ROSTER` 元组 |
| **squad** | 这项目开了谁；日级变化 | `projects/<slug>/squad.yaml` | **不变，仍是 YAML** |

所以：

- **`roster.yaml` 不保留。** 类就是声明，留一份 YAML 等于同一件事的第二份拷贝。
  `catalog.yaml` / `hands.yaml` / `labels.yaml` 同理。
- **「roster」这个概念保留**，它现在是 `profiles/__init__.py` 里的 `ROSTER` 元组
  —— 一个类的 tuple，不是一个类。**不要为它造一个 `Roster` 对象**：
  在 Contexture 里花名册就是 `Team` 这个 Role 的 children，
  `contexture_open("team")` 返回的就是它。
- **`slug` 这个词不借用。** 它属于 project（`oc_slug()` · `.oc/` 锚 ·
  `projects/<slug>/squad.yaml`，ADR 0039）。profile 的名字就叫 `name`，
  在 `super().__init__()` 里显式传，和框架每个节点一样。
- **给非 Python 消费者的机读投影**（cockpit、手侧 `.oc/team.json` 缓存）
  经 `team/ops/manifest` 这个 Tool 出，**不落一份文件**。

---

## 1. 纪律（违反任何一条就停下来）

1. **`Profile` 基类只持标签，不发装备。** 装备一律写在子类的 `skills=` / `tools=` 里。
   读一个 profile 的类必须能知道它全部能干什么——这是整次重构的验收标准，不是风格偏好。
2. **不造新词。** `Role` / `Skill` / `Tool` 是框架的；`profile` / `skill` / `hand` / `squad` /
   `connector` 是仓库已有的。**没有第三套词汇。**
3. **翻译与写内容分开。** 桶①是翻译（可机器对账），桶③是写内容（要判断）。
   不许把"补一段程序"混进"搬一个 YAML"的提交里。
4. **删除必须先证明无人引用。** 每一次删除前跑一次全仓 grep，把结果贴进提交信息。
5. **旧实现在 Step 5 之前一个字节不动。** 新旧并存，靠差分测试对账。

---

## 2. 技能分诊与处置（已判定）

31 个被绑定 + 12 个孤儿 = 43 份技能声明。逐个定去向。

### 2.1 桶① 直接翻译（6 个）

`architecture-review-rubric` · `claude-code-sanitize` · `notebook-synthesis` ·
`owasp-asvs-review` · `write-design-doc` · `write-prd`

有正文、不引用 oc_app 操作。**原样搬。**

### 2.2 桶② 删除（11 个）

`api-contract-fuzz` · `build-smoke` · `learn-from-spec-kit` · `notebook-gardening` ·
`secret-scan` · `ticnote-api` · `write-adr-from-decision` · `write-plan` ·
`write-report` · `write-spec` · `writing-plans`

它们的正文里带 `report` / `work_signal` / `work_context` / `team_commit` / `workitem_ref` ——
是「把管理一级公民的功能放在 team 里」的产物。**整条删，不改写。**

> **删除影响**：这 11 个技能挂在 architect / dev / qa / security / pm 等 profile 上，
> 删后这些 profile 的 `skills` 会变少。Step 3 逐个 profile 复核时，
> 若确实缺一段程序，作为**新技能**重写（写在 team 的语汇里，不引用任何 oc_app 操作），
> 不要把删掉的正文捞回来。

### 2.3 桶③ 被绑定但无正文（14 个）—— 三条出路，已逐个判定

**判据：技能名 == profile 名，或只有一个 profile 绑且描述的是该角色的职责范围
→ 它不是技能，是身份。降级进 profile 的 `instructions`。**

**A. 写出程序（7 个）** —— 被多个 profile 绑，或单绑但承重：

| 技能 | 绑它的 profile 数 | 为什么值得写 |
|---|---|---|
| `software-development` | 9 | 工程角色的底座手艺 |
| `research` | 9 | 多源检索 + 事实核验 + 引用综合，是真程序 |
| `productivity` | 7 | 幕僚/PM 类的状态汇总与任务组织 |
| `diagramming` | 2 | 画图是手艺 |
| `creative` | 2 | 创意创作 |
| `kanban-orchestrator` | 1 | **承重**：cto 能拆卡的凭据，`is_orchestrator` 判据靠它 |
| `mcp-builder` | 1 | 官方 MCP 设计方法论，有真内容 |

**B. 降级进 profile 的 `instructions`（6 个）** —— 技能名与 profile 重合或单绑职责描述：

| 技能 | 归到哪个 profile |
|---|---|
| `devops` | `devops`（名字完全撞了） |
| `social-media` | `social-media`（同上） |
| `data-science` · `mlops` | 都只被 `data` 绑 → 合进 `data` 的 remit |
| `dogfood` | `qa` |
| `autonomous-ai-agents` | `dev` |

**C. 摘掉（1 个）**：`github` —— `tools/github.py` 会有真正的 Tool，
技能层重复描述同一件事只会让模型多一次选择。

### 2.4 桶④ 有正文但无人绑定（12 个）—— 已逐个判定

| 处置 | 技能 | 去哪 |
|---|---|---|
| **提升成技能** | `finding-unknowns` | 真方法论（抽未知速查卡，来源 Anthropic field guide）。**保留，绑给 `architect` 与 `pm`**；正文里的 `work_report` 引用一并去掉 |
| **删除**（与 docs/design 重复） | `oc-execution-model` · `oc-cross-machine` · `oc-memory-tiering` · `oc-user-dimension` · `records-protocol` | 它们描述的是 OC 系统自身，正文里自己写着「canonical 设计见 docs/design/…」。**同一件事的第二份拷贝，删** |
| **移出 skills/** | `learn-from-harness` · `learn-from-hermes-paperclip-adapter` · `learn-from-mattpocock-skills` · `learn-from-product-manager-skills` · `learn-from-wshobson-agents` | frontmatter 写着 `provenance: {via: repo-learn}` —— 是挖矿记录不是技能。移到 `assets/reference/` 与它们的 submodule 并排 |
| **移出 skills/** | `deploy-beijing-exposed` | 部署记录 → `docs/` runbook |

### 2.5 结果

```
翻译  6（桶①）
新写  7（桶③A）+ 若干（桶②删除后确实缺的，Step 3 判）
提升  1（finding-unknowns）
降级  6（桶③B → profile instructions）
摘掉  1（桶③C）
删除 16（桶② 11 + 桶④ 5）
移出  6（learn-from-* 5 + deploy-beijing-exposed）
```

**最终 `skills/` 里约 14 个类**，每一个都有真正的程序。

---

## 3. 三个类的写法

### 3.1 `Profile` 基类

```python
# oc_app/domains/team/profile.py
from typing import ClassVar
from contexture import Role
from .hands import Hand


class Profile(Role):
    """一个业务身份 = 一个 Contexture Role + OC 自己的几个标签。

    **基类只持标签，不发装备。** 装备一律写在子类的 skills= / tools= 里，
    否则读一个 profile 就不知道它到底能干什么。

    注意这里**没有** name 的 ClassVar：`name` 和框架每个节点一样，
    在 `super().__init__()` 里显式传。`slug` 这个词属于 project
    （`oc_slug()` · `.oc/` 锚 · `projects/<slug>/squad.yaml`，ADR 0039），不借用。
    """

    hand: ClassVar[Hand]                              # 原 labels.hand
    division: ClassVar[str] = ""                      # 原 labels.division
    project: ClassVar[str] = "*"                      # 原 labels.project(适用范围，不是 project slug)
    model: ClassVar[str] = ""                         # 原 model
    fallback_hands: ClassVar[tuple[Hand, ...]] = ()   # 原 execution.fallback_hands

    def __init_subclass__(cls, **kw):
        super().__init_subclass__(**kw)
        if not getattr(cls, "hand", None):
            raise TypeError(f"{cls.__name__} 必须声明 hand —— 一个身份必须知道自己在哪只手上跑")
```

不写 `__init__`：子类的 `super().__init__(name=…, description=…, …)` 直接进 `Role`，
和框架里每个节点的写法完全一致。

**花名册怎么被读到**（§6 的三个外部读点要用）：构造一次，缓存。

```python
# oc_app/domains/team/profiles/__init__.py
from functools import cache

ROSTER = (Architect, Dev, CodeReviewer, ...)       # 类的元组；import 不构造任何东西


@cache
def placements() -> dict[str, tuple[str, tuple[str, ...]]]:
    """profile 名 → (主手, 兜底手)。落卡校验与领卡放置用；构造一次，实测 37 个 4.9 ms。"""
    return {p.name: (p.hand.name, tuple(h.name for h in p.fallback_hands))
            for p in (factory() for factory in ROSTER)}
```

`__init_subclass__` 那两行是原 `declaration_writer.py` 的
`"Team Role labels.hand is required"`，现在**在 import 时就炸**，不用等写入器跑。

### 3.2 一个 profile

```python
# oc_app/domains/team/profiles/architect.py
from pathlib import Path
from ..hands import CLAUDE_CODE
from ..profile import Profile
from ..skills.design import ArchitectureReviewRubric, WriteADesignDoc
from ..skills.engineering import Diagramming, SoftwareDevelopment
from ..tools.docs import LookUpLibraryDocs

HERE = Path(__file__).parent


class Architect(Profile):
    hand, division, model = CLAUDE_CODE, "engineering", "tc-code"

    def __init__(self) -> None:
        super().__init__(
            name="architect",
            description="系统架构师：选型、接口契约、技术路线、架构评审。不写实现，不合并。",
            instructions=(HERE / "architect.md").read_text(encoding="utf-8"),
            skills=[SoftwareDevelopment(), Diagramming(),
                    WriteADesignDoc(), ArchitectureReviewRubric()],
            tools=[LookUpLibraryDocs()],
        )
```

**组级装备不再自动注入。** 原 `roster.yaml` 顶部 `bindings:` 发下来的东西，在子类里写全。
真要复用，用一个**显式函数**在子类里可见地调用，不要用继承——**继承传标签，组合传装备**。

### 3.3 一个外部能力

```python
# oc_app/domains/team/tools/github.py
class OpenPullRequest(Tool):
    def __init__(self) -> None:
        super().__init__(name="open-pull-request",
                         description="从一个已经 push 的分支创建 PR。不会合并它。",
                         read_only=False)

    async def invoke(self, repo: str, title: str, head: str, body: str = "") -> dict:
        return await self.channels.gateway.call(
            "/dev/github", "create_pull_request",
            {"repo": repo, "title": title, "head": head, "body": body})
```

就是一个 `Tool`，schema 从这个签名推。**收窄靠「只写用得到的」**——
上游 github-mcp 有三十多个工具，写两个就是收窄到两个，不需要 `allow` 列表。

---

## 4. 目录终态

```
oc_app/domains/team/
├── __init__.py            惰性导出 Team
├── team.py                class Team(Role) —— 域的根，只做组装
├── profile.py             Profile(Role)
├── hands.py               CLAUDE_CODE · CODEX · HERMES（原 hands.yaml）
├── squad.py               项目运行时选择（从 infrastructure/ 平移，逻辑不动）
│
├── profiles/
│   ├── __init__.py        ROSTER = (Architect, Dev, …)
│   ├── architect.py       + architect.md
│   └── …                  ≤13 个平铺；超过再分组（见 §4.1）
│
├── skills/
│   ├── engineering.py     + engineering/*.md
│   ├── design.py          + design/*.md
│   └── …
│
├── tools/
│   ├── github.py  docs.py  …
│
└── assets/                ← 本阶段不动（治理面、eval，下一阶段处理）
```

**删除的**：`models/` `use_cases/` `infrastructure/` `controllers/` `public_api.py`
`declaration_data/`。

### 4.1 什么时候分组

实测：37 个 profile 若全做根，server instructions 的 roster 是 **3240 字符 vs 预算 1200**
（`contexture/server/instructions.py: ROSTER_BUDGET`）。

本重构里 profile 不是根（`Team` 才是根），所以**不受这条限制**：
`open("team")` 一次返回全部 profile 卡，实测 37 张约 8.6 KB，可接受。

`profiles/` 目录本身：≤13 个文件平铺；超过时按「路由时的第一刀」分子目录，
**目录与树同时分**（子目录的 `__init__.py` 就是那一层的 `Role`）。
不按现在的 13 个部门分——其中 7 个是单人部门。
纪律：**一个分组撑不起一个文件，就撑不起一棵子树。**

---

## 5. 执行步骤

### Step 0 — 基线与差分测试骨架（半天）

1. 记录 `git rev-parse HEAD`、`git status`、`contexture` 的 SHA。
2. 建 `oc_app/tests/migration/check_team_translation.py`：
   先只对**旧实现**跑，证明它能产出每个 profile 的权威视图：

   ```python
   from oc_app.domains.team.infrastructure import TeamYamlRepository
   from oc_app.domains.team.use_cases.resolution import role_view
   repo = TeamYamlRepository(); roster, catalog = repo.roster(), repo.catalog()
   BASELINE = {r["name"]: role_view(r, roster, catalog) for r in roster["roles"]}
   ```
3. 把 `BASELINE` 冻成一份 JSON 快照进 git（`tests/migration/baseline.json`），
   **这样后续每一步都能对着一个不会变的东西比**。

**验收**：快照生成，37 条，进 git。
**回滚**：删文件。

### Step 1 — 骨架 + 一个 profile 打通（1–2 天）

1. `hands.py`（原 `hands.yaml` 的 3 只手 + capability card 里真正被用到的字段）。
2. `profile.py`（§3.1）。
3. `skills/design.py`：`WriteADesignDoc` + `ArchitectureReviewRubric`（桶①，原样搬正文）。
4. `skills/engineering.py`：`SoftwareDevelopment` + `Diagramming`（桶③A，**新写程序**）。
5. `profiles/architect.py` + `architect.md`（正文从 `declaration_data/core/roles/architect.md` 搬）。
6. `team.py`：`class Team(Role)`，`children=[Architect()]`（先只挂一个）。
7. `oc_app/app.py`：`TeamRole` → `Team`。**旧的 `controllers/role.py` 暂时保留但不再注册。**

**验收**：
```bash
python3 tools/migration/check_oc_app_layers.py          # team 那条消失
python3 oc_app/tests/migration/check_team_translation.py --only architect   # 绿
```
差分断言（逐字段，不许豁免）：
```python
old = BASELINE["architect"]
new = index.find("team/architect")
assert new.description == old["description"]
assert type(new).hand.name == old["hand"]
assert type(new).division  == old["division"]
assert type(new).model     == old["model"]
# skills 允许差异，但差异必须在一张明确的「桶②删除 / 桶③降级」白名单里
assert set(old["skills"]) - {s.name for s in new.skills} <= EXPECTED_REMOVALS
```

**回滚**：`app.py` 改回 `TeamRole`，删新文件。

### Step 2 — 技能全量处置（3–5 天）

按 §2 的判定执行，**四类分四个提交**：

1. `feat(team): 桶① 6 个技能原样翻译`
2. `feat(team): 桶③A 7 个技能补写程序` ← **最大工作量，不是翻译是写内容**
3. `refactor(team)!: 桶③B 6 个降级进 profile instructions；桶③C 摘掉 github`
4. `refactor(team)!: 删除桶② 11 个 + 桶④ 5 个；移出 learn-from-* 与 deploy 记录`

每次删除前：
```bash
grep -rn "<skill-name>" --include='*.py' --include='*.md' --include='*.yaml' . | grep -v '^./.git'
```
结果贴进提交信息。

**验收**：`skills/` 下每个类都有非空 `instructions`（框架强制，建索引时炸）。

### Step 3 — 37 个 profile 批量翻译（3–5 天）

按 division 分批，每批一个提交。每个 profile：

1. 建 `profiles/<slug>.py` + `<slug>.md`（正文搬自 `declaration_data/core/roles/<slug>.md`）。
2. 标签一行：`hand, division, model`（+ 需要时 `fallback_hands`）；`name=` 在 `super().__init__()` 里显式传。
3. `skills=` 按 §2 判定后的结果写全（**组级装备也写在这里**）。
4. `tools=` 先留空，Step 4 补。
5. 挂进 `profiles/__init__.py` 的 `ROSTER` 与 `team.py` 的 `children`。

**7 个零装备 profile 单独判存废**：`team-consult` · `team-discuss` · `mongolist` ·
`oc-cockpit` · `project-learner` · `ruthless-vc` · `notebook-editor`。
它们无 skill 无 mcp，只有一句描述——**要么补出内容，要么删掉**，不许原样搬空壳。

**验收**：差分测试对 37 个全绿（skills 差异全在白名单内）。

### Step 4 — 外部能力（3–5 天）

**这一步是设计不是翻译。** 51 个 (profile, mcp) 对、18 个不同的 mcp，逐个回答
「这个 profile 真正用它的哪几个操作」。

- 已有 `allow` 的 5 个（dev / frontend / code-reviewer / devops / pm）→ 照抄成 Tool 类。
- 其余 allow-all → **必须逐个决定，不许照搬「全部」**，否则收窄就没了。
- `serena` / `codebase-memory` 必须与工作树同机 → **不进树**，留手侧原生注册。
- `a-browser` / `a-cu` / `a-win` 是 substrate 远程手桥 → 同上。

`channels.py`：`OneCreatorChannels` 增加 `gateway` 句柄（`Channels.open()` 里 `enter`）。

**验收**：每个 profile 的 `tools` 集合与它在网关那条路由允许的集合一致
（Step 6 接上生成器后自动比对）。

### Step 5 — 拆除旧层（1–2 天，**必须在 Step 3 验收之后**）

1. `squad.py` 从 `infrastructure/` 平移到域根，逻辑不动，只改 import。
2. 删 `models/` `use_cases/` `infrastructure/` `controllers/` `public_api.py`。
3. 删 `declaration_data/`（四份 YAML + `roles/` + `skills/`）。
4. 修所有引用点（下面 §6）。

每一项删除前跑 grep，结果进提交信息。

### Step 6 — 修引用点与收口（1–2 天）

**三个 oc_app 侧读点**（它们今天读 `channels.team_repository.roster()`，YAML 死后要换源）：

| 位置 | 现在 | 之后 |
|---|---|---|
| `oc_app/use_cases/work_lifecycle/planning.py:25` | roster 里的角色名闭集 | `placements().keys()` |
| `oc_app/domains/work_execution/controllers/role.py:74` | 角色 → hand + fallback | `placements()[role]` |
| `cockpit/backend/snapshot.py:91` | 读整份 roster | 同上，投影成它要的形状 |

**其余收口**：

- `oc_app/channels.py`：`team_repository` / `team_declaration_repository` 退役；加 `gateway`。
- `distribution/profiles/business/team_projector.py`：改读 `ROSTER` 类元数据。
- `external/gateway/agentgateway/gen-gateway-config.py`：**当前已跑不起来**
  （`ModuleNotFoundError: resolver`），改读新的 `ROSTER` 与 `tools/`。
- `.github/workflows/team-roster-validate.yml`：`paths` 仍指 `team/core/**` 等
  **已无 git 跟踪文件**的目录，改指 `oc_app/domains/team/**`。
- 重写 `docs/design/2-citizens/team.md`（现在 6 个路径锚点全失效、0 个活代码锚点）。
- 删 `oc_app/tests/migration/`（差分测试是一次性迁移工具，不留成常驻依赖）。
- 删根目录死壳 `team/`（`git ls-files team` = 0，只剩 `__pycache__`）。

---

## 6. 验证矩阵

| 断言 | 怎么测 | Step |
|---|---|---|
| 旧实现的权威视图被冻成快照 | `baseline.json` 进 git，37 条 | 0 |
| team 不再违反分层闸 | `tools/migration/check_oc_app_layers.py` | 1 |
| 每个 Skill 都有非空程序 | 建索引即校验（框架强制） | 2 |
| 每个 Skill 的 `uses` 都能解析 | 建索引即校验（框架强制） | 2 |
| 37 个 profile 逐字段对齐基线 | `check_team_translation.py` | 3 |
| skills 差异全在删除/降级白名单内 | 同上 | 3 |
| profile 的 tools == 网关路由允许集 | 自动比对 | 4/6 |
| 无人再 import 旧四层 | `grep -rn "domains.team.\(models\|use_cases\|infrastructure\|controllers\)"` | 5 |
| 改 roster 会触发 CI | draft PR 实测 | 6 |
| 设计章节锚点不再失效 | `validate-adr.py` 里 team.md 那两条消失 | 6 |

---

## 7. 风险

| 风险 | 应对 |
|---|---|
| **Step 2 的桶③A 是写内容，不是翻译** —— 7 段程序要真写出来，可能比其余所有步骤加起来还久 | 先写 `software-development`（9 个 profile 绑）与 `kanban-orchestrator`（承重）两个，其余可以先降级、后续补 |
| 桶② 删除后某些 profile 明显缺一段程序 | Step 3 逐个复核时作为**新技能**重写，不捞旧正文 |
| 树冻结：改 profile 需要重启 oc-app | 秒级（挂载代码，不重建镜像）；且今天改 roster 本来就要重启网关 |
| Step 4 的 allow-all 连接器决策会拖时间 | 先只做 5 个有 `allow` 的，其余 profile 的 `tools=[]` 空着也能跑 |
| 7 个零装备 profile 的存废决定卡住 Step 3 | 先全部标 `# TODO: 存废待定` 翻过去，不阻塞；Step 6 前必须清零 |

---

## 8. 下一阶段（本文只登记）

| 未决 | 现在在哪 |
|---|---|
| 治理面：team-builder 流水线、checkup、recommend、routing、usage | `assets/governance/`（30 文件 284 KB，含一个独立 MCP server） |
| eval：角色产出的真值预言机 | `assets/eval/`（8 文件） |
| 38 条 cc-plugin 从「Distribution 推」改成「profile 推荐」 | `distribution/render/renderer.py:129` 的 `cc_plugins` 是**所有 profile 的并集**，每只 CC 手装全部 38 个 |
| `/team` slash command 保留 spec 还是迁 Contexture `Prompt` | `distribution/entrypoints/specs/team.md` |
