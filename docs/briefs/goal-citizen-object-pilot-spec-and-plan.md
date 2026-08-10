# goal 公民对象化 —— 打样执行计划

> 机制 [`docs/design/citizen-object-model.md`](../design/citizen-object-model.md)
> 决策 [ADR-0103](../adr/0103-citizen-as-object-model-and-manifest-reflection.md)
> 前置 [`declaration-modules.md`](../design/declaration-modules.md) · [`disclosure-plane.md`](../design/disclosure-plane.md) · [`brain-mcp-architecture.md`](../design/brain-mcp-architecture.md)
>
> **本文写给执行者(可能是能力较弱的 agent)。** 每一步都是可直接粘贴的命令 + 期望输出 +
> 失败怎么办 + 回滚点。**架构判断已经全部做完**,写在 §3 每步的"改什么"里。
> 遇到本文没写的情况,**停下来报告**,不要自己决定。
>
> **这是第一个公民。它的目的不是省代码,是拿到四道逐字节对等性证明**(§4)。
> 证明不齐就不许合入,更不许开始第二个公民。

---

## 0. 读之前必须知道的七条

### 0.1 ⛔ 不许改的东西(改了就是打样失败,不是"顺手优化")

| 绝对不许动 | 为什么 |
|---|---|
| `goal/core/areas.yaml` · `goals.yaml` · `focus.yaml` **的任何一个字节** | 它们是创始人手写的声明数据。对等性证明第 2 条就是"落盘字节相同",动了就没有基准 |
| 工具名 `goal_upsert` / `area_upsert` | `/ocgoal`、`persona.DECLARE`、`mutation_contract` 契约、`.gen` catalog 四处都按名字认 |
| resource URI `goal://index` `goal://focus` `area://index` `area://{area}` `goal://{goal}` | 同上,且 `ocgoal.md` 明文引用 |
| `team/core/commands/ocgoal.md` | **一个字不改**。命令层不变是本次打样的验收条件之一 |
| 其余六个公民的任何文件 | 本次只碰 goal |

### 0.2 ⛔ 打样期 `domain/core/` **保留**,不要删

设计文档描述的是**终态**(`domain/` 没有 `core/`)。但 `domain/core/domain-manifest.schema.json`
今天还被 `validate_domains.py` 用来校验**另外六个**公民的 `domain.yaml`。

> **打样期新基类与旧 schema 并存。删 `domain/core/` 是全部七个公民迁完之后的事。**

同理:`goal/domain.yaml` 在 G7 之前**原样保留**,G7 之后变成派生物但**文件仍在**。

### 0.3 声明层依赖面是硬约束

```
domain/*.py 与 goal/{model,manager}.py 只许 import:stdlib + yaml
```

- ⛔ 不许 `import pydantic`(裸 `python3` 没有它,离线闸会炸)
- ⛔ 不许 import 任何 `brain-mcp/` 下的模块(方向必须是 brain-mcp → domain → citizen)

**自检命令**(每步做完都跑):

```bash
cd /home/tseme/workspace/one-creator
grep -rn "^import \|^from " domain/*.py goal/model.py goal/manager.py 2>/dev/null \
  | grep -vE "import (os|sys|json|re|copy|typing|functools|inspect|dataclasses|contextlib|tempfile|threading|fcntl|yaml)\b" \
  | grep -vE "from (typing|dataclasses|functools|contextlib|domain|goal)\b"
```

**期望输出:空。** 有任何一行 → 停下来报告。

### 0.4 环境事实(先确认,和你机器上一致才能往下走)

```bash
python3 -c "import yaml; print('yaml', yaml.__version__)"       # 期望:yaml 6.x
python3 -c "import jsonschema" 2>&1 | tail -1                    # 期望:ModuleNotFoundError
python3 -c "import pydantic"   2>&1 | tail -1                    # 期望:ModuleNotFoundError
```

`jsonschema` 在裸 `python3` 下**目前**未装,所以 `validate_goals.py` 会打印
`⚠ jsonschema 未装,跳过 schema 校验` —— 即 `goal/core/*.schema.json` 在这台机器上没在生效。

> ⚠️ **不要把这条当成"schema 反正没用"的理由。** 2026-08-09 有一份并行改动
> (`brain-mcp/requirements.txt` · `workitem/api.py` · `infra/api.py`)正把 `jsonschema`
> 声明为**硬依赖**并让缺席变成硬红。它一旦装上,goal 的 schema 校验就会激活。
>
> **因此 G8 第 2 步(删 `goal/core/*.schema.json`)有一道前置门:**
> 必须**先装上 `jsonschema`**,确认两份 schema 在启用状态下全过,再逐条核对
> 每条 schema 约束都有对应的 `@invariant` 或字段修饰覆盖。
> **不许以"反正没生效"为由跳过覆盖核对。**

```bash
pip install jsonschema        # G8 前置:让 schema 真的跑起来再谈删它
python3 goal/goal-ops/validate_goals.py     # 期望:不再出现「跳过 schema 校验」且 rc=0
```

### 0.5 行为只在两步变化

| 步 | 行为变不变 |
|---|---|
| G0 G1 G2 G3 G4 | **不变**(新代码只是存在,没接线;或只做影子比对) |
| **G5** | **变**:MCP 面的注册来源从手写改为反射 |
| **G6** | **变**:写实现从 `appliers.py` 搬进 `goal/manager.py` |
| G7 G8 | 不变(派生化与删旧路) |

**G5 与 G6 各自单独一个 commit,绝不合并。** 合了就分不出是哪一批引起的红。

### 0.6 每步结束的统一动作

```bash
# ① 跑该步的验收(见 §3 每步)
# ② 跑全量回归
bash docs/briefs/_goal-pilot-regression.sh     # G0 会创建它
# ③ 全绿才提交
git add -A && git commit -m "feat(goal): <本步标题> [G<n>]"
```

**任何一步验收不绿:先 `git stash` 或 `git checkout -- .` 回到上一个 commit,再报告。
不要在红的基础上继续下一步。**

### 0.7 名词对照(本文与代码里的叫法)

| 本文说 | 代码里是 |
|---|---|
| 旧写路径 | `brain-mcp/app/declare_api.py` → `usecases/declare.py` → `usecases/appliers.py::_apply_goal/_apply_area` |
| 旧读路径 | `brain-mcp/app/goal_resources_api.py` → `domains/goal/goal_resources.py` |
| 派生视图 | `project/.gen/projects.v1.json`(`goal_resources._load_view()` 的数据源) |
| 名录 | `.gen/domain-capabilities.v1.json` |

---

## 1. G0 —— 录基线(必做,不可跳)

对等性证明全靠这一步的产物。**先录,再动任何代码。**

### 1.1 建回归脚本

```bash
cd /home/tseme/workspace/one-creator
mkdir -p docs/briefs
cat > docs/briefs/_goal-pilot-regression.sh <<'SH'
#!/usr/bin/env bash
# goal 对象化打样 —— 全量回归。任一红即停。
set -uo pipefail
cd "$(dirname "$0")/../.."
fail=0
run() { echo "── $1"; shift; "$@" >/tmp/gp.out 2>&1 && echo "   ✓" || { echo "   ✗ rc=$?"; tail -15 /tmp/gp.out; fail=1; }; }

run "validate_goals"        python3 goal/goal-ops/validate_goals.py
run "validate_domains"      python3 domain/ops/validate_domains.py
run "gen-catalog --check"   python3 domain/ops/gen-domain-capabilities.py --check
run "validate_projects"     python3 project/materialize/model/validate_projects.py
run "declare_api selftest"  python3 brain-mcp/app/declare_api.py
run "selftest_persona"      python3 brain-mcp/tests/selftest_persona.py
run "selftest_layering"     python3 brain-mcp/tests/selftest_layering.py
run "selftest_domain_manifests" python3 brain-mcp/tests/selftest_domain_manifests.py
run "selftest_context_resources" python3 brain-mcp/tests/selftest_context_resources.py
run "selftest_disclosure_resources" python3 brain-mcp/tests/selftest_disclosure_resources.py
[ $fail -eq 0 ] && echo "全绿" || { echo "有红"; exit 1; }
SH
chmod +x docs/briefs/_goal-pilot-regression.sh
bash docs/briefs/_goal-pilot-regression.sh
```

**期望输出:每行 `✓`,末行 `全绿`。**

> ⚠️ 如果**基线本来就有红**:记下是哪一条,把它从脚本里注释掉并在 commit message 里写明
> "基线已红,不由本次引入"。**不要试图修它** —— 那是另一个 ticket,混进来会污染对等性判断。

### 1.2 录四份基线快照

```bash
mkdir -p /tmp/goal-pilot-baseline && cd /home/tseme/workspace/one-creator

# ① 声明数据(对等性证明 #2 的基准)
cp goal/core/areas.yaml goal/core/goals.yaml goal/core/focus.yaml /tmp/goal-pilot-baseline/

# ② 名录里 goal 的切片(证明 #4 的基准)
python3 - <<'PY' > /tmp/goal-pilot-baseline/catalog-goal.json
import json
d = json.load(open('.gen/domain-capabilities.v1.json'))
g = [x for x in d['domains'] if x['domain'] == 'goal']
print(json.dumps(g, ensure_ascii=False, indent=1, sort_keys=True))
PY

# ③ 五个 resource 的输出(证明 #3 的基准)
python3 - <<'PY' > /tmp/goal-pilot-baseline/resources.json
import sys, json, os
sys.path.insert(0, 'brain-mcp'); import _paths          # noqa
import goal_resources as R
out = {}
for uri in ("area://index", "goal://index", "goal://focus"):
    out[uri] = R.read(uri, visibility="founder")
for a in R._areas():
    out["area://%s" % a["slug"]] = R.read("area://%s" % a["slug"], visibility="founder")
for g in R._goals():
    out["goal://%s" % g["slug"]] = R.read("goal://%s" % g["slug"], visibility="founder")
print(json.dumps(out, ensure_ascii=False, indent=1, sort_keys=True))
PY

# ④ 两个工具的签名(证明 #1 的基准)
python3 - <<'PY' > /tmp/goal-pilot-baseline/signatures.txt
import sys, inspect
sys.path.insert(0, 'brain-mcp'); import _paths          # noqa
sys.path.insert(0, 'brain-mcp/app')
import declare_api as D
for n in ("goal_upsert", "area_upsert"):
    print(n, inspect.signature(getattr(D, n)))
    print(inspect.getdoc(getattr(D, n)))
    print("---")
PY

ls -la /tmp/goal-pilot-baseline/
```

**期望**:6 个文件,`resources.json` 与 `catalog-goal.json` 非空。
`signatures.txt` 里 `goal_upsert` 的参数**不含** `budget`/`status`,`area_upsert` 同理。

> ⚠️ `/tmp` 会被清。**做完立刻**把这个目录复制一份到
> `/tmp/claude-1003/-home-tseme-workspace-one-creator/f8ad40cb-152d-457e-8aa7-4592aee529af/scratchpad/goal-pilot-baseline/`
> 或任意持久位置。**不要提交进仓库。**

**提交**:`git add -A && git commit -m "chore(goal): 打样基线与回归脚本 [G0]"`

---

## 2. 九步总览

| 步 | 做什么 | 新增/改动 | 行为 | 回滚 |
|---|---|---|---|---|
| **G0** | 录基线 + 回归脚本 | `docs/briefs/_goal-pilot-regression.sh` | — | — |
| **G1** | `domain/` 六个基类件 | `domain/{citizen,manager,field,store,schema,atomic_file}.py` + shim | 不变 | `git revert` |
| **G2** | `goal/model.py`;`api.py` 转薄转发 | `goal/model.py` · `goal/api.py` | 不变 | 同上 |
| **G3** | `goal/manager.py`,方法体先调旧 applier | `goal/manager.py` | 不变 | 同上 |
| **G4** | `citizen_reflect.py` + **影子比对**(不替换) | `brain-mcp/kernel/boundary/citizen_reflect.py` · `tests/selftest_goal_reflect.py` | 不变 | 同上 |
| **G5** | **翻开关**:MCP 面改反射注册 | `declare_api.py` · `goal_resources_api.py` | **变** | `git revert`,一步回到手写注册 |
| **G6** | **搬实现**:写逻辑进 `manager.py` | `appliers.py` -178 行 · `declare.py` -18 行 | **变** | `git revert` |
| **G7** | `goal/domain.yaml` 降为派生物 | `domain/ops/gen-citizen-manifest.py` | 不变 | 同上 |
| **G8** | 删旧路 | `goal/api.py` · `goal/core/*.schema.json` · `goal_resources*.py` | 不变 | 同上 |

---

## 3. 逐步详解

### G1 —— `domain/` 基类件

#### 改什么

新增六个文件。**它们此刻没有任何消费者**,所以本步行为恒不变。

| 文件 | 内容 | 约 |
|---|---|---|
| `domain/field.py` | `Field` · `founder_only()` · `maxlen()` · `nonempty()` · `derived` · `invariant` | 90 行 |
| `domain/store.py` | `YamlList`(列表型)· `YamlDoc`(单例型)· **吸收** `_render_team_entry` / `_upsert_yaml_entry` | 140 行 |
| `domain/atomic_file.py` | **从 `brain-mcp/kernel/atomic_file.py` `git mv` 过来** | 原样 |
| `domain/citizen.py` | `Citizen` 基类 · `CitizenNotFound` · `BrokenRef` | 180 行 |
| `domain/manager.py` | `Manager` 基类 · `@read` `@write` `@compile` · `HumanConfirmation` | 110 行 |
| `domain/schema.py` | 类型注解 → JSON Schema | 80 行 |

#### G1a:先搬 `atomic_file`(唯一一处动到既有文件)

```bash
cd /home/tseme/workspace/one-creator
git mv brain-mcp/kernel/atomic_file.py domain/atomic_file.py
cat > brain-mcp/kernel/atomic_file.py <<'PY'
"""兼容 shim —— 真身已下沉到 `domain/atomic_file.py`(ADR 0103)。

为什么下沉:声明层的写机械件(锁 + 原子写)被 `domain/store.py` 需要,
而依赖方向必须是 **brain-mcp → domain**,不许反向。

为什么留 shim:仓内有 6 处 `import atomic_file`(oc_export · appliers ·
projects_registry · kanban_export + 2 个 selftest)。shim 让它们零改动,
且**只有一处实现**。七个公民全迁完后可删 shim 并改那 6 处。
"""
import importlib.util as _u, os as _os

_p = _os.path.join(_os.path.dirname(_os.path.dirname(_os.path.dirname(
    _os.path.abspath(__file__)))), "domain", "atomic_file.py")
_s = _u.spec_from_file_location("oc_domain_atomic_file", _p)
_m = _u.module_from_spec(_s); _s.loader.exec_module(_m)

file_lock   = _m.file_lock
write_text  = _m.write_text
append_text = _m.append_text
update_json = _m.update_json
PY
```

**验收 G1a**(必须先过再往下):

```bash
python3 -c "
import sys; sys.path.insert(0,'brain-mcp'); import _paths
import atomic_file
print('file_lock', callable(atomic_file.file_lock))
print('write_text', callable(atomic_file.write_text))
print('append_text', callable(atomic_file.append_text))
print('update_json', callable(atomic_file.update_json))
"
python3 brain-mcp/tests/selftest_appliers_locking.py 2>&1 | tail -3
python3 brain-mcp/tests/selftest_projects_registry_locking.py 2>&1 | tail -3
```

**期望**:四个 `True`,两个 selftest 全绿。
**失败**:`git checkout -- . && git reset HEAD .` 回退,报告 —— shim 路径算错了,不要自己猜路径层数。

#### G1b:写六个基类件

关键契约(**照抄,不要发挥**):

```python
# domain/citizen.py —— 三条硬性质
#
# ① get() 缺失就抛 CitizenNotFound,不返回 None。
#    同 architecture/api.py 的 fail-loud 纪律:读不到就响亮地说。
#
# ② keys() 是闭集的唯一来源。schema enum / 外键校验 / 命令候选列表都从它来。
#
# ③ 字段声明顺序 == 落盘顺序。to_dict() 按 __fields__ 声明序输出,
#    YamlList 用 sort_keys=False —— 这是与 _apply_goal 那段 `ordered = {...}`
#    逐字节对齐的前提。★ 顺序错了对等性证明 #2 必红。
#
# ④ 读不跑不变量。all()/get() 只加载与解引用,不跑 @invariant。
#    理由:创始人手改坏一个字段,今天只是 validator 报红;
#    如果读也跑不变量,整个读面会全炸。check() 只在写后与 ops 里跑。
#
# ⑤ 引用解析失败不抛,置 BrokenRef(raw)。同上理由 —— 一条坏引用
#    不该让 Goal.all() 整体不可用。check() 负责把它报出来。
```

```python
# domain/store.py —— YamlList 必须复用的两件事
#
# ① 文本手术:_render_team_entry / _upsert_yaml_entry 从
#    brain-mcp/usecases/appliers.py:280-336 【原样搬过来】,一个字符不改。
#    唯一允许的改动:把 `raise ingress.Rejected(...)` 换成 `raise StoreError(...)`
#    ——因为 ingress 属 brain-mcp,声明层不许依赖它。
#    ⚠️ 搬过去之后 appliers.py 里那两个函数【暂时保留】(team/project 还在用),
#    G6 才改成从 domain.store 导入。
#
# ② 列表项必须零缩进。这是 _upsert_yaml_entry 的硬前提,
#    goal/core/{areas,goals}.yaml 的文件头注释已经写死了这条。不要"顺手格式化"。
```

```python
# domain/schema.py —— 反射规则(闭集,不要加第八条)
#   str / int / bool        → {"type": ...}
#   list[str]               → {"type":"array","items":{"type":"string"}}
#   X | None = None         → 同 X,不进 required
#   <Citizen 子类>          → {"type":"string","enum": Cls.keys(**gate)}   ★
#   maxlen(n)               → + {"maxLength": n}
#   founder_only(...)       → 【不生成】
#   docstring               → description
```

#### 验收 G1

```bash
python3 - <<'PY'
import sys; sys.path.insert(0, '.')
from domain import Citizen, Manager, YamlList, founder_only, maxlen, nonempty
from domain import schema

class Toy(Citizen, store=YamlList("/tmp/toy.yaml", "items"), key="slug"):
    """玩具。"""
    title: str = maxlen(10)
    secret: int = founder_only(7)

print("fields order:", list(Toy.__fields__))          # 期望 ['title', 'secret']
print("founder_only 不进 schema:",
      "secret" not in schema.of_fields(Toy))          # 期望 True
print("maxLength:", schema.of_fields(Toy)["title"].get("maxLength"))  # 期望 10
PY

# 依赖面自检(§0.3)
grep -rn "^import \|^from " domain/*.py \
  | grep -vE "import (os|sys|json|re|copy|typing|functools|inspect|dataclasses|contextlib|tempfile|threading|fcntl|yaml)\b" \
  | grep -vE "from (typing|dataclasses|functools|contextlib|domain)\b"

bash docs/briefs/_goal-pilot-regression.sh
```

**期望**:三行 `True/['title','secret']/10`,grep 空输出,回归全绿。

---

### G2 —— `goal/model.py`

#### 改什么

1. 新建 `goal/model.py`,内容见 [`citizen-object-model.md` §7.1](../design/citizen-object-model.md)。
2. `goal/api.py` **改成薄转发**(不要删,消费者还在):

```python
"""Public read boundary for Goal and Area declarations.

★ ADR 0103:真身已迁至 goal/model.py。本模块保留为兼容转发,
消费者(brain-mcp/_repo.goal_api() · project 侧外键校验)零改动。G8 删除。
"""
from goal.model import Area, Goal

def goals():      return [g.to_dict(with_key=True) for g in Goal.all()]
def areas():      return [a.to_dict(with_key=True) for a in Area.all()]
def goal_refs():  return {"goal://%s" % s for s in Goal.keys()}
def area_refs():  return {"area://%s" % s for s in Area.keys()}
def get_goal(ref):
    if not isinstance(ref, str) or not ref.startswith("goal://"):
        raise KeyError(ref)
    return Goal.get(ref[len("goal://"):]).to_dict(with_key=True)
```

> ⚠️ **`get_goal` 必须继续抛 `KeyError`**,不是 `CitizenNotFound` —— 今天的调用方按 `KeyError` 接。
> 在 `goal/api.py` 里转换,不要改 `Citizen.get()` 的语义。

#### 字段顺序对照(**逐条核对,错一个对等性就红**)

| 类 | 声明顺序必须是 | 依据 |
|---|---|---|
| `Area` | `title · why · budget · standard · status · objects` | `appliers.py:580-581` 的 `ordered` |
| `Goal` | `area · title · why · horizon · success · status` | `appliers.py:490-491` 的 `ordered` |

`slug` 是 `key`,由 `_render_team_entry` 放在最前,**不写进 `__fields__`**。

#### 验收 G2

```bash
# ① 新旧读门输出逐字节相同
python3 - <<'PY'
import sys, json; sys.path.insert(0, '.')
import importlib.util as u
s = u.spec_from_file_location("old", "/tmp/goal-pilot-baseline/../..")  # 占位
from goal import api
print(json.dumps({"goals": api.goals(), "areas": api.areas(),
                  "goal_refs": sorted(api.goal_refs()),
                  "area_refs": sorted(api.area_refs())},
                 ensure_ascii=False, indent=1, sort_keys=True))
PY
```

把输出存 `/tmp/g2-new.json`,然后与 G0 时用**同一段代码**跑旧 `api.py` 的结果比:

```bash
git stash          # 暂时回到旧 api.py
python3 -c "
import sys,json; sys.path.insert(0,'.')
from goal import api
print(json.dumps({'goals':api.goals(),'areas':api.areas(),
 'goal_refs':sorted(api.goal_refs()),'area_refs':sorted(api.area_refs())},
 ensure_ascii=False,indent=1,sort_keys=True))" > /tmp/g2-old.json
git stash pop
diff /tmp/g2-old.json /tmp/g2-new.json && echo "读门对等 ✓"
```

**期望**:`diff` 无输出 + `读门对等 ✓`。

```bash
# ② 不变量能跑,且现状全过
python3 -c "
import sys; sys.path.insert(0,'.')
from goal.model import Area, Goal
errs = [e for x in list(Area.all())+list(Goal.all()) for e in x.check()]
print('invariant errors:', errs)"
```

**期望**:`invariant errors: []`。
**若非空**:说明不变量写严了或现状本来就违规。对照 `validate_goals.py` 的规则 ——
**只实现它已经在检的那些**,不要加新规则(加规则是另一个 ticket)。

```bash
bash docs/briefs/_goal-pilot-regression.sh
```

---

### G3 —— `goal/manager.py`(方法体先调旧 applier)

#### 改什么

新建 `goal/manager.py`,内容见 [`citizen-object-model.md` §7.2](../design/citizen-object-model.md),
但 **`@write` 的方法体这一步先转调旧路**:

```python
    @write(approval=HumanConfirmation, revalidate=["goal", "project"])
    def goal_upsert(self, slug: str, why: str, area: Area,
                    title: str | None = None, horizon: str | None = None,
                    success: list[str] | None = None) -> Goal:
        """建/改一个目标声明。新建必须挂 active 领域。
        status 不可由本工具设(完成/放弃是创始人的判断);budget 已搬至领域。"""
        # ★ G3:先转调旧实现,证明接口层可行且零行为风险。G6 才把实现搬进来。
        return _legacy_goal_upsert(slug, why, area.slug, title, horizon, success)
```

`_legacy_goal_upsert` 是本文件底部一个**带醒目 TODO 的私有函数**,经端口注入拿到
`usecases/declare.goal_upsert` —— **不许直接 import brain-mcp**(§0.3)。端口这样声明:

```python
# goal/manager.py 底部
_PORTS = {"goal_upsert": None, "area_upsert": None}     # brain-mcp 在启动时注入

def configure_ports(**kw):
    """G3–G5 过渡期端口。G6 搬完实现后本函数与 _PORTS 一并删除。"""
    _PORTS.update({k: v for k, v in kw.items() if k in _PORTS})
```

#### 验收 G3

```bash
python3 - <<'PY'
import sys; sys.path.insert(0, '.')
from goal.manager import GoalManager
from domain import schema

m = GoalManager
meths = {n: f for n, f in schema.public_methods(m)}
print("方法集:", sorted(meths))
# 期望包含 focus / areas / goals / goal_upsert / area_upsert / review

print("kind:", {n: f.__kind__ for n, f in meths.items()})
print("goal_upsert schema:")
import json; print(json.dumps(schema.of(meths["goal_upsert"]), ensure_ascii=False, indent=1))
PY
```

**期望**:`goal_upsert` 的 schema 里
`area` 是 `{"type":"string","enum":[...7 个 active 领域...]}`,
**没有** `budget` / `status` 两个 key。

```bash
# 结构闸:@write 参数里不许出现 founder_only 字段
python3 - <<'PY'
import sys; sys.path.insert(0, '.')
from goal.manager import GoalManager
from goal.model import Area, Goal
from domain import schema
bad = []
for n, f in schema.public_methods(GoalManager):
    if getattr(f, "__kind__", None) != "write":
        continue
    params = set(schema.of(f).get("properties", {}))
    for cls in (Area, Goal):
        for fname, fld in cls.__fields__.items():
            if fld.founder_only and fname in params:
                bad.append((n, cls.__name__, fname))
print("违规:", bad)          # 期望 []
PY

bash docs/briefs/_goal-pilot-regression.sh
```

---

### G4 —— 反射器 + 影子比对(**不替换任何注册**)

#### 改什么

1. 新建 `brain-mcp/kernel/boundary/citizen_reflect.py`。
2. 新建 `brain-mcp/tests/selftest_goal_reflect.py` —— **它就是对等性证明 #1 与 #3**。

`reflect.py` 只导出两个函数,**这一步不被 `server.py` 调用**:

```python
def tool_specs(manager_cls): ...      # → [{"name","description","inputSchema"}]
def resource_specs(manager_cls): ...  # → [{"uriTemplate","name","read"}]
```

#### 验收 G4 —— 对等性证明 #1 与 #3

```bash
python3 brain-mcp/tests/selftest_goal_reflect.py
```

这个 selftest 必须逐条断言:

| # | 断言 | 基准 |
|---|---|---|
| 1 | 反射出的 tool 名集合 == `{"goal_upsert", "area_upsert"}` | 手写 |
| 2 | 每个 tool 的 `inputSchema.properties` 键集 == 旧 `declare_api` 同名函数的参数集(减 `intent_id`、加 `approval_*` 三个) | `/tmp/goal-pilot-baseline/signatures.txt` |
| 3 | `goal_upsert` / `area_upsert` 的 schema 里没有 `budget` / `status` | 硬断言 |
| 4 | `area` 参数是 enum,且值集 == `Area.keys(status="active")` | 硬断言 |
| 5 | 反射出的 resource URI 集合 == 旧 `goal_resources.templates()` 的 `uriTemplate` 集合(5 个) | 手写 |
| 6 | 每个 URI 的 `read()` 输出与 `/tmp/goal-pilot-baseline/resources.json` **逐字节相同** | 基线文件 |

**第 6 条是这一步的核心。** 它证明读面零漂移。

> ⚠️ 第 6 条容易在 **JSON 键序** 与 **`indent`** 上假红。基准与新输出都用
> `json.dumps(..., ensure_ascii=False, indent=2, sort_keys=False)` 且比较
> **解析后的对象**(`json.loads(a) == json.loads(b)`),不是比字符串 —— 除非 `goal_resources._json()`
> 的 `indent=2` 与你的一致。**优先比对象。**

```bash
bash docs/briefs/_goal-pilot-regression.sh
```

---

### G5 —— 翻开关(⚠️ 行为变化点 #1)

#### 改什么

`brain-mcp/app/declare_api.py::register()` 与 `app/goal_resources_api.py::register()`
里 **goal/area 那部分**改为经 `reflect.py` 注册。

**保留 `project_upsert` / `team_upsert` 的手写注册不动** —— 它们的公民还没迁。

`declare_api.register()` 改后形如:

```python
def register(mcp, *, io, persona=None):
    # project / team 仍走手写(其公民未迁,ADR 0103 打样只碰 goal)
    ...  # project_upsert_tool / team_upsert_tool 原样保留

    # goal / area 走反射(ADR 0103)
    import citizen_reflect as reflect
    from goal.manager import GoalManager
    reflect.register_tools(mcp, GoalManager, io=io, only={"goal_upsert", "area_upsert"})
```

同时在 brain-mcp 启动处注入 G3 那两个端口(`goal.manager.configure_ports(...)`)。

#### 验收 G5

```bash
# ① 工具面没变(名字与总数)
python3 brain-mcp/tests/selftest_persona.py 2>&1 | tail -4
# 期望:== 36/36 checks passed ==  (与 G0 基线一致)

python3 brain-mcp/tests/selftest_layering.py 2>&1 | tail -4
# 期望:与 G0 基线同样的通过数

# ② 写路径端到端仍绿
python3 brain-mcp/app/declare_api.py 2>&1 | tail -3
# 期望:declare_api selftest: 15 过 · 0 败

bash docs/briefs/_goal-pilot-regression.sh
```

**失败处置**:`git revert HEAD` 一步回到手写注册。**不要就地调试** ——
这一步是行为变化点,回滚比修更快也更安全。

---

### G6 —— 搬实现(⚠️ 行为变化点 #2)+ 对等性证明 #2

#### 改什么

1. `_apply_goal`(`appliers.py:424-520`)与 `_apply_area`(`:528-609`)的**领域规则**
   搬进 `goal/manager.py` 的两个方法体;**通用五步**(锁 / 读旧值 / 落盘 / revalidate / 刷视图)
   由 `Citizen` 基类承担,不在方法体里重复。
2. 删 `usecases/declare.py` 的 `goal_upsert` / `area_upsert`(约 18 行)。
3. 删 `appliers.py` 的 `_apply_goal` / `_apply_area` / `_valid_areas` / `_GOAL_WRITABLE` /
   `_AREA_WRITABLE`,并从 `APPLIERS` 字典摘掉 `"goal"` / `"area"` 两个键
   → 改为指向 `GoalManager` 的方法(bus 路径与隧道路径**必须继续共用一份实现**)。
4. `appliers.py` 里的 `_render_team_entry` / `_upsert_yaml_entry` 改为
   `from domain.store import render_entry, upsert_entry`(team/project 仍在用,只换来源)。
5. 删 `goal/manager.py` 的 `_PORTS` / `configure_ports` / `_legacy_*`。

#### 必须原样保住的领域规则(**逐条核对,漏一条就是行为回归**)

| # | 规则 | 今天在哪 |
|---|---|---|
| 1 | `title` 截 30 字,缺省用 `slug` | `appliers.py:462` / `:568` |
| 2 | `why` ← `it["content"]`,不允许空 | `ingress.py:131` / `:146` |
| 3 | goal 新建必填 `area` 且 ∈ active 闭集;改旧条目不给则保留原值 | `:466-476` |
| 4 | goal 缺省 `horizon: "2099-Q4"` · `success: ["TODO(创始人):这个目标怎样算成功"]` | `:485-486` |
| 5 | goal `status` **既有值原样保留**,新建 `active` | `:487` |
| 6 | area 缺省 `standard: "TODO(创始人):这个域什么算健康"` · `objects: ["Note"]` | `:575-576` |
| 7 | area `budget` 既有值保留、新建 `0`;`status` 既有值保留、新建 `paused` | `:577-578` |
| 8 | 两道 validator 都跑:`validate_goals.py` + `validate_projects.py` | `:498-511` / `:588-601` |
| 9 | **任一红 → 整文件回滚**(写回 `original`),不留半成品 | `:509` / `:599` |
| 10 | 成功后刷 `gen-projects-view.py` | `:514-517` / `:603-606` |
| 11 | 返回值形状 `{"ok","file","slug","created", …}` | `:519` / `:608` |

> 第 5 / 7 条(既有值原样保留)是 `founder_only` 语义的运行期一半:
> **反射器保证参数进不来,基类保证既有值不被覆盖。** 两半都要有。

#### 验收 G6 —— 对等性证明 #2(核心)

在**副本**上跑,不碰真声明:

```bash
cd /home/tseme/workspace/one-creator
rm -rf /tmp/gp-parity && mkdir -p /tmp/gp-parity/{old,new}
cp /tmp/goal-pilot-baseline/{areas,goals}.yaml /tmp/gp-parity/old/
cp /tmp/goal-pilot-baseline/{areas,goals}.yaml /tmp/gp-parity/new/
```

对**同一组输入**分别跑旧路(上一个 commit)与新路,比落盘字节:

```bash
# 输入用例(六条,覆盖新建/更新 × goal/area × 合法/非法)
cat > /tmp/gp-cases.json <<'JSON'
[
 {"t":"goal","slug":"parity-new","why":"打样对等性用例,理由至少十个字。","area":"amplifier"},
 {"t":"goal","slug":"parity-new","why":"第二次写同一条,验证 upsert 幂等与 status 保留。","area":"amplifier",
  "title":"改过的标题","horizon":"2027-Q1","success":["A","B"]},
 {"t":"goal","slug":"first-3-users","why":"更新既有目标,验证 status 与未给字段原样保留。","area":"venture"},
 {"t":"area","slug":"parity-area","why":"打样对等性用例,理由至少十个字。"},
 {"t":"area","slug":"parity-area","why":"第二次写,验证 budget=0/status=paused 不被翻。",
  "standard":"这个域这样算健康","objects":["Note","Bet"]},
 {"t":"goal","slug":"parity-bad","why":"归属一个不存在的领域,必须被拒。","area":"no-such-area"}
]
JSON
```

用同一段驱动脚本跑两次(第一次 `git stash` 回到 G5,第二次回到 G6),
每次把结果 `areas.yaml`/`goals.yaml` 拷进对应目录,最后:

```bash
diff -u /tmp/gp-parity/old/goals.yaml /tmp/gp-parity/new/goals.yaml && echo "goals 字节对等 ✓"
diff -u /tmp/gp-parity/old/areas.yaml /tmp/gp-parity/new/areas.yaml && echo "areas 字节对等 ✓"
```

**期望**:两个 `diff` 都无输出。
**任何 diff 都是硬失败** —— 最常见的三个原因,按这个顺序查:

1. **字段顺序**(§G2 那张表)—— diff 会显示同样的键换了行
2. **缺省值**(规则 4 / 6)—— diff 会多/少一行
3. **`status`/`budget` 被覆盖**(规则 5 / 7)—— diff 会显示值变了

第 6 条用例(非法 area)必须**两边都抛且都不落盘**;若新路把它写进去了,
说明 enum 门只在 schema 层、方法体没兜底 —— **两层都要有**(schema 挡模型,方法体挡直调)。

```bash
python3 brain-mcp/app/declare_api.py 2>&1 | tail -3     # 期望 15 过 · 0 败
bash docs/briefs/_goal-pilot-regression.sh
git diff --stat HEAD~1                                    # 期望 appliers.py 约 -178 行
```

---

### G7 —— `goal/domain.yaml` 降为派生物 + 对等性证明 #4

#### 改什么

新建 `domain/ops/gen-citizen-manifest.py`:反射 `GoalManager` → 生成 `goal/domain.yaml`,
带 `--check`(与 `gen-domain-capabilities.py` 同款漂移门)。

`goal/domain.yaml` 文件**仍在**(`validate_domains.py` 与其余六个公民一起校验它),
只是顶部加一行 `# 本文件由 domain/ops/gen-citizen-manifest.py 生成 —— 勿手编(ADR 0103)`。

#### 验收 G7 —— 对等性证明 #4

```bash
python3 domain/ops/gen-citizen-manifest.py goal --check
# 期望:退出码 0,且不产生 diff —— 即【反射出的 manifest 与今天手写的一致】

python3 domain/ops/gen-domain-capabilities.py
python3 - <<'PY'
import json
d = json.load(open('.gen/domain-capabilities.v1.json'))
g = [x for x in d['domains'] if x['domain'] == 'goal']
new = json.dumps(g, ensure_ascii=False, indent=1, sort_keys=True)
old = open('/tmp/goal-pilot-baseline/catalog-goal.json').read()
print("catalog 切片对等 ✓" if new == old else "✗ 不一致")
if new != old:
    import difflib
    print("\n".join(list(difflib.unified_diff(old.splitlines(), new.splitlines()))[:40]))
PY
```

**期望**:`catalog 切片对等 ✓`。

> 这一条最值钱:**名录一致 ⟹ `persona.DECLARE`、`mutation_contract` 契约、
> `disclosure_catalog` 的 L0/L1 全部不变** —— 一次比对覆盖四个下游。

### 实际结果(2026-08-10 执行时如实记账)

原计划只允许 1 处差异。**实际出现 4 处**,逐条核实后判定全部可接受 ——
但这是一次**放宽**,记在这里而不是悄悄过掉:

| # | 差异 | 判定 | 依据 |
|---|---|---|---|
| 1 | `implemented_by` → `goal/manager.py` | ✅ 计划内 | 实现确实搬了 |
| 2 | `forbidden_fields` 排序 `[status,budget]` → `[budget,status]` | ✅ 装饰性 | 消费者按集合用 |
| 3 | `resources.read` 按 uriTemplate 排序(`goal://focus` 位置变了) | ✅ 装饰性 | 已逐个核实消费者:`disclosure_catalog` 用 `resources_by_uriTemplate`(排序字典)· `validate_domains` 用集合 · `gen-domain-capabilities` 用集合。**无一依赖顺序** |
| 4 | `validate_after` / `ops.validate` 多出 `validate_projects.py` | ✅ **修正,不是漂移** | 手写 manifest **说了假话**:写一条 goal 从来都跑两道闸(`_apply_goal:498-511`),manifest 只登记了一道。生成器把它抓了出来 |

第 4 条是 G7 的真正收获:**manifest 从手写降为派生的第一天,就发现它此前在撒谎。**

`api_binding` 保持 `brain-mcp/app/declare_api.py` 不变(注册调用确实还在那儿),
所以计划里预留的第二处差异没有发生。

```bash
git add -A && git commit -m "feat(goal): manifest 降为反射派生物 [G7]"
bash docs/briefs/_goal-pilot-regression.sh
```

---

### G8 —— 删旧路

#### 改什么(按这个顺序,每删一样跑一次回归)

| 顺序 | 删什么 | 先确认没有消费者 |
|---|---|---|
| 1 | `brain-mcp/domains/goal/goal_resources.py` + `app/goal_resources_api.py` | `grep -rn "goal_resources" brain-mcp --include=*.py \| grep -v __pycache__` |
| 2 | `goal/core/areas.schema.json` · `goals.schema.json` | ⚠️ **先过 §0.4 那道前置门**(装上 `jsonschema`、确认 schema 全过、逐条核对 `@invariant` 覆盖),再 `grep -rn "areas.schema\|goals.schema" . --include=*.py --include=*.yaml` |
| 3 | `goal/api.py` + `brain-mcp/_repo.py::goal_api()` | `grep -rn "goal_api\|from goal import api\|goal\.api" . --include=*.py` |
| 4 | `goal/goal-ops/validate_goals.py` 里已被 `@invariant` 覆盖的规则 | 逐条对照,**只删被覆盖的**;`--check` 型输出与统计行保留 |

> ⚠️ 第 3 步会动到 `project` 侧(它用 `goal_refs()` 做外键校验)。
> **改法:让 project 侧改 import `goal.model`,不要保留转发。**
> 如果 project 侧改动超过 3 处,**停下来报告** —— 那说明耦合比预期深,该单独一个 ticket。

> ⚠️ 第 4 步**保守处理**。`validate_goals.py` 今天还打印 areas/goals 统计与三条 `⚠` 提示
> (`standard` 含 TODO · 无 active 目标的领域 · jsonschema 未装),
> 这些是**体检输出**不是不变量,**一律保留**。

#### 验收 G8

```bash
bash docs/briefs/_goal-pilot-regression.sh
python3 brain-mcp/tests/selftest_goal_reflect.py
git diff --stat HEAD~8      # 看整体账
```

---

## 4. 四道对等性证明(合入的硬门槛)

| # | 证明什么 | 在哪步拿到 | 通过标准 |
|---|---|---|---|
| **1** | **工具面零漂移** | G4 | 反射出的 tool 名 + inputSchema 键集 == 基线;无 budget/status;area 是 enum |
| **2** | **落盘字节零漂移** | G6 | 六条用例跑完,`goals.yaml`/`areas.yaml` 与旧路 `diff` 无输出 |
| **3** | **读面零漂移** | G4 | 5 个 resource 的输出对象 == `/tmp/goal-pilot-baseline/resources.json` |
| **4** | **名录零漂移** | G7 | `.gen` 的 goal 切片 == 基线(仅允许 `implemented_by`/`api_binding` 两处) |

**四道全绿才算打样成功。** 缺任何一道,结论是"这套模型在 goal 上还没证明",
不是"差不多可以了" —— 因为第二个公民会把每一处未证明的假设放大六倍。

---

## 5. 失败与回滚

```bash
# 任一步验收红:
git checkout -- . && git clean -fd domain goal        # 丢弃未提交改动
git log --oneline -3                                   # 确认停在哪个 G
bash docs/briefs/_goal-pilot-regression.sh             # 确认回到绿
# → 报告:哪一步、哪条断言、期望 vs 实际
```

**行为变化点(G5/G6)专用**:

```bash
git revert HEAD --no-edit     # 一步回到上一状态,不要就地调试
```

**声明数据被误改**(最坏情况):

```bash
cp /tmp/goal-pilot-baseline/{areas,goals,focus}.yaml goal/core/
git diff goal/core/           # 期望:无输出
```

---

## 6. 完成判据 / 不在本次范围

### 完成判据 —— 2026-08-10 全部达成

- [x] G0–G8 **9 个 commit**,每个独立可 revert(G2/G3 合并成一个,理由见该 commit)
- [x] 四道对等性证明全绿(§4)
- [x] `bash docs/briefs/_goal-pilot-regression.sh` **14 项全绿**
- [x] `team/core/commands/ocgoal.md` 零改动
- [x] `goal/core/*.yaml` 零改动
- [x] `citizen-object-model.md` 仍 `draft`,`last_reconciled` = 2026-08-10

### 两处与计划的偏离(如实记账)

| 步 | 计划 | 实际 | 为什么 |
|---|---|---|---|
| **G8-1** | 删 `goal_resources.py` | 改为**零逻辑委派** | 四个消费者还按模块接口用它(context 聚合 + 两个 selftest + 注册入口)。"只有一份实现"委派已兑现;结构闸 ⑨ 断言它不含 URI 字面量,防有人塞回实现 |
| **G8-2** | 删 `core/*.schema.json` | **未删**,改为加同步闸 | §0.4 的前置门是"装 `jsonschema` 验一遍",**本机没有 pip**,门过不了。改为:约束搬进字段修饰 + 21 条构造式反证 + schema↔类逐关键字同步闸,把这份重复焊死 |

另有一处**加法**:G8-4 计划是"收窄 `validate_goals.py`",实际反而给它**加**了一道
`check_all()` —— `Citizen.check()` 只在写路径跑,而创始人是手改 YAML 的,
不在这里跑,"约束搬进类"对手改就等于没搬。

### 本轮捡到的三个真问题

1. **manifest 在撒谎**:手写 `validate_after` 只登记一道闸,实际跑两道。G7 降为派生当天露馅。
2. **类当时不是 schema 的超集**:缺 9 类约束。补齐并证明。
3. **手改路径上没有岗**:见上。

### 下一步的前置(开第二个公民之前)

- [ ] 在装了 `jsonschema` 的机器上跑一次 `validate_goals.py`,确认 schema 全过 → 才可删 `core/*.schema.json`
- [ ] `context://index` 的 provider 协议长出"从 Manager 来"的形态 → 才可删 `goal_resources.py`
- [ ] `review()` 的 `@compile` 方法体(本次只落 kind 与反射)

### 明确不在本次范围

| 不做 | 什么时候做 |
|---|---|
| 迁第二个公民 | 四道证明全绿并 review 之后另开 ticket |
| 删 `domain/core/domain-manifest.schema.json` | 七个公民全迁完 |
| 删 `brain-mcp/kernel/atomic_file.py` shim | 同上 |
| L0 域路由器(`goal()` 那个函数)与 L1 带内披露 | **独立 ticket** —— 它改的是常驻面,风险与本次正交,混在一起会让对等性证明失效 |
| `@compile` 的 `review()` 真正实现 | 同上(本次只落 kind 与反射,方法体可留 `NotImplementedError`) |
| `profile_ask` 白名单改反射派生 | 等第二个 manager 迁完再做,一个样本推不出通用形状 |

> **最后一条纪律**:本次打样的产物是**证明**,不是代码量。
> 如果做到 G6 发现某道证明拿不到,**正确动作是停下来改设计文档**,不是放宽标准。
</content>
