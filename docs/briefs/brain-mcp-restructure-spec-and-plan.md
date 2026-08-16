# brain-mcp 重构 —— 执行计划

> 机制 [`docs/design/2-interfaces/interfaces.md`](../design/brain-mcp-architecture.md)
> 前置 [`storage-plane.md`](../design/storage-plane.md) · [`memory-plane.md`](../design/memory-plane.md)
>
> **本文写给执行者(可能是能力较弱的 agent)。** 每一步都是可直接粘贴的命令 +
> 期望输出 + 失败怎么办。**不需要你做任何架构判断** —— 判断已经全部做完并写进了
> §4 的映射表。遇到表里没有的情况,**停下来报告**,不要自己决定。

---

## 0. 读之前必须知道的五条(违反其中任何一条都会造成难查的破坏)

### 0.1 ★ 本重构的核心安全性:`_paths.py` 让"移动文件"不破坏任何 import

`brain-mcp/_paths.py` **自动遍历**全部子目录并加进 `sys.path`。所以:

```
import work_api          ← 不管 work_api.py 在哪个子目录,都能解析到
```

**推论:`git mv` 一个 `.py` 文件到另一个子目录,零 import 需要改。**
这是 W1–W3 能安全执行的全部依据。

> ⚠️ **这条性质是 2026-08-08 才成立的,并且已实证过。**
> 在那之前 `_paths.py` 是一份**手写的目录清单**(`"gate", "intent/serve", "native/kanban", …`)
> —— 那时候移动目录**会**破坏 import,除非有人记得同步改清单。
> 改成自动遍历那一版已经落地并跑过全量(48 过 / 8 败,与基线逐条一致),
> 且用一次真实的 `git mv`(`workitem_store.py` → `domains/work/`)实证过导入不断。
>
> **执行前先确认这一点**:
> ```bash
> grep -c "_subdirs" brain-mcp/_paths.py
> ```
> 期望 **≥ 2**。若为 0,说明你的仓库还是硬编码清单那一版 → **停下来报告**,
> 不要开始移动(那会造成大面积 `ModuleNotFoundError`)。

### 0.2 ⛔ 绝对禁止:改文件名

改名会破坏 `import <模块名>`,而**失败点可能在很远的地方、且只在运行时出现**。

```
✅ git mv brain-mcp/gate/egress.py brain-mcp/kernel/boundary/egress.py     ← 允许
⛔ git mv brain-mcp/gate/egress.py brain-mcp/kernel/boundary/out.py        ← 禁止
```

**W1–W3 只允许 `git mv`,不允许 `mv`+改名、不允许编辑文件内容。**

### 0.3 ⛔ 绝对禁止:一次移动多个阶段的文件

每个阶段结束都要跑验收并提交。**不要为了省事把 W1 和 W2 合并。**
合并之后如果验收红了,你分不出是哪一批引起的。

### 0.4 目录必须有 `__init__.py` 吗?

**不需要。** `_paths.py` 用的是 `sys.path` 扁平导入,不是包导入。
**不要新建 `__init__.py`** —— 除非该目录今天已经有一个(见 §4 备注)。

### 0.5 每一步失败时的统一动作

```bash
git status                      # 看改了什么
git checkout -- .               # 丢弃未提交的改动,回到上一个绿点
```

然后**停下来报告**,附上:失败的命令 + 退出码 + 输出的最后 20 行。
**不要尝试"修一下再继续"** —— 结构性移动的错误累积起来极难回溯。

---

## 1. 环境准备

### 1.1 确认你在正确的位置和分支

```bash
cd /path/to/one-creator
git status -sb
```

**期望**:输出第一行是 `## master...origin/master` 或类似,且**没有未提交的改动**
(除了可能的 `?? .claude/`)。

**如果有未提交改动** → 停下来报告。不要 stash、不要 commit。

### 1.2 建工作分支

```bash
git checkout -b refactor/brain-mcp-domains
git log --oneline -1
```

记下这个 sha,叫它 `BASE_SHA`。每次失败都可以 `git reset --hard <BASE_SHA>` 回到起点。

### 1.3 ★ 建立基线(这一步不能跳)

```bash
cd brain-mcp
for t in tests/selftest_*.py; do
  python3 "$t" >/dev/null 2>&1 && echo "PASS $(basename $t)" || echo "FAIL $(basename $t)"
done | sort > /tmp/baseline.txt
cd ..
grep -c "^PASS" /tmp/baseline.txt
grep "^FAIL" /tmp/baseline.txt
```

**期望**:打印出 PASS 的数量,以及 FAIL 的清单。

⚠️ **有 FAIL 是正常的** —— 某些 selftest 需要 vendor(`hermes_cli`)或特定环境。
**基线的作用是对照**:后面每一步都要求 `FAIL` 清单**与基线完全相同**,
不多一条。**不要试图去修基线里已有的 FAIL** —— 那不是本次任务。

把 `/tmp/baseline.txt` 保存好,后面每一步都要跟它 diff。

### 1.4 定义验收命令(后面每一步都跑它)

把下面这段存成 `/tmp/verify.sh`:

```bash
#!/usr/bin/env bash
# brain-mcp 重构验收:与基线逐条对照
cd "$(git rev-parse --show-toplevel)/brain-mcp" || exit 2
for t in tests/selftest_*.py; do
  python3 "$t" >/dev/null 2>&1 && echo "PASS $(basename $t)" || echo "FAIL $(basename $t)"
done | sort > /tmp/current.txt
if diff -q /tmp/baseline.txt /tmp/current.txt >/dev/null; then
  echo "✅ 与基线完全一致($(grep -c '^PASS' /tmp/current.txt) 过)"
  exit 0
else
  echo "❌ 与基线不一致:"
  diff /tmp/baseline.txt /tmp/current.txt
  exit 1
fi
```

```bash
chmod +x /tmp/verify.sh && /tmp/verify.sh
```

**期望**:`✅ 与基线完全一致`。如果这时候就不一致,说明环境不稳定 → 停下来报告。

---

## 2. 阶段总览

| 阶段 | 做什么 | 有代码改动吗 | 风险 |
|---|---|---|---|
| **W1** | 建 `domains/`,把 14 个域的文件 `git mv` 进去 | ❌ 纯移动 | 低 |
| **W2** | 建 `kernel/` `app/` `offline/`,`git mv` | ❌ 纯移动 | 低 |
| **W3** | 删空目录(`_paths.py` **不用改**) | ❌ | 低 |
| **W4** | 加 4 条结构不变量 selftest(**带已知违规清单,先绿**) | ✅ 纯新增 | 低 |
| **W5** | 抽 `usecases/`(**有真代码改动**) | ✅ 真重构 | **高** |
| **W6** | kernel 端口注入(消除反向依赖) | ✅ 真重构 | **高** |
| **W7** | 文档回写 | ❌ | 低 |

**W1–W4 可以连续做完。W5/W6 每个用例单独一个 commit,做完一个验收一个。**

---

## 3. W1 · 建 `domains/`

### 3.1 建目录

```bash
cd "$(git rev-parse --show-toplevel)"
mkdir -p brain-mcp/domains/{goal,project,team,infra,work,context,execution,schedule,agent,memory,record,notebook,usage,identity}
ls brain-mcp/domains/
```

**期望**:列出 14 个目录名。

### 3.2 执行移动

**逐条执行 §4 的映射表里 `domains/` 那一段。** 每条形如:

```bash
git mv brain-mcp/<旧路径> brain-mcp/<新路径>
```

⚠️ **一条一条执行,不要写循环。** 如果某条报 `fatal: bad source`,说明那个文件
在你的仓库里不存在(可能版本不同)→ **跳过它并记下来**,最后一起报告。

### 3.3 验收

```bash
/tmp/verify.sh
```

**期望**:`✅ 与基线完全一致`。

**如果不一致**:
- 看 diff 里哪个 selftest 新红了
- 单独跑它看报错:`cd brain-mcp && python3 tests/<那个>.py`
- 如果是 `ModuleNotFoundError`:先按 §0.1 确认 `_paths.py` 是自动遍历那一版;
  确认了还报,说明**文件名撞了**(两个同名 `.py`)→ **停下来报告**,附上重名的两个路径
- **不要自己改 import 去"修"它**

### 3.4 提交

```bash
git add -A
git commit -m "refactor(brain-mcp): W1 —— 建 domains/,14 个域纯 git mv

零改名、零 import 改动。依据 _paths.py 的扁平导入:移动文件不破坏任何 import。
验收与基线逐条一致。"
```

---

## 4. ★ 完整文件映射表(执行者只需照做,不需判断)

> **说明**:左边是今天的路径,右边是目标路径。**全部相对 `brain-mcp/`。**
> 表里没有的文件 = 这一轮不动它。

### 4.1 → `domains/`

| 从 | 到 | 备注 |
|---|---|---|
| `registry/project.py` | `domains/project/project.py` | |
| `registry/projects_registry.py` | `domains/project/projects_registry.py` | |
| `registry/projects_sync.py` | `domains/project/projects_sync.py` | |
| `registry/reachability.py` | `domains/project/reachability.py` | |
| `intent/serve/team_read.py` | `domains/team/team_read.py` | |
| `native/team/team_tools.py` | `domains/team/team_tools.py` | |
| `native/team/routing.py` | `domains/team/routing.py` | |
| `intent/control/team_draft_api.py` | `domains/team/team_draft_api.py` | |
| `bridge/sourcing/team_drafts.py` | `domains/team/team_drafts.py` | 请求路径上,不是 offline |
| `intent/cockpit/squad_api.py` | `domains/team/squad_api.py` | squad 是 team 的运行态 |
| `intent/consult/profile_ask.py` | `domains/team/profile_ask.py` | |
| `native/resources/resource_tools.py` | `domains/team/resource_tools.py` | |
| `native/workitem/workitem_store.py` | `domains/work/workitem_store.py` | |
| `native/workitem/workitem_service.py` | `domains/work/workitem_service.py` | W5 会从它抽用例 |
| `native/workitem/workitem_boards.py` | `domains/work/workitem_boards.py` | |
| `native/workitem/workitem_errors.py` | `domains/work/workitem_errors.py` | |
| `intent/control/workitem_api.py` | `domains/work/workitem_api.py` | |
| `intent/control/workitem_dispatch.py` | `domains/work/workitem_dispatch.py` | |
| `intent/control/work_api.py` | `domains/work/work_api.py` | |
| `intent/control/work_lease.py` | `domains/work/work_lease.py` | |
| `native/context/context_reader.py` | `domains/context/context_reader.py` | |
| `native/context/context_resources.py` | `domains/context/context_resources.py` | |
| `intent/serve/context_read.py` | `domains/context/context_read.py` | |
| `intent/serve/context_resources_api.py` | `domains/context/context_resources_api.py` | |
| `native/kanban/kanban_tools.py` | `domains/execution/kanban_tools.py` | |
| `native/kanban/pending.py` | `domains/execution/pending.py` | |
| `native/kanban/plan_tools.py` | `domains/execution/plan_tools.py` | ⚠️ 第二道 `hermes_cli` 门,W6 处理 |
| `native/hermes_native.py` | `domains/execution/hermes_native.py` | ⚠️ 被多个域用,W6 可能再动 |
| `intent/cockpit/cockpit_api.py` | `domains/execution/cockpit_api.py` | 里面全是 `kanban_*` 原语 |
| `native/store/kanban_export.py` | `domains/execution/kanban_export.py` | |
| `native/cron/cron_tools.py` | `domains/schedule/cron_tools.py` | |
| `native/cron/cron_runner.py` | `domains/schedule/cron_runner.py` | |
| `native/cron/cron_errors.py` | `domains/schedule/cron_errors.py` | |
| `intent/cockpit/cron_api.py` | `domains/schedule/cron_api.py` | |
| `native/gateway/gateway_client.py` | `domains/agent/gateway_client.py` | |
| `native/gateway/gateway_events.py` | `domains/agent/gateway_events.py` | |
| `native/gateway/gateway_errors.py` | `domains/agent/gateway_errors.py` | |
| `intent/cockpit/agent_api.py` | `domains/agent/agent_api.py` | |
| `native/memory/memory_space.py` | `domains/memory/memory_space.py` | |
| `native/memory/memory_center.py` | `domains/memory/memory_center.py` | |
| `native/memory/bm_engine.py` | `domains/memory/bm_engine.py` | |
| `native/memory/memory_tools.py` | `domains/memory/memory_tools.py` | 旧的项目记忆面 |
| `intent/serve/memory_api.py` | `domains/memory/memory_api.py` | |
| `intent/control/learn_api.py` | `domains/memory/learn_api.py` | |
| `bridge/sourcing/reflux.py` | `domains/memory/reflux.py` | 请求路径上,不是 offline |
| `native/records/records_tools.py` | `domains/record/records_tools.py` | |
| `native/records/run_outcomes.py` | `domains/record/run_outcomes.py` | |
| `intent/cockpit/records_api.py` | `domains/record/records_api.py` | |
| `registry/records_sweep.py` | `domains/record/records_sweep.py` | |
| `native/notebook/notebook_tools.py` | `domains/notebook/notebook_tools.py` | |
| `intent/serve/notebook_api.py` | `domains/notebook/notebook_api.py` | |
| `tenancy/users_store.py` | `domains/identity/users_store.py` | |
| `tenancy/ownership.py` | `domains/identity/ownership.py` | |
| `tenancy/password.py` | `domains/identity/password.py` | |
| `native/sessions/session_tools.py` | `domains/identity/session_tools.py` | |
| `intent/cockpit/users_api.py` | `domains/identity/users_api.py` | |
| `intent/cockpit/hands_api.py` | `domains/identity/hands_api.py` | |
| `intent/serve/recall_api.py` | `domains/memory/recall_api.py` | ⚠️ 它跨 memory/notebook/execution,W5 前先放 memory |

**`domains/goal/`、`domains/infra/`、`domains/usage/` 这一轮是空的** ——
它们的读面今天在 `projection/adapters/` 里(`projects.py` 含 goal、`infra.py`、`usage.py`),
而 `adapters/` 整体归 `app/`(见 4.3)。**空目录不要删**,W5 会往里放 view。

⚠️ **git 不跟踪空目录。** 为了让空目录进 commit,在每个空目录里放一个 `.gitkeep`:

```bash
for d in goal infra usage; do touch brain-mcp/domains/$d/.gitkeep; done
```

### 4.2 → `kernel/`(W2 执行)

| 从 | 到 |
|---|---|
| `gate/admission.py` | `kernel/boundary/admission.py` |
| `gate/audit.py` | `kernel/boundary/audit.py` |
| `gate/egress.py` | `kernel/boundary/egress.py` |
| `gate/ingress.py` | `kernel/boundary/ingress.py` |
| `gate/persona.py` | `kernel/boundary/persona.py` |
| `gate/principal_ctx.py` | `kernel/boundary/principal_ctx.py` |
| `gate/surface.py` | `kernel/boundary/surface.py` |
| `gate/tool_audit.py` | `kernel/boundary/tool_audit.py` |
| `gate/viewer.py` | `kernel/boundary/viewer.py` |
| `intent/control/scope.py` | `kernel/boundary/scope.py` |
| `tenancy/home.py` | `kernel/home.py` |
| `tenancy/oc_filelock.py` | `kernel/oc_filelock.py` |
| `native/store/oc_store.py` | `kernel/oc_store.py` |
| `native/store/atomic_file.py` | `kernel/atomic_file.py` |
| `native/store/oc_export.py` | `kernel/oc_export.py` |

### 4.3 → `app/`(W2 执行)

| 从 | 到 |
|---|---|
| `projection/snapshot.py` | `app/snapshot.py` |
| `projection/adapters/*.py` | `app/adapters/*.py`(**整个目录一起搬**,含 `__init__.py`) |
| `projection/semantic/` | `app/semantic/`(**整个目录一起搬**) |
| `projection/fixtures/` | `app/fixtures/`(**整个目录一起搬**) |
| `serve/cockpit_routes.py` | `app/http/cockpit_routes.py` |
| `serve/admission_routes.py` | `app/http/admission_routes.py` |
| `serve/bundle_routes.py` | `app/http/bundle_routes.py` |
| `intent/control/declare_api.py` | `app/declare_api.py`(W5 会变成 `usecases/declare.py`) |
| `intent/control/appliers.py` | `app/appliers.py`(同上) |
| `intent/control/dispatch.py` | `app/dispatch.py`(同上) |

**`server.py` 留在 `brain-mcp/` 根,不动。**

⚠️ 目录整体搬用:

```bash
git mv brain-mcp/projection/adapters brain-mcp/app/adapters
```

### 4.4 → `offline/`(W2 执行)

| 从 | 到 |
|---|---|
| `bridge/dispatch/` | `offline/dispatch/`(整个目录) |
| `bridge/housekeeping/` | `offline/housekeeping/`(整个目录) |
| `bridge/sourcing/learn-skill.py` | `offline/sourcing/learn-skill.py` |
| `bridge/sourcing/oc-reflux-reflect.py` | `offline/sourcing/oc-reflux-reflect.py` |
| `bridge/sourcing/promote-learned.py` | `offline/sourcing/promote-learned.py` |
| `bridge/sourcing/reverse-import.py` | `offline/sourcing/reverse-import.py` |
| `tenancy/backfill_owner.py` | `offline/backfill_owner.py` |
| `tenancy/migrate_home.py` | `offline/migrate_home.py` |

---

## 5. W2 · 建 `kernel/` `app/` `offline/`

```bash
cd "$(git rev-parse --show-toplevel)"
mkdir -p brain-mcp/kernel/boundary brain-mcp/app/http brain-mcp/offline/sourcing
```

然后**逐条**执行 §4.2 / §4.3 / §4.4 的移动。

```bash
/tmp/verify.sh
```

**期望**:`✅ 与基线完全一致`。

```bash
git add -A
git commit -m "refactor(brain-mcp): W2 —— 建 kernel/ app/ offline/,纯 git mv

kernel = 横切基座;app = 组装与聚合(零业务);offline = 非请求路径进程。
仍然零改名、零 import 改动。"
```

---

## 6. W3 · 清理空目录 + 更新引导注释

### 6.1 确认旧目录已空

```bash
cd "$(git rev-parse --show-toplevel)/brain-mcp"
for d in gate registry native intent projection serve bridge tenancy; do
  n=$(find $d -type f -not -name "*.pyc" 2>/dev/null | wc -l)
  echo "$d: $n 个残留文件"
done
```

**期望**:全部是 `0`。

**如果某个不是 0** → 列出那些文件并**停下来报告**(说明 §4 的表漏了它们)。

### 6.2 删空目录

```bash
find gate registry native intent projection serve bridge tenancy -type d -empty -delete 2>/dev/null
rmdir gate registry native intent projection serve bridge tenancy 2>/dev/null
ls
```

**期望**:`ls` 里不再有这八个目录。

### 6.3 `_paths.py` 不需要改

它已经是自动遍历(见 §0.1),**目录改名/新增/删除都不需要动它**。

```bash
grep -n "gate\|native\|intent" brain-mcp/_paths.py
```

**期望**:无输出,或只在文档字符串里出现。
**若代码里出现这些名字** → 停下来报告(说明版本不对,见 §0.1)。

```bash
/tmp/verify.sh
git add -A && git commit -m "refactor(brain-mcp): W3 —— 删空目录 + 引导注释更新"
```

---

## 7. W4 · 四条结构不变量(带已知违规清单,先绿)

新建 `brain-mcp/tests/selftest_architecture.py`。

**关键做法**:这四条断言**现在一定有违规**(W5/W6 才修)。所以用
**已知违规清单**(`KNOWN_VIOLATIONS`)让它先绿 —— 与本仓 `selftest_orphan_fields.py`
的 `KNOWN_ORPHANS` 同款。**这样债务可枚举、且新增违规当场红。**

文件内容:

```python
"""brain-mcp · 四条结构不变量(docs/design/2-interfaces/interfaces.md §8)。

★ 用 KNOWN_VIOLATIONS 让它先绿:这四条现在一定有违规(W5/W6 才修)。
  已知的列出来 = 债务可枚举;**新增的当场红**。
  修掉一条就从清单里删一条 —— 清单空了,这个闸就变成纯粹的防线。
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
BRAIN = os.path.dirname(HERE)
_ok = []


def check(desc, cond, got=None):
    _ok.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + desc + ("" if cond or got is None else f" — {got!r}"))


def py_files(*parts):
    root = os.path.join(BRAIN, *parts)
    out = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d != "__pycache__"]
        out += [os.path.join(dirpath, f) for f in filenames if f.endswith(".py")]
    return out


def imported_names(path):
    src = open(path, encoding="utf-8", errors="replace").read()
    return set(re.findall(r"^\s*(?:import|from)\s+([a-zA-Z_][\w.]*)", src, re.M))


def module_index(*parts):
    """目录下的模块名 → 它属于哪个子目录。"""
    out = {}
    root = os.path.join(BRAIN, *parts)
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d != "__pycache__"]
        owner = os.path.relpath(dirpath, root).split(os.sep)[0]
        for f in filenames:
            if f.endswith(".py"):
                out[f[:-3]] = owner
    return out


# ── 已知违规:每条写明它归哪个阶段修 ──────────────────────────────────────
KNOWN_VIOLATIONS = {
    # 不变量 1:kernel 反向依赖域。W6 用端口注入修。
    "kernel:scope->workitem_dispatch": "W6 端口注入(board_owner resolver)",
    "kernel:scope->viewer": "viewer 本身在 kernel,这条其实合法 —— 若报出来说明扫描逻辑要收窄",
    "kernel:surface->users_store": "W6 端口注入(cockpit_principals)",
    # 不变量 2:域间互相 import。W5 抽用例时修。
    "domains:work->execution": "W5 抽 open_work/accept_work 用例后消失",
    "domains:work->project": "W5 同上",
    "domains:memory->team": "W5 抽 deposit_learning 用例后消失",
}

domain_of = module_index("domains")
domains = sorted(set(domain_of.values()))
check("扫到了域(domains/ 建起来了)", len(domains) >= 10, domains)

# ── 不变量 1:kernel 不 import domains / usecases ────────────────────────
kernel_mods = set(module_index("kernel"))
violations_1 = []
for path in py_files("kernel"):
    for name in imported_names(path):
        head = name.split(".")[0]
        if head in domain_of and head not in kernel_mods:
            key = "kernel:%s->%s" % (os.path.basename(path)[:-3], head)
            if key not in KNOWN_VIOLATIONS:
                violations_1.append(key)
check("★ 不变量 1:kernel 不反向依赖 domains(新增的当场红)", not violations_1, violations_1)

# ── 不变量 2:domains/A 不 import domains/B ──────────────────────────────
violations_2 = []
for path in py_files("domains"):
    mine = os.path.relpath(path, os.path.join(BRAIN, "domains")).split(os.sep)[0]
    for name in imported_names(path):
        head = name.split(".")[0]
        other = domain_of.get(head)
        if other and other != mine:
            key = "domains:%s->%s" % (mine, other)
            if key not in KNOWN_VIOLATIONS:
                violations_2.append(key)
check("★ 不变量 2:域之间不互相 import(跨域只经 ref)",
      not sorted(set(violations_2)), sorted(set(violations_2)))

# ── 不变量 3:每个域要么有 _store 要么有 _adapter ────────────────────────
# ⚠️ 存量文件不改名(见设计章 §3 命名纪律),所以这条按**语义**判:
#    域内是否出现「持久化写」或「外部 authority 调用」的痕迹。
STORE_HINT = re.compile(r"oc_store|connect_closing|INSERT INTO|atomic_file|memory_space")
ADAPTER_HINT = re.compile(r"hermes_native|hermes_cli|subprocess\.run|_repo\.\w+_api|requests\.|httpx")
EMPTY_OK = {"goal", "infra", "usage"}          # W5 才往里放 view
missing = []
for d in domains:
    if d in EMPTY_OK:
        continue
    blob = "".join(open(p, encoding="utf-8", errors="replace").read()
                   for p in py_files("domains", d))
    if not (STORE_HINT.search(blob) or ADAPTER_HINT.search(blob)):
        missing.append(d)
check("★ 不变量 3:每个域要么持真相要么适配外部(两者皆无 = 它不是域)",
      not missing, missing)

# ── 不变量 4:碰 ≥2 个域的写动作要有用例文件 ────────────────────────────
usecase_dir = os.path.join(BRAIN, "usecases")
if os.path.isdir(usecase_dir):
    have = {f[:-3] for f in os.listdir(usecase_dir) if f.endswith(".py")}
    expected = {"open_work", "plan_work", "accept_work", "abandon_work", "pull_next",
                "report_work", "respond_pending", "deposit_learning", "harvest_work",
                "declare", "onboard_user"}
    check("★ 不变量 4:11 个用例都有文件", not (expected - have), sorted(expected - have))
else:
    print("SKIP 不变量 4:usecases/ 尚未建立(W5)")

# ── 债务可见 ────────────────────────────────────────────────────────────
print("\n已知违规(%d 条,各归其阶段修):" % len(KNOWN_VIOLATIONS))
for key, why in sorted(KNOWN_VIOLATIONS.items()):
    print("  · %s —— %s" % (key, why))

print(f"\narchitecture selftest: {sum(_ok)} 过 · {len(_ok) - sum(_ok)} 败")
sys.exit(0 if all(_ok) else 1)
```

### 7.1 跑它 —— **第一次一定会失败,这是预期的**

```bash
cd brain-mcp && python3 tests/selftest_architecture.py
```

**它会打印出真实的违规清单。** 你要做的是:

1. 把打印出来的每一条 **复制进 `KNOWN_VIOLATIONS`**,并给每条写一句"归哪个阶段修"
   (照抄模板里的写法即可:W5 抽用例 / W6 端口注入)
2. 重新跑,直到 **全绿**

⚠️ **不要为了让它绿而删断言、放宽正则。** 唯一允许的做法是往 `KNOWN_VIOLATIONS` 加条目。

### 7.2 把新测试加进基线

```bash
cd brain-mcp && python3 tests/selftest_architecture.py >/dev/null 2>&1 \
  && echo "PASS selftest_architecture.py" >> /tmp/baseline.txt
sort -o /tmp/baseline.txt /tmp/baseline.txt
/tmp/verify.sh
```

```bash
git add -A && git commit -m "test(brain-mcp): W4 —— 四条结构不变量 + 已知违规清单

现在一定有违规(W5/W6 才修),故用 KNOWN_VIOLATIONS 让它先绿:
债务可枚举,而**新增违规当场红**。修一条删一条,清单空了它就成纯防线。"
```

---

## 8. W5 · 抽 `usecases/`(有真代码改动,**每个用例单独一个 commit**)

### 8.1 通用配方(每个用例都照这个做)

```bash
mkdir -p brain-mcp/usecases
```

**对每一个用例,严格按四步:**

**第一步 · 找到那段代码。** §8.2 的表给了函数名与所在文件。

**第二步 · 整段搬进 `brain-mcp/usecases/<用例名>.py`。**
- 函数体**一个字不改**
- 需要的 import 一起带过去

**第三步 · 在原位置留一个转发壳:**

```python
def create_with_root(self, *args, **kwargs):
    """→ usecases/open_work.py。**保留转发壳是刻意的**:
    它的签名是既有调用方的契约,一次性改签名会把这次重构混进一堆无关改动里。
    调用方迁完后再删它。"""
    import open_work
    return open_work.run(self, *args, **kwargs)
```

**第四步 · 验收 + 提交。**

```bash
/tmp/verify.sh && git add -A && git commit -m "refactor(brain-mcp): W5 —— 抽出 <用例名> 用例"
```

⚠️ **一次只做一个用例。** 做完一个跑一次 `/tmp/verify.sh`,绿了再做下一个。
**任何一个用例做完不绿 → `git checkout -- .` 回退那一个,报告,不要继续。**

### 8.2 用例与源位置对照

| 用例文件 | 从哪抽 | 函数 | 难度 |
|---|---|---|---|
| `open_work.py` | `domains/work/workitem_service.py` | `create_with_root` | 中 |
| `accept_work.py` | `domains/work/workitem_service.py` | `accept` | 中 |
| `abandon_work.py` | `domains/work/workitem_service.py` | `abandon_plan` · `cancel` | 中 |
| `plan_work.py` | `app/dispatch.py` | `team_commit` 的实现体 | 中 |
| `pull_next.py` | `domains/work/work_api.py` | `work_next` 的实现体 | **高**(涉租约) |
| `report_work.py` | `domains/work/work_api.py` | `work_report` · `work_signal` | 中 |
| `respond_pending.py` | `domains/work/work_api.py` | `work_respond` | 中 |
| `deposit_learning.py` | `domains/memory/learn_api.py` | `learn_deposit` 的实现体 | 低 |
| `harvest_work.py` | `domains/work/workitem_service.py` | `harvest_summary` | 低 |
| `declare.py` | `app/declare_api.py` | 四个 `*_upsert` | 低 |
| `onboard_user.py` | `domains/identity/users_api.py` | `user_invite` · `user_activate` | 低 |

**建议顺序**(从低难度开始,先建立信心):
`declare` → `deposit_learning` → `harvest_work` → `onboard_user` →
`open_work` → `accept_work` → `abandon_work` → `plan_work` →
`report_work` → `respond_pending` → `pull_next`

### 8.3 每抽完一个,更新 `KNOWN_VIOLATIONS`

抽完用例后,对应的域间 import 应该消失了。**把那一条从 `KNOWN_VIOLATIONS` 里删掉**,
重跑 `selftest_architecture.py`:

- 全绿 → 好,继续
- 变红 → 说明那条违规还在(转发壳里可能还留着 import)→ 把条目加回去,记下来,继续下一个用例

---

## 9. W6 · kernel 端口注入(消除反向依赖)

**这一步风险最高,单独做,不要和 W5 混。**

### 9.1 建 `app/wiring.py`

```python
"""Composition Root —— **唯一**知道"谁实现谁"的地方。

kernel 声明它需要什么(端口),域提供实现,这里在装配期接上。
这样 kernel 零 domain import,而规则只有一处实现。
"""


def wire():
    import scope
    import workitem_dispatch
    import projects_registry
    scope.register("board_owner", workitem_dispatch.can_see)
    scope.register("project_members", projects_registry.members_of)
```

### 9.2 改 `kernel/boundary/scope.py`

把它里面**直接 import 域模块**的地方,改成从 `_RESOLVERS` 取:

```python
_RESOLVERS = {}


def register(kind, fn):
    _RESOLVERS[kind] = fn


def _resolver(kind):
    fn = _RESOLVERS.get(kind)
    if fn is None:
        # ⚠️ 未注入 = **装配故障**,不是"判不出"。响亮抛,不静默放行。
        raise RuntimeError("scope resolver %r 未注入 —— 检查 app/wiring.py" % kind)
    return fn
```

### 9.3 在 `server.py` 里调 `wire()`

在所有 `register()` 之前调用一次。

### 9.4 验收

```bash
/tmp/verify.sh
```

然后从 `KNOWN_VIOLATIONS` 删掉 `kernel:*` 那几条,重跑 `selftest_architecture.py`,
应当全绿。

```bash
git add -A && git commit -m "refactor(brain-mcp): W6 —— kernel 端口注入,消除反向依赖"
```

---

## 10. W7 · 文档回写

| 文档 | 动作 |
|---|---|
| `docs/design/2-interfaces/interfaces.md` | `status: draft` → `current`;刷 `last_reconciled` |
| `docs/design/brain-mcp-layout.md` | **删除**(它讲的是改造前的八桶;历史在 git) |
| `docs/design/2-interfaces/interfaces.md` | 路径引用更新 |
| `docs/design/5-storage/storage.md` · `memory-plane.md` | 路径引用更新 |
| `brain-mcp/README.md` | 目录说明重写 |
| 新 ADR | 记这次结构决策 |

```bash
python3 docs/adr/scripts/gen-design-index.py docs/design
python3 docs/adr/scripts/validate-adr.py
```

---

## 11. ⛔ 禁止清单(汇总)

| # | 禁止 | 为什么 |
|---|---|---|
| 1 | **改文件名** | 破坏 `import <模块名>`,失败点很远且只在运行时 |
| 2 | **编辑文件内容**(W1–W3) | 那三步是纯移动,任何编辑都会污染回溯 |
| 3 | **合并阶段** | 红了分不出是哪一批引起的 |
| 4 | **为了让测试绿而删断言 / 放宽正则** | 唯一允许的是往 `KNOWN_VIOLATIONS` 加条目 |
| 5 | **修基线里已有的 FAIL** | 那不是本次任务,会把无关改动混进来 |
| 6 | **新建 `__init__.py`** | 本模块用 `sys.path` 扁平导入,不是包导入 |
| 7 | **一次抽多个用例** | W5 是唯一有真代码改动的阶段,必须逐个验收 |
| 8 | **失败后"修一下再继续"** | 回退到上一个绿点,报告,等指示 |

---

## 12. 每个阶段的回滚

```bash
git log --oneline                      # 找到上一个绿点的 sha
git reset --hard <上一个绿点的 sha>
/tmp/verify.sh                         # 应当回到 ✅
```

**W1–W4 全部是可以整体丢弃重来的**(纯移动 + 纯新增)。
W5/W6 每个 commit 独立,可以只回退一个。

---

## 13. 完成的标志

```bash
/tmp/verify.sh                                     # ✅ 与基线一致
cd brain-mcp && python3 tests/selftest_architecture.py   # 全绿且 KNOWN_VIOLATIONS 为空
ls brain-mcp/                                      # 只剩 domains app kernel usecases offline tests + 三个根文件
```

**`KNOWN_VIOLATIONS` 清空 = 四条结构不变量真正生效。** 在那之前,它们是账本;之后,它们是防线。
