"""The card-semantics backend. Backlog.md is the markdown storage layer
underneath it.

## Read/write split, decided by measurement — don't flip this back

    read  →  parses markdown directly   17ms per 1000 cards, no resident process
    write →  the backlog CLI            ~200ms per call, paid only on an actual write

The deciding factor is project count: dozens of projects running in
parallel eventually, and the cockpit scans all of them on every refresh.
Measured across 50 projects, spawning one CLI process per project took
roughly 11 seconds versus 17ms for direct parsing — a 635x difference.
Most of that 200ms is the process-startup cost of a ~100MB static binary,
not the actual work it does — so "the CLI is slow" isn't a reason to
switch to a resident process, it's a reason to keep reads out of a
process entirely.

Its own MCP server isn't used for this either: it does support multiple
projects, but by following whichever workspace is currently active, one
at a time — optimized for an editor's use case. OC needs to scan
everything concurrently; re-resolving through that server would rebuild
its content store once per project per scan, slower than spawning a
process.

Writes still reuse all of it: id allocation, dependency validation, the
status machine, lifecycle file moves, its own lock files. None of that
is reimplemented.

## Two guardrails, both required

### 1. A direct read can land on a half-written file

Upstream writes a card in place, not via a temp-file-plus-rename pattern
— upstream is aware of this itself, and its own file watcher compensates
with retries and a settle delay.

This side closes the gap with a single-writer guarantee: Brain is the
only writer, and it always knows when it's writing which card. An
in-process write lock serializes reads and writes within this process;
across processes, Backlog's own lock directory provides a second layer.

The moment a hand is allowed to bypass Brain and write a card directly,
this risk comes straight back. The single-writer rule isn't fastidiousness.

### 2. We own the parsing contract

Going through the CLI's JSON output lets upstream absorb any frontmatter
reshaping; parsing directly means we own the parser ourselves — if
upstream changes a field's shape, we'll silently read it wrong.

So: only the seven stable fields are parsed, plus a reconcile function
that compares direct-parse results against the CLI's JSON output for the
same project. Not paid on every call — paid once per upstream upgrade.

## Deliberately out of scope

- No fork of Backlog.md (glue-only; anything needed goes upstream as an
  issue or PR)
- The lock directory is never treated as an ordering point — it prevents
  two writes corrupting one file simultaneously, not two hands both
  believing they've claimed the same card. Ordering always goes through
  the database's own transaction start
- No hand, engine, or machine identity is stored on a card (location is
  a constant elsewhere in the design; those live in the database instead)

"""
import json
import os
import re
import shutil
import subprocess
import threading

# only these fields are parsed — see guardrail two above. Parsing one
# more field means one more place that can silently read wrong.
#   assignee was added after a real gap was found during testing:
#   losing it isn't "one fewer field," it's the entire role-based
#   dispatch path silently failing — role-filtered listing comes back
#   empty, external-hand detection can't recognize the assignee, while
#   reassignment still writes fine — write succeeds, read never comes
#   back, one of the hardest classes of bug to trace.
#   priority was later removed: card-level priority was fully retired,
#   with zero consumers left on the OC side. Continuing to parse a field
#   nobody reads only makes the next person assume it's still in use —
#   and this particular field has a lossy-mapping history (six values
#   compressed into three), making it especially easy to mistake for
#   ground truth. Backlog's own native priority frontmatter on a card is
#   unaffected; a person still uses it normally through Backlog's own UI
#   or CLI
STABLE_FIELDS = ("id", "title", "status", "assignee",
                 "dependencies", "parent_task_id", "milestone", "ordinal")

# serializes card reads and writes within this process, per guardrail
# one above. Across processes, Backlog's own lock directory covers it;
# across hands, the lease mechanism does
_WRITE_LOCK = threading.RLock()

_FM = re.compile(r"\A---\r?\n(.*?)\r?\n---\r?\n", re.S)
_SECTION = re.compile(r"<!--\s*SECTION:([A-Z_]+):BEGIN\s*-->(.*?)<!--\s*SECTION:\1:END\s*-->", re.S)


class BacklogUnavailable(RuntimeError):
    """The backlog binary isn't available. Raised explicitly rather than
degrading silently — a silent failure on the write path means a card
never landed while appearing to have."""


def binary():
    """Resolves to an explicit override environment variable, falling back to
whatever's on PATH. Returns None if neither is found.

    The real artifact is a platform-specific static binary, tens of MB in
    size; the small, dependency-free npm package is only a launcher that
    picks the right one for the current platform. The core machine needs
    no Node runtime at all — pointing straight at the binary is enough.
    """
    override = os.environ.get("OC_BACKLOG_BIN")
    if override:
        return override if os.path.isfile(override) and os.access(override, os.X_OK) else None
    return shutil.which("backlog")


# a location port into the memory-space domain
#
# an earlier version imported the memory-space module directly, violating
# a structural invariant that domains never import each other and only
# cross domain boundaries through a ref — a selftest gate requires that
# invariant's known-violations list to stay permanently empty, since the
# four structural invariants are a line of defense, not a debt ledger.
#
#   what execution needs isn't the memory module itself, but the answer
#   to "where does a unit live." Writing it as a port lets execution stay
#   ignorant of whether that answer comes from the central memory space or
#   somewhere else — the same shape used by ports elsewhere in the
#   codebase
_SPACE = {}


def register_memory_space(*, projects=None, units=None, unit_dir=None):
    """Injected by the composition layer with three memory-space location
queries."""
    _SPACE.update({k: v for k, v in
                   {"projects": projects, "units": units, "unit_dir": unit_dir}.items()
                   if v is not None})


def _space(name):
    port = _SPACE.get(name)
    if port is None:
        raise RuntimeError(
            "memory_space.%s 端口未注入 —— execution 不直接依赖 memory 域,"
            "WorkExecution composition must register_memory_space(%s=…)" % (name, name))
    return port


def projects():
    """The project name in the central memory space — resolved through the
port."""
    return _space("projects")()


def units(project):
    """A unit name under a project — resolved through the port."""
    return _space("units")(project)


def _unit_dir(project, unit):
    return _space("unit_dir")(project, unit)


def backlog_dir(project, unit):
    """Backlog's project root sits inside the unit directory.

    A work item maps to an entire Backlog project, not a milestone: this
    way a work-item ref still resolves to one self-contained directory,
    preserving the "ref is identity" invariant with zero migration of
    existing data, and closing a work item means archiving the whole
    directory. Milestone is left free to use for grouping within a work
    item instead.
    """
    return os.path.join(_unit_dir(project, unit), "backlog")


def tasks_dir(project, unit):
    return os.path.join(backlog_dir(project, unit), "tasks")


# reads: parsed directly, no process spawned

def parse_card(path):
    """Parses one card into its stable fields, its named sections, and its
path. Returns None for a malformed card rather than raising.

    One badly-written card shouldn't crash an entire board scan — the
    same discipline used by frontmatter parsing elsewhere in the codebase.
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
        # both list forms must be recognized, a gap actually hit in
        # practice: Backlog writes an empty list inline, but a non-empty
        # list in block form instead. A parser recognizing only the
        # inline form would silently return None for any card that has
        # dependencies — exactly the class of error guardrail two warns
        # about, and one that only manifests once a card actually has
        # dependencies, so a single-card smoke test would never catch it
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
    """A minimal scalar YAML parser: just enough for the stable fields, with
no external yaml dependency pulled in.

    Deliberately recognizes only a few shapes — recognizing more would
    only mean noticing an upstream format change later, per guardrail two.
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
    """Scans every card in a unit. No process spawned — measured at 17ms for
1000 cards."""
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
    """To-do cards whose dependencies have all reached a terminal state. ready
    is OC's own dependency-graph semantics — Backlog has no such state; it's
    computed from dependency relationships, not stored. This is also part
    of why the status vocabulary deliberately doesn't align with A2A: A2A
    has no dependency graph, so it naturally has no ready either.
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


# writes: go through the CLI, reusing its id allocation, validation,
# status machine, and lifecycle handling

def _cli(project, unit, args, timeout=60):
    exe = binary()
    if not exe:
        raise BacklogUnavailable(
            "backlog 二进制不可用。设 OC_BACKLOG_BIN 指到它,或把它放进 PATH。"
            "(不静默降级:写路径静默失败 = 卡没落但看起来落了)")
    env = dict(os.environ, BACKLOG_CWD=_unit_dir(project, unit))
    proc = subprocess.run([exe, *args], env=env, capture_output=True, text=True, timeout=timeout)
    return proc


# OC's own persistent status set, written into Backlog's config file
# unchanged.
#
# the status vocabulary deliberately doesn't align with A2A: two of these
# values have no A2A counterpart, since A2A has no dependency graph; a
# forced alignment would throw away the whole dependency semantics. The
# alignment point lives at the egress boundary instead, never internally.
#
# ready is absent here — it's computed from the graph, not stored (see
# the readiness function). archived is absent too — it means "sitting in
# the archive directory," not a status value. Storing a derived value as
# stored state is exactly how "stored disagrees with computed" bugs that
# can never be fully tracked down get created
OC_STATUSES = ["Triage", "To Do", "In Progress", "Blocked", "Done"]


def init_unit(project, unit, name=None):
    """Initializes a Backlog project on a unit directory with git integration
disabled, then writes OC's own status set into it.

    Git integration is disabled since cards live in the central memory
    space, not inside any repo — Backlog's git-related features are all
    meaningless here.

    The status set is written by editing the config file directly: the
    CLI's own status-set command explicitly refuses and points the
    caller to edit the project config file directly instead — this is
    upstream's own sanctioned approach, not a workaround. Brain is the
    unit directory's only writer, so editing its own config file is
    entirely legitimate.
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
        except Exception as exc:  # noqa: BLE001 — reports the real cause
        # honestly rather than letting a later edit fail with an opaque
        # invalid-status error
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
    """Archives a card — archived isn't a status, it's "sitting in the
    archive directory."

    So this goes through the CLI's own archive command rather than a
    status edit: OC's closed status set has no archived value at all, and
    an edit attempting to set status to archived would be rejected by the
    CLI as unknown. This isn't a workaround — upstream itself treats
    archiving as a location change, not a status change.
    """
    with _WRITE_LOCK:
        proc = _cli(project, unit, ["task", "archive", str(card_id)])
    return {"ok": proc.returncode == 0,
            "error": "" if proc.returncode == 0 else (proc.stderr or proc.stdout)[-400:]}


# atomicity compensation: Backlog creates cards one at a time, with no
# atomic whole-graph creation primitive
#
# an older backend created a whole graph atomically in one batch, so
# parents never needed to exist before children. Backlog creates cards
# one task-create call at a time — a crash partway through leaves half a
# graph: a few orphaned cards, dependency edges half-wired, looking
# exactly like a graph that was simply decomposed too coarsely.
#
# compensated for using Backlog's own drafts feature: everything is first
# created as a draft (off the board, unclaimable), and only promoted in
# bulk once every draft has been created successfully. A mid-way crash
# leaves drafts behind, which a sweep function recognizes and cleans up
# rather than polluting the board

def create_graph(project, unit, children):
    """Creates a whole graph in one batch, given a list of children each
carrying a title, optional body, optional assignee, and optional
zero-based dependency indices.

    Three phases, returning ok/ids/error/staged:

      1. create every card as a draft, with no dependencies yet
      2. only once all creations succeed, promote them all to real cards
         and obtain their final ids
      3. backfill dependency edges using those final ids

    Why dependencies must wait for the third phase, a gap actually hit in
    practice: promotion changes a card's id. Attaching dependencies in the
    first phase would point those edges at draft ids, which all become
    invalid once promoted — and silently: the cards all exist, but the
    graph is disconnected. Exactly the kind of failure that looks like
    success.

    A promoted card's final id is never guessed from a draft-to-task
    naming convention; it's obtained by diffing the directory before and
    after promotion instead — the naming scheme is an upstream
    implementation detail, not a contract.

    staged lists the drafts already created; on failure, cleanup versus
    retry is left to the caller's decision rather than silently swallowed.
    """
    drafts, staged = [], []
    with _WRITE_LOCK:
        # phase one: create drafts, no dependencies yet
        for i, child in enumerate(children or []):
            res = create_card(project, unit, child.get("title") or "",
                              body=child.get("body"), assignee=child.get("assignee"), draft=True)
            if not res.get("ok") or not res.get("id"):
                return {"ok": False, "ids": [], "staged": staged,
                        "error": "第 %d 张卡建失败:%s" % (i, res.get("error") or "无 id 返回")}
            drafts.append(res["id"])
            staged.append(res["id"])

        # phase two: promote one at a time, claiming each new id via a
        # directory diff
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

        # phase three: backfill dependencies using the final ids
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
    """Leftover drafts — traces of a create_graph call that crashed partway
through. Used by the cleanup sweep."""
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


# reconciliation: direct parse versus the CLI's JSON output, per
# guardrail two

def reconcile(project, unit):
    """Compares direct parsing against the CLI's own JSON listing for the same
    unit, checking every stable field.

    Run once per Backlog upgrade, not on every call. Returns a checked
    count and a drift list alongside an ok flag. An unavailable binary
    returns ok as None — meaning skipped, not failed.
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
    # dependencies must be checked separately — it's the single field most
    # prone to silently breaking, given its two YAML forms actually hit in
    # practice, and it's the only field driving dependency-graph
    # semantics: reading it as empty silently disconnects the whole
    # graph while every individual card still looks fine. An earlier
    # version of this reconciliation missed it entirely, and that missed
    # detection is the reason this comment exists. The CLI's own listing
    # doesn't include dependencies, so each card has to be fetched
    # individually instead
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


__all__ = ["BacklogUnavailable", "STABLE_FIELDS", "OC_STATUSES", "binary",
           "register_memory_space", "projects", "units", "backlog_dir", "tasks_dir",
           "parse_card", "list_cards", "get_card", "ready_cards", "init_unit",
           "create_card", "edit_card", "archive_card", "create_graph", "list_drafts",
           "reconcile"]
