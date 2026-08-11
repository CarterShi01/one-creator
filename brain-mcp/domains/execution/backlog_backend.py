"""backlog_backend — 卡语义的后端(S4,2026-08-11)。Backlog.md 是 markdown 承载层。

## 读写分工(S0 实测定的,别掉个儿)

    读  →  **直接解析 markdown**      17ms/1000 卡,零常驻进程
    写  →  backlog CLI(BACKLOG_CWD)   ~200ms/次,只在真写时付

判据是**项目数**:未来 50 个项目并行,座舱每次刷新要扫全部。实测扫 50 项目——
经 CLI 每项目起一次进程 **10.8s**,直接解析 **17ms**,差 635 倍。而那 200ms 的大头是
97MB Bun 静态二进制的**进程启动**,不是它干的活 —— 所以"CLI 慢"不是"换常驻进程"的理由,
是"别把读放进进程"的理由。

**不接它的 MCP**:它支持多项目(README:268「A single user-scope server covers every repo」),
但那是**跟随当前活跃 workspace**、一次一个 —— 为编辑器场景优化。OC 要的是并发扫全部,
用 re-resolve 去做等于每扫一个项目重建一次 ContentStore,比起进程还慢。

**写仍然复用它全部**:ID 分配、依赖校验、状态机、lifecycle 文件移动、`.locks`。一行不重写。

## 两条护栏(缺一不可)

### ① 直接读可能撞上半截文件

上游写卡是 `Bun.write(filepath, content)`(`file-system/operations.ts:745`)——
**就地写,不是 tmp+rename**。上游自己知道,`utils/task-watcher.ts:91` 的应对是重试 + settle 延迟。

我们这边靠**单写者**关掉:Brain 是唯一写者,它知道自己何时在写哪张卡。
`_WRITE_LOCK` 把本进程内的读写串行化;跨进程还有 Backlog 自己的 `.locks/` 兜一层。

⚠️ **一旦允许手绕过 Brain 直接写卡,这个风险立刻回来。** 法则 1 不是洁癖。

### ② 解析契约归我们了

走 `--json` 时 frontmatter 变形由上游吸收;直接读 = **我们自己拥有解析器**,
上游改字段形状我们会**静默读错**。

所以:**只解析 `STABLE_FIELDS`**(七个),再加一个 `reconcile()` ——
同一个项目,直接解析 vs `--json`,比对结果。**不是每次调用付,是每次升级付。**

## 不做的事

- 不 fork Backlog.md(glue-only;要什么上游提 issue/PR)
- 不把 `.locks/` 当定序点 —— 它挡"同时写坏一个文件",挡不住"两只手都以为领到了同一张卡"。
  定序永远是 `oc.db` 的 `BEGIN IMMEDIATE`(`work_lease.acquire`/`verify`)
- 不在卡里存 Hand / Engine / 机器(ADR 0098「位置是常量」,那些进 `oc.db`)
"""
import json
import os
import re
import shutil
import subprocess
import sys
import threading

_HERE = os.path.dirname(os.path.abspath(__file__))
_BRAIN = _HERE
while _BRAIN != os.path.dirname(_BRAIN) and not os.path.isfile(os.path.join(_BRAIN, "_paths.py")):
    _BRAIN = os.path.dirname(_BRAIN)
if _BRAIN not in sys.path:
    sys.path.insert(0, _BRAIN)
import _paths  # noqa: F401,E402

# 只解析这几个 —— 见模块 docstring 护栏 ②。多解析一个字段 = 多一处会静默读错的地方。
# ★ 2026-08-11 补 `assignee`(阶段 D 实测发现的洞)。
#   少了它的后果不是"少一个字段",是**整条按角色派活的路静默失灵**:
#   `list_for_roles` 按 assignee 过滤 → 恒空;`awaiting_hand` 靠 assignee 认外部手 → 认不出;
#   而 `reassign` 照常写得进去 —— 写得进、读不回来,最难查的一类。
# ★ 2026-08-11 又去掉 `priority`(ADR 0112):卡级 priority 整个退役,OC 侧没有任何
#   消费者了。**继续解析一个没人读的字段,只会让下一个人以为它还在被用**——
#   而这个字段恰恰有一段有损映射的历史(0–5 压进 High/Medium/Low),最容易被误当真相。
#   Backlog 卡上原生的 `priority` frontmatter 不受影响,人在它自己的 UI/CLI 里照常用。
STABLE_FIELDS = ("id", "title", "status", "assignee",
                 "dependencies", "parent_task_id", "milestone", "ordinal")

# 本进程内把卡的读写串行化(护栏 ①)。跨进程靠 Backlog 的 `.locks/`,跨手靠 `work_lease`。
_WRITE_LOCK = threading.RLock()

_FM = re.compile(r"\A---\r?\n(.*?)\r?\n---\r?\n", re.S)
_SECTION = re.compile(r"<!--\s*SECTION:([A-Z_]+):BEGIN\s*-->(.*?)<!--\s*SECTION:\1:END\s*-->", re.S)


class BacklogUnavailable(RuntimeError):
    """`backlog` 二进制不可用。**显式抛,不静默降级** —— 写路径静默失败 = 卡没落但看起来落了。"""


def binary():
    """`OC_BACKLOG_BIN` > `PATH` 里的 `backlog`。找不到返回 None。

    ⚠️ 真正的东西是 `backlog.md-<platform>-<arch>/backlog` 这个 **97MB 静态二进制**;
    npm 包(44K,零依赖)只是个 launcher(`resolveBinary.cjs` 按平台挑)。
    **核心机不需要 Node** —— 直接指到二进制即可。
    """
    override = os.environ.get("OC_BACKLOG_BIN")
    if override:
        return override if os.path.isfile(override) and os.access(override, os.X_OK) else None
    return shutil.which("backlog")


# ── memory 空间的位置端口 ────────────────────────────────────────────────
#
# ★ 2026-08-11:原来这里直接 `import memory_space`,撞结构不变量 2
#   「域之间不互相 import,跨域只经 ref」(`selftest_architecture`;
#   那条闸的 `KNOWN_VIOLATIONS` 要求恒为空 —— 四条结构不变量是防线,不是债务账本)。
#
#   execution 需要的不是 memory 这个模块,是**「一个 unit 住在哪」**这件事。
#   写成端口,execution 就不必知道它落在中心 Memory 空间还是别处 ——
#   与 plan_tools 的 `register_roster_port`、workitem 的 `configure_ports` 同一形状。
_SPACE = {}


def register_memory_space(*, projects=None, units=None, unit_dir=None):
    """组装层注入 memory 空间的三个位置查询(见 `app/wiring.py`)。"""
    _SPACE.update({k: v for k, v in
                   {"projects": projects, "units": units, "unit_dir": unit_dir}.items()
                   if v is not None})


def _space(name):
    port = _SPACE.get(name)
    if port is None:
        raise RuntimeError(
            "memory_space.%s 端口未注入 —— execution 不直接依赖 memory 域,"
            "brain-mcp 应在 wiring 里 register_memory_space(%s=…)" % (name, name))
    return port


def projects():
    """中心 Memory 空间里的项目名 —— 经端口。"""
    return _space("projects")()


def units(project):
    """某项目下的 unit 名 —— 经端口。"""
    return _space("units")(project)


def _unit_dir(project, unit):
    return _space("unit_dir")(project, unit)


def backlog_dir(project, unit):
    """`<center>/memory/<project>/<unit>/backlog` —— Backlog 的项目根在 unit 目录。

    WorkItem = **一整个 Backlog project**(不是 milestone):这样 `work://<project>/<unit>`
    仍解析到一个**自足**目录(ADR 0096「ref 是身份」保住、存量零迁移成立),
    关单退役 = 整个目录 archive。milestone 空出来改作 WorkItem 内部分组。
    """
    return os.path.join(_unit_dir(project, unit), "backlog")


def tasks_dir(project, unit):
    return os.path.join(backlog_dir(project, unit), "tasks")


# ── 读:直接解析,不起进程 ──────────────────────────────────────────────────────

def parse_card(path):
    """一张卡 → `{**STABLE_FIELDS, sections:{NAME: text}, path}`。坏卡返回 None,不抛。

    一篇写坏的卡不该让整次板扫描崩掉 —— 与 `memory_space.read_frontmatter` 同纪律。
    """
    try:
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
    except Exception:  # noqa: BLE001
        return None
    m = _FM.match(text)
    if not m:
        return None
    out = {"path": path, "sections": {}}
    lines = m.group(1).splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        i += 1
        if not line.strip() or line.startswith((" ", "\t")) or ":" not in line:
            continue
        key, _, val = line.partition(":")
        key, val = key.strip(), val.strip()
        # ⚠️ **两种列表形式都要认**(实测踩过):Backlog 写空列表是内联 `[]`,
        #    非空列表是 **block 形式**:
        #        dependencies:
        #          - TASK-1
        #    只认内联的解析器会对"有依赖的卡"静默返回 None —— 正是护栏 ② 说的那种错,
        #    而且它偏偏只在**有依赖**时才发作,单卡冒烟测试永远发现不了。
        if val == "" and i < len(lines) and lines[i].strip().startswith("- "):
            items = []
            while i < len(lines) and lines[i].strip().startswith("- "):
                items.append(lines[i].strip()[2:].strip().strip("'\""))
                i += 1
            if key in STABLE_FIELDS:
                out[key] = items
            continue
        if key in STABLE_FIELDS:
            out[key] = _scalar(val)
    for name, body in _SECTION.findall(text[m.end():]):
        out["sections"][name] = body.strip()
    return out


def _scalar(val):
    """YAML 标量的**最小**解析:够 `STABLE_FIELDS` 用,不引 yaml 依赖。

    刻意只认这几种形状 —— 认得越多,上游改格式时我们越晚发现(护栏 ②)。
    """
    if val.startswith("[") and val.endswith("]"):
        inner = val[1:-1].strip()
        return [x.strip().strip("'\"") for x in inner.split(",") if x.strip()] if inner else []
    if val.startswith(("'", '"')) and val.endswith(("'", '"')) and len(val) >= 2:
        return val[1:-1]
    if re.fullmatch(r"-?\d+", val):
        return int(val)
    return val or None


def list_cards(project, unit, include_archive=False):
    """扫一个 unit 的全部卡。**不起进程** —— 实测 1000 张卡 17ms。"""
    out = []
    roots = [tasks_dir(project, unit)]
    if include_archive:
        roots.append(os.path.join(backlog_dir(project, unit), "archive", "tasks"))
    for root in roots:
        if not os.path.isdir(root):
            continue
        for name in sorted(os.listdir(root)):
            if not name.endswith(".md"):
                continue
            card = parse_card(os.path.join(root, name))
            if card:
                out.append(card)
    return out


def get_card(project, unit, card_id):
    for card in list_cards(project, unit, include_archive=True):
        if str(card.get("id") or "").lower() == str(card_id).lower():
            return card
    return None


def ready_cards(project, unit):
    """依赖已全部终态的 `To Do` 卡。**`ready` 是 OC 的 DAG 语义,Backlog 没有这个状态**
    —— 它由依赖关系算出来,不是存出来的。这也是词汇裁决里「不对齐 A2A」的理由之一:
    A2A 没有 DAG,自然没有 `ready`。
    """
    cards = list_cards(project, unit)
    done = {str(c.get("id")).lower() for c in cards
            if str(c.get("status") or "").lower() in ("done", "completed")}
    out = []
    for card in cards:
        if str(card.get("status") or "").lower() not in ("to do", "todo"):
            continue
        deps = [str(d).lower() for d in (card.get("dependencies") or [])]
        if all(d in done for d in deps):
            out.append(card)
    return out


# ── 写:走 CLI,复用它的 ID 分配 / 校验 / 状态机 / lifecycle ────────────────────

def _cli(project, unit, args, timeout=60):
    exe = binary()
    if not exe:
        raise BacklogUnavailable(
            "backlog 二进制不可用。设 OC_BACKLOG_BIN 指到它,或把它放进 PATH。"
            "(不静默降级:写路径静默失败 = 卡没落但看起来落了)")
    env = dict(os.environ, BACKLOG_CWD=_unit_dir(project, unit))
    proc = subprocess.run([exe, *args], env=env, capture_output=True, text=True, timeout=timeout)
    return proc


# OC 的**持久**状态集,原样落进 Backlog 的 `config.yml`。
#
# ★ 词汇不对齐 A2A(ADR 0110 ⑧):`ready` 与 `triage` 在 A2A 里没有对应物(A2A 无 DAG),
#   硬对齐会丢掉整个依赖语义。对齐点放在出境边界(`egress.board_status`),不放内部。
#
# `ready` **不在这里** —— 它是 DAG 算出来的,不是存出来的(见 `ready_cards`)。
# `archived` 也不在 —— 它是"在 archive 目录里",不是一个状态值。
# 把派生量存成状态,就会有"存的和算的不一致"这种永远查不清的 bug。
OC_STATUSES = ["Triage", "To Do", "In Progress", "Blocked", "Done"]


def init_unit(project, unit, name=None):
    """在 unit 目录上初始化一个 Backlog project(`--no-git`),并把 OC 的状态集写进去。

    `--no-git`:卡住在中心 Memory,不在任何 repo 里 —— Backlog 的 git 功能
    (checkActiveBranches / autoCommit / remoteOperations)在这里全无意义。

    状态集**直接改 `config.yml`**:`backlog config set statuses` 明确拒绝并指路
    「Edit the list in the project config file directly」—— 这是上游钦定的做法,
    不是绕过它。Brain 是 unit 目录的唯一写者,改自己的配置文件天经地义。
    """
    os.makedirs(_unit_dir(project, unit), exist_ok=True)
    with _WRITE_LOCK:
        proc = _cli(project, unit, ["init", name or unit, "--defaults",
                                    "--integration-mode", "none", "--no-git"], timeout=120)
        if proc.returncode != 0:
            return {"ok": False, "stderr": proc.stderr[-400:]}
        cfg = os.path.join(backlog_dir(project, unit), "config.yml")
        try:
            with open(cfg, encoding="utf-8") as fh:
                text = fh.read()
            text = re.sub(r"^statuses:.*$",
                          "statuses: [%s]" % ", ".join('"%s"' % s for s in OC_STATUSES),
                          text, flags=re.M)
            with open(cfg, "w", encoding="utf-8") as fh:
                fh.write(text)
        except Exception as exc:  # noqa: BLE001 — 配不上就如实说,别让后面的 edit 撞"Invalid status"
            return {"ok": False, "stderr": "状态集写入失败:%s" % exc}
    return {"ok": True, "statuses": OC_STATUSES}


def create_card(project, unit, title, body=None, assignee=None, deps=None, draft=False):
    # WorkItem creates the Context unit before binding its root, but a bare Context
    # directory is not yet a Backlog project.  Provision lazily at the single write
    # boundary so *every* producer (WorkItem, Workflow, planner) gets the same rule.
    # RLock makes the nested init safe in-process; Backlog owns its cross-process locks.
    if not os.path.isdir(tasks_dir(project, unit)):
        initialized = init_unit(project, unit)
        if not initialized.get("ok"):
            return {"ok": False, "error": initialized.get("stderr") or "Backlog init failed"}
    args = ["task", "create", title]
    if body:
        args += ["-d", body]
    if assignee:
        args += ["-a", assignee]
    if deps:
        args += ["--dep", ",".join(str(d) for d in deps)]
    if draft:
        args += ["--draft"]
    with _WRITE_LOCK:
        proc = _cli(project, unit, args)
    if proc.returncode != 0:
        return {"ok": False, "error": (proc.stderr or proc.stdout)[-400:]}
    m = re.search(r"\b([A-Za-z]+-[\d.]+)\b", proc.stdout)
    return {"ok": True, "id": m.group(1) if m else None, "stdout": proc.stdout.strip()[-200:]}


def edit_card(project, unit, card_id, status=None, assignee=None, milestone=None, deps=None):
    args = ["task", "edit", str(card_id)]
    if status:
        args += ["-s", status]
    if assignee:
        args += ["-a", assignee]
    if milestone:
        args += ["--milestone", milestone]
    if deps is not None:
        args += ["--dep", ",".join(str(dep) for dep in deps)]
    with _WRITE_LOCK:
        proc = _cli(project, unit, args)
    return {"ok": proc.returncode == 0, "error": "" if proc.returncode == 0 else (proc.stderr or proc.stdout)[-400:]}


def archive_card(project, unit, card_id):
    """归档一张卡 —— **`archived` 不是状态,是"在归档目录里"**(ADR 0110 §4-3)。

    所以它走 `task archive` 而不是 `task edit -s`:OC 的状态闭集里没有 `archived`
    (`config.yml` 只有 Triage/To Do/In Progress/Blocked/Done),
    `edit_card(status="archived")` 会被 CLI 拒("未知状态")。
    这不是绕路,是**归档在上游本来就是位置变更,不是状态变更**。
    """
    with _WRITE_LOCK:
        proc = _cli(project, unit, ["task", "archive", str(card_id)])
    return {"ok": proc.returncode == 0,
            "error": "" if proc.returncode == 0 else (proc.stderr or proc.stdout)[-400:]}


# ── 原子性补偿:Backlog 一张张建,没有"整批原子建图" ─────────────────────────────
#
# Hermes 的 `kb.decompose_triage_task` 是**整批原子建图**(`plan_tools.py:289` 逐字:
# "它整批原子建图",所以不需要先建父后建子)。Backlog 是一张张 `task create` ——
# 建到一半崩会留下**半张图**:几张孤儿卡,依赖边缺一半,而且看起来像"拆卡拆少了"。
#
# 用它原生的 `drafts/` 补:全部先建成 draft(不进板、不会被领),**全建成了再批量转正**。
# 崩在中途 → 留下的是 drafts,`sweep_drafts()` 能识别并清掉,而不是污染板面。

def create_graph(project, unit, children):
    """整批建图。`children = [{title, body?, assignee?, depends_on?(0-based 下标)}]`。

    **三段式**,返回 `{ok, ids, error, staged}`:

      ① 全部建成 draft(**不带依赖**)
      ② 全建成功才批量转正,拿到最终 id
      ③ 用最终 id 回填依赖边

    ⚠️ **为什么依赖必须放在第三段**(实测踩过):转正会**改 id** —— `DRAFT-1` → `TASK-1`。
    在第一段就带依赖,那些边指向的是 draft id,转正后全部失效,而且**不报错**:
    卡都在、图却是散的。这正是"看起来成功了"的那类失败。

    转正后的 id **不靠 `DRAFT-n → TASK-n` 这个命名巧合猜**,靠转正前后的目录 diff 取 ——
    命名规则是上游的实现细节,不是契约。

    `staged` 是已建的 draft id;失败时交给调用方决定清理还是重试,**不静默吞掉**。
    """
    drafts, staged = [], []
    with _WRITE_LOCK:
        # ① 建 draft(不带依赖)
        for i, child in enumerate(children or []):
            res = create_card(project, unit, child.get("title") or "",
                              body=child.get("body"), assignee=child.get("assignee"), draft=True)
            if not res.get("ok") or not res.get("id"):
                return {"ok": False, "ids": [], "staged": staged,
                        "error": "第 %d 张卡建失败:%s" % (i, res.get("error") or "无 id 返回")}
            drafts.append(res["id"])
            staged.append(res["id"])

        # ② 逐个转正,用目录 diff 认领新 id
        ids = []
        for did in drafts:
            before = _task_ids(project, unit)
            proc = _cli(project, unit, ["draft", "promote", str(did)])
            if proc.returncode != 0:
                cleanup_failed = _archive_promoted(project, unit, ids)
                return {"ok": False, "ids": ids, "staged": staged,
                        "cleanup_failed": cleanup_failed,
                        "error": "转正失败 %s:%s" % (did, (proc.stderr or proc.stdout)[-200:])}
            new = _task_ids(project, unit) - before
            if len(new) != 1:
                return {"ok": False, "ids": ids, "staged": staged,
                        "error": "转正 %s 后无法唯一认领新卡(新增 %s 张)" % (did, len(new))}
            ids.append(next(iter(new)))

        # ③ 用最终 id 回填依赖
        for i, child in enumerate(children or []):
            deps = [ids[j] for j in (child.get("depends_on") or []) if 0 <= j < len(ids)]
            if not deps:
                continue
            proc = _cli(project, unit, ["task", "edit", str(ids[i]), "--dep", ",".join(deps)])
            if proc.returncode != 0:
                cleanup_failed = _archive_promoted(project, unit, ids)
                return {"ok": False, "ids": ids, "staged": [],
                        "cleanup_failed": cleanup_failed,
                        "error": "回填依赖失败 %s:%s" % (ids[i], (proc.stderr or proc.stdout)[-200:])}
    return {"ok": True, "ids": ids, "staged": []}


def _task_ids(project, unit):
    return {str(c.get("id")) for c in list_cards(project, unit) if c.get("id")}


def _archive_promoted(project, unit, ids):
    """Best-effort compensation for cards already promoted before graph failure."""
    failed = []
    for card_id in reversed(list(ids or [])):
        if not archive_card(project, unit, card_id).get("ok"):
            failed.append(card_id)
    return failed


def list_drafts(project, unit):
    """残留的 draft —— `create_graph` 崩在中途的痕迹。给清理器用。"""
    root = os.path.join(backlog_dir(project, unit), "drafts")
    if not os.path.isdir(root):
        return []
    out = []
    for name in sorted(os.listdir(root)):
        if name.endswith(".md"):
            card = parse_card(os.path.join(root, name))
            if card:
                out.append(card)
    return out


# ── 对账:直接解析 vs `--json`(护栏 ②)──────────────────────────────────────────

def reconcile(project, unit):
    """同一个 unit,直接解析 vs `backlog task list --json`,比对 `STABLE_FIELDS`。

    **每次升级 Backlog 跑一次**,不是每次调用跑。返回 `{ok, checked, drift[]}`。
    二进制不可用 → `{"ok": None}`(跳过,不是失败)。
    """
    exe = binary()
    if not exe:
        return {"ok": None, "reason": "backlog 二进制不可用,跳过对账"}
    proc = _cli(project, unit, ["task", "list", "--json"])
    if proc.returncode != 0:
        return {"ok": False, "reason": (proc.stderr or proc.stdout)[-300:]}
    try:
        payload = json.loads(proc.stdout)
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "reason": "--json 输出不可解析:%s" % exc}
    upstream = {str(t.get("id")).lower(): t for t in (payload.get("tasks") or [])}
    mine = {str(c.get("id")).lower(): c for c in list_cards(project, unit)}
    drift = []
    if set(upstream) != set(mine):
        drift.append({"field": "*id 集合*", "upstream": sorted(upstream), "mine": sorted(mine)})
    for cid in sorted(set(upstream) & set(mine)):
        for key, up_key in (("title", "title"), ("status", "status"),
                            ("milestone", "milestone"), ("parent_task_id", "parentTaskId"),
                            ("ordinal", "ordinal")):
            a, b = mine[cid].get(key), upstream[cid].get(up_key)
            if (a or None) != (b or None):
                drift.append({"id": cid, "field": key, "mine": a, "upstream": b})
    # ★ `dependencies` 必须单独对 —— 它是**最容易静默坏**的一个字段(block vs 内联两种
    #   YAML 形式,实测踩过),而且是唯一驱动 DAG 语义的字段:它悄悄读成空,整张图就散了,
    #   但每张卡看起来都正常。初版 reconcile 漏了它,那次漏检正是这条注释存在的理由。
    #   `task list --json` 不带 dependencies,得逐张 `task view --json` 取。
    for cid in sorted(set(upstream) & set(mine)):
        proc = _cli(project, unit, ["task", "view", upstream[cid].get("id") or cid, "--json"])
        if proc.returncode != 0:
            drift.append({"id": cid, "field": "dependencies", "reason": "task view 失败"})
            continue
        try:
            up_deps = (json.loads(proc.stdout).get("task") or {}).get("dependencies") or []
        except Exception:  # noqa: BLE001
            drift.append({"id": cid, "field": "dependencies", "reason": "view --json 不可解析"})
            continue
        mine_deps = [str(d).lower() for d in (mine[cid].get("dependencies") or [])]
        if sorted(mine_deps) != sorted(str(d).lower() for d in up_deps):
            drift.append({"id": cid, "field": "dependencies",
                          "mine": mine_deps, "upstream": up_deps})
    return {"ok": not drift, "checked": len(mine), "drift": drift,
            "schema_version": payload.get("schemaVersion")}
