#!/usr/bin/env python3
"""brain-mcp - usecases/appliers: pulls the cockpit branch of the bus,
validates against the allowlist, applies through the existing write
paths, and records an acknowledgment.

Usage:
    python3 brain-mcp/usecases/appliers.py --dry-run          # preview only, never writes
    python3 brain-mcp/usecases/appliers.py --selftest
    python3 brain-mcp/usecases/appliers.py --bus <path>       # applies for real

Flow: the public panel writes an intent to the bus; this script pulls it;
it's validated against the allowlist; then applied through the existing
write path; then recorded, so the next dump fills in the applied-intents
field and the panel can show it as applied.

The public side never writes directly to the source of truth - this is
the sole landing point, and it only ever goes through the existing write
path, never a second write channel of its own.
"""
import argparse
import json
import os
import subprocess
import sys

# this file can be run directly, at which point only its own directory is
# on sys.path, so it walks upward to find the brain-mcp root before
# importing _paths - the same pattern used elsewhere, independent of
# directory depth
_R = os.path.dirname(os.path.abspath(__file__))
while _R != os.path.dirname(_R) and not os.path.isfile(os.path.join(_R, "_paths.py")):
    _R = os.path.dirname(_R)
if _R not in sys.path:
    sys.path.insert(0, _R)
import _paths  # noqa: F401,E402 — adds every brain-mcp subdirectory to the path

import _repo  # noqa: E402
import ingress  # noqa: E402
import atomic_file  # noqa: E402 — atomic write plus a cross-process lock,
# the same tool used elsewhere for store writes

BRANCH = "cockpit"
RELPATH = os.path.join("cockpit", "pending.json")
STATE = os.path.join(_repo.HERE, ".state", "applied.json")
DEFAULT_BUS = os.path.join(os.path.dirname(_repo.REPO), "oc-work-bus")


def _target_lock(path):
    """A mutual-exclusion gate for concurrent public writes to the same
declaration file.

    Each applier reads the old value, computes the new one, possibly runs
    a validation script and rolls back, then writes to disk - and that
    window is exposed to concurrent requests: two people editing the same
    slug (or the same shared declaration file) almost simultaneously means
    the later write could hold a stale old/original value and overwrite
    the fields the earlier one just landed, with no error, just a silent
    lost update.

    Gated per target file path, not one global lock: project writes are
    one file per slug, never blocking each other; team/goal/area each
    share one declaration file across the whole scope and naturally need
    whole-file mutual exclusion. The lock file itself is never checked
    into version control.
    """
    return atomic_file.file_lock(path + ".lock")


def _git(bus, *args, check=True):
    # matches the same discipline used elsewhere: files on the bus must be
    # byte-stable, and line-ending conversion must never drift with the
    # host's own git configuration
    r = subprocess.run(["git", "-C", bus, "-c", "core.autocrlf=false", *args],
                       capture_output=True, text=True)
    if check and r.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} 失败:{(r.stderr or r.stdout).strip()[:300]}")
    return (r.stdout or "").strip()


def fetch_pending(bus):
    """Fetches every unacknowledged intent from the bus. An overwrite branch —
resets directly to the remote, never leaving a local fork."""
    _git(bus, "fetch", "-q", "origin", BRANCH)
    blob = _git(bus, "show", f"origin/{BRANCH}:{RELPATH.replace(os.sep, '/')}")
    doc = json.loads(blob or "{}")
    return doc.get("pending") or []


def load_state():
    if not os.path.isfile(STATE):
        return {"applied": [], "rejected": []}
    with open(STATE, encoding="utf-8") as f:
        return json.load(f)


def save_state(st):
    # atomic write (temp file, fsync, rename). This file used to be written
    # with a bare truncating write - crashing mid-dump would leave half a
    # JSON document, and the next load would hit a decode error outright.
    # What this file records is which intents have already been applied,
    # and failing to read it means reapplying or skipping intents, not
    # just losing empty data
    atomic_file.write_text(STATE, json.dumps(st, ensure_ascii=False, indent=2) + "\n")


# apply: only through the existing write path
def _require_known_slug(it):
    """A second gate: a memory write's slug must name a project that already
exists.

    The first gate blocks path traversal - a security boundary, never
    loosened.

    This gate's own nature has been redefined: it used to be framed as
    "the public side may not create a project out of thin air," a
    functional limitation, since reversed - the public side can now
    create a project through its own intent. What keeps this gate in
    place now is an ordering requirement: a project must exist before
    memory can be written to it, matching the private side exactly, where
    a project is also initialized before memory is written. It stays
    because a memory intent naming a nonexistent slug is almost always a
    typo; silently auto-creating a project for it would seed a pile of
    similarly-named junk projects, when project creation already has its
    own explicit intent path.
    """
    slug = it.get("slug")
    if not slug:
        raise ingress.Rejected("memory 写入需要 slug(项目维度记忆,scope=project)")
    from project.model import Project
    known = set(Project.keys())
    if slug not in known:
        raise ingress.Rejected(
            f"slug 不在项目名册:{slug} —— 先提一条 target=project 的意图建项目再写记忆"
            f"(同私域:先 oc-init 再写 memory)")


# citizen-layer exceptions to the bus contract.
#
# all four bus adapters need this step, so it's written once.
#
# once the implementation moved into the citizen layer, a rejection
# changed from a contract-level type to a citizen/invariant/store-level
# one. The bus apply loop's broad exception catch still won't crash, but
# the reason recorded in the rejected ledger would degrade from "contract
# rejected" to an opaque exception name - and that ledger is exactly what
# tells a person why an intent wasn't applied. The selftest asserts
# against the contract-level type too.
#
# missing this step degrades silently, so it's consolidated into one
# function that all four adapters go through
_CITIZEN_REJECTS = ("CitizenError", "InvariantError", "StoreError", "ConflictError")


def _as_rejected(call, *args, **kwargs):
    try:
        return call(*args, **kwargs)
    except Exception as error:                              # noqa: BLE001
        if type(error).__name__ in _CITIZEN_REJECTS:
            raise ingress.Rejected(str(error)) from error
        raise


# project: creating/editing a project declaration from the public side
def _project_core_dir():
    """The project declaration layer's directory - delegates to the citizen's
own store rather than keeping a second path resolution.

    Project's truth now belongs to its own store, with redirection and
    fail-closed switches living there. This file used to keep its own
    implementation with a similarly named environment variable but a
    different override switch - two switches governing the same value, a
    leftover mistake from the migration. Consolidated into one.
    """
    from project.model import Project
    return Project.__store__.path


def _apply_project_intent(it):
    """Converts a bus intent into a project-upsert call. Not a second
implementation, only a reshaping of parameters.

    Provenance headers travel through a context variable - the bus path
    carries a real intent id and commit time, which need to reach the
    file header; the MCP path has neither and falls back to defaults.
    """
    from project.model import PROVENANCE
    from project.manager import ProjectManager
    from project.model import Project
    existing = next((row for row in Project.rows() if row.get("slug") == it["slug"]), None)
    token = PROVENANCE.set({"id": it.get("id"), "submitted_at": it.get("submitted_at")})
    try:
        return _as_rejected(
            ProjectManager().invoke,
            "project_upsert", it["slug"], it["content"], it.get("title"),
            it.get("category"), it.get("division"), it.get("area"),
            it.get("goals"), it.get("members"),
            (existing or {}).get("revision"))
    finally:
        PROVENANCE.reset(token)


def _apply_memory(it):
    """Goes through the same existing memory write path a hand uses to sync
learnings back."""
    import memory_tools as M
    _require_known_slug(it)
    return M.write(it["content"], scope=it["scope"], slug=it.get("slug"), title=it.get("title"))


# team: editing the team declaration directly from the public side,
# reversing an earlier recommendation-only-intake decision.
# lands in team's own two declaration sources. Same shape as project:
# writes the declaration layer inside git, passes the existing CI gate,
# and is revertible
def _team_scopes():
    """Maps scope to a typed write's operation name and citizen class.

    This used to be a table from scope to file path plus a list key,
    since the old implementation opened the file itself and did textual
    surgery. Persistence now belongs to the citizen's own upsert; this
    facade only needs to know which citizen to dispatch to, and shouldn't
    keep its own path resolution - anywhere that parses a declaration
    path itself should be migrated to delegate to the citizen's own store
    path, never keeping a second copy, since a second copy inevitably
    drifts silently from the store's own redirection semantics.
    """
    from team.model import Resource, Role
    return {"role": ("role_upsert", Role), "resource": ("resource_upsert", Resource)}


# two helper aliases were removed once this module's last caller of them
# switched to delegating to the citizen layer instead. Persistence no
# longer happens in this module at all, a fact a separate structural gate
# now guards





def _apply_team(it):
    """Converts a bus/MCP intent into one of two typed writes on TeamManager.
Not a second implementation, only a reshaping of parameters.

    The generic five steps - lock, read the old value, write via textual
    surgery, revalidate, and roll back the whole file on a red result -
    are now handled by the citizen's own upsert; domain rules live inside
    TeamManager's two write methods. What's left here is purely the
    transport layer's job: mapping scope to which citizen to dispatch to
    (the same one-mutation-two-targets dispatch, now explicit at the
    facade layer rather than disguised as a typed parameter); converting
    content's free-form YAML text into structured fields, since a typed
    write doesn't accept raw text; and preserving every one of the old
    path's entry validations (see below).

    The bus path and the MCP path still share this one implementation -
    the original discipline is unchanged.

    One deliberate semantic change, recorded here rather than left as
    silent drift: the old implementation replaced the entry wholesale,
    parsing and writing the content directly, so a partial update would
    silently drop fields - editing one description line would wipe out
    that role's entire binding list, and the role would instantly lose
    every capability. The new path uses the citizen's own merge semantics
    (omitted means keep the existing value). Matching the same judgment
    made for project: the old path's data loss is not something to
    replicate. An equivalence test is therefore byte-identical for a
    full-body case and deliberately different for a partial-body case -
    the only difference being that the new path preserves one more field.
    """
    import yaml
    scope = it.get("scope")
    scopes = _team_scopes()
    if scope not in scopes:
        raise ingress.Rejected(f"team 意图的 scope 须是 {sorted(scopes)},得到:{scope!r}")
    name = it.get("slug")
    if not name:
        raise ingress.Rejected("team 意图缺 slug(= 条目 name;与私域一样,名字即身份)")

    try:
        entry = yaml.safe_load(it["content"])
    except yaml.YAMLError as e:
        raise ingress.Rejected(f"team content 不是合法 YAML:{str(e).splitlines()[0][:120]}")
    if not isinstance(entry, dict):
        raise ingress.Rejected("team content 必须是 YAML 映射(条目体,不含 name)")
    if "name" in entry:
        raise ingress.Rejected("content 里不许带 name —— 身份只从 slug 来(单一来源,防两处漂移)")

    from team.manager import TeamManager
    operation, cls = scopes[scope]
    unknown = sorted(set(entry) - set(cls.__fields__))
    if unknown:
        # the old path relied on a schema's additionalProperties:false
        # catching this after the fact; this states which key is wrong up front
        raise ingress.Rejected(f"team {scope} 条目含未声明字段:{unknown}")
    result = _as_rejected(TeamManager().invoke, operation, name, **entry)
    return {"ok": True, "file": result["file"], "name": name, "scope": scope,
            "created": result["created"]}


# goal/area: the implementation has moved to the domain's own manager.
#
# the old goal and area appliers, nearly 180 lines combined, were removed
# entirely: the generic five steps are now handled by the citizen's own
# upsert, and domain-specific rules live inside two write methods on the
# goal manager.
#
# the bus path and the MCP path still share one implementation - the
# original discipline, just relocated from here onto the citizen itself.
# Byte-level output is guarded by an equivalence test across six cases,
# byte-identical on both declaration files
_GOAL_REL = os.path.join("goal", "core", "goals.yaml")
_AREA_REL = os.path.join("goal", "core", "areas.yaml")   # the area table, sitting alongside the goal table in the same directory


def _valid_areas():
    """The closed set of active area slugs. Returns None when the area layer
is unreachable, letting the caller degrade to skipping the check.

    Kept here because the project applier still needs it too, since a
    project also belongs to an area. Goal's own closed set is now sourced
    directly from the area citizen. This function disappears once project
    migrates to the object model too.
    """
    import yaml
    p = os.path.join(_repo.REPO, _AREA_REL)
    if not os.path.isfile(p):
        return None
    doc = yaml.safe_load(open(p, encoding="utf-8")) or {}
    return set(a["slug"] for a in (doc.get("areas") or [])
               if (a or {}).get("slug") and (a or {}).get("status") == "active")


def _goal_manager():
    """The bus path's goal adapter. A lazy import, since a bare host may not
have the repo root on its path."""
    from goal.manager import GoalManager
    return GoalManager()


def _apply_goal_intent(it):
    """Converts a bus intent into a call to the goal manager's own upsert.
Not a second implementation, only a reshaping of parameters."""
    from goal.model import Area, Goal
    area = it.get("area")
    resolved = Area.get(area) if area in Area.keys() else area
    existing = next((row for row in Goal.rows() if row.get("slug") == it["slug"]), None)
    return _as_rejected(
        _goal_manager().invoke,
        "goal_upsert", slug=it["slug"], why=it["content"], area=resolved,
        title=it.get("title"), horizon=it.get("horizon"), success=it.get("success"),
        expected_revision=(existing or {}).get("revision"))


def _apply_area_intent(it):
    """Converts a bus intent into a call to the goal manager's own area upsert."""
    from goal.model import Area
    existing = next((row for row in Area.rows() if row.get("slug") == it["slug"]), None)
    return _as_rejected(
        _goal_manager().invoke,
        "area_upsert", slug=it["slug"], why=it["content"], title=it.get("title"),
        standard=it.get("standard"), objects=it.get("objects"),
        expected_revision=(existing or {}).get("revision"))


def _goal_rows():
    from goal.model import Goal
    Goal.__store__.invalidate()
    return Goal.rows()


def _area_rows():
    from goal.model import Area
    Area.__store__.invalidate()
    return Area.rows()


class _Rejected(tuple):
    """The set of exceptions a selftest treats as "correctly rejected."

    The bus side still raises its own ingress-rejection type, a security
    boundary; the citizen side raises its own domain-rule type. Both
    count as legitimately rejecting an invalid write, and a selftest
    shouldn't care which one fired.
    """

    def __new__(cls):
        from domain import CitizenError
        return super().__new__(cls, (ingress.Rejected, CitizenError))


_REJECTED = _Rejected()


APPLIERS = {"memory": _apply_memory, "team": _apply_team,
            "project": _apply_project_intent,
            "goal": _apply_goal_intent, "area": _apply_area_intent}


def run(bus, dry_run=False):
    pending = fetch_pending(bus)
    passed, rejected = ingress.partition(pending)
    # load-apply-save as a whole is mutually exclusive. This function is the
    # batch entry point, normally with one cron instance running, but the
    # scheduler has occasionally triggered overlapping runs before, a
    # lesson already recorded once elsewhere. Two concurrent runs would
    # each judge "should I apply this" from the same already-applied set;
    # both applying is not a disaster since the appliers themselves are
    # idempotent, but whichever save wins last would drop the other run's
    # rejected records - a silent audit gap, avoided simply by locking
    with _target_lock(STATE):
        st = load_state()
        already = set(st.get("applied") or [])

        todo = [it for it in passed if it["id"] not in already]
        applied, failed = [], list(rejected)

        for it in todo:
            if dry_run:
                applied.append(it["id"])
                continue
            try:
                APPLIERS[it["target"]](it)
                applied.append(it["id"])
            except Exception as e:
                failed.append({"id": it["id"], "reason": f"{type(e).__name__}: {e}"[:300]})

        if not dry_run and (applied or failed):
            st["applied"] = sorted(already | set(applied))
            st["rejected"] = (st.get("rejected") or [])[-200:] + failed   # rejections are always recorded
            save_state(st)

    return {"pending": len(pending), "passed": len(passed), "skipped_already": len(passed) - len(todo),
            "applied": applied, "rejected": failed}


def selftest_appliers():
    """Offline verification of the appliers' actual landing behavior (a
separate ingress selftest covers validation only, never execution).
    Uses explicit, isolated test roots, never touching the real storage or
    provider home, and restores environment variables when done."""
    import tempfile
    ok, fail = 0, []

    def chk(name, cond):
        nonlocal ok
        if cond:
            ok += 1
        else:
            fail.append(name)

    keys = ("OC_PROJECTS_ROOT", "OC_MEMORY_ROOT", "OC_CURATED_MEMORY_ROOT",
            "OC_PROJECT_CORE", "OC_ALLOW_DECL_OVERRIDE")
    saved = {k: os.environ.get(k) for k in keys}
    with tempfile.TemporaryDirectory() as tmp:
        # Project/Goal/Area are center-owned citizens now.  This selftest used to
        # exercise their repo YAML stores directly; inject a tiny file-backed row
        # port so it still proves the bus facade without touching production
        # Object DB or the checked-in declarations.
        import contextlib
        import copy
        import shutil
        import yaml
        import domain.citizen as citizen
        from goal.model import Area, Goal
        from project.model import Project

        class _FixtureRows:
            def __init__(self, label, *, list_key=None, key="slug"):
                self.label, self.list_key, self.key = label, list_key, key

            def _document(self):
                if self.list_key:
                    return yaml.safe_load(open(self.label, encoding="utf-8")) or {}
                rows = []
                if os.path.isdir(self.label):
                    for name in sorted(os.listdir(self.label)):
                        if name.endswith(".yaml") and name != "labels.yaml":
                            rows.append(yaml.safe_load(open(
                                os.path.join(self.label, name), encoding="utf-8")) or {})
                return {"rows": rows}

            def rows(self):
                values = ((self._document().get(self.list_key) or []) if self.list_key
                          else self._document()["rows"])
                return [copy.deepcopy(row) for row in values]

            def get_row(self, key):
                return next((row for row in self.rows() if row.get(self.key) == key), None)

            def snapshot(self, key):
                return self.get_row(key)

            def lock(self, _key):
                return contextlib.nullcontext()

            def put_row(self, key, entry, expected=None):
                current = self.get_row(key)
                if expected is not None and (current or {}).get("revision") != expected:
                    from domain import ConflictError
                    raise ConflictError("fixture revision mismatch")
                if self.list_key:
                    document = self._document()
                    rows = [row for row in (document.get(self.list_key) or [])
                            if row.get(self.key) != key]
                    if entry is not None:
                        rows.append({self.key: key, **copy.deepcopy(entry)})
                    document[self.list_key] = rows
                    with open(self.label, "w", encoding="utf-8") as stream:
                        yaml.safe_dump(document, stream, allow_unicode=True, sort_keys=False)
                else:
                    path = os.path.join(self.label, "%s.yaml" % key)
                    if entry is None:
                        if os.path.isfile(path):
                            os.unlink(path)
                    else:
                        os.makedirs(self.label, exist_ok=True)
                        with open(path, "w", encoding="utf-8") as stream:
                            yaml.safe_dump({self.key: key, **copy.deepcopy(entry)}, stream,
                                           allow_unicode=True, sort_keys=False)
                return current is None and entry is not None

            def restore_row(self, key, entry):
                self.put_row(key, entry, expected=None)

        project_fixture = os.path.join(tmp, "project-core")
        goal_fixture = os.path.join(tmp, "goal-core")
        os.makedirs(project_fixture)
        os.makedirs(goal_fixture)
        area_fixture = os.path.join(goal_fixture, "areas.yaml")
        goal_file_fixture = os.path.join(goal_fixture, "goals.yaml")
        shutil.copy2(os.path.join(_repo.REPO, "goal", "core", "areas.yaml"), area_fixture)
        shutil.copy2(os.path.join(_repo.REPO, "goal", "core", "goals.yaml"), goal_file_fixture)

        def _add_custody(path, list_key, cls):
            document = yaml.safe_load(open(path, encoding="utf-8")) or {}
            for row in document.get(list_key) or []:
                row.setdefault("owner_ref", "principal://founder")
                row.setdefault("revision", 1)
                row.setdefault("created_at", "1970-01-01T00:00:00Z")
                row.setdefault("updated_at", "1970-01-01T00:00:00Z")
                if "context" in cls.__fields__:
                    row.setdefault("context", cls.__fields__["context"].get_default())
            with open(path, "w", encoding="utf-8") as stream:
                yaml.safe_dump(document, stream, allow_unicode=True, sort_keys=False)

        _add_custody(area_fixture, "areas", Area)
        _add_custody(goal_file_fixture, "goals", Goal)
        previous_impls = (Project.__store__._impl, Area.__store__._impl, Goal.__store__._impl)
        Project.__store__.bind(_FixtureRows(project_fixture))
        Area.__store__.bind(_FixtureRows(area_fixture, list_key="areas"))
        Goal.__store__.bind(_FixtureRows(goal_file_fixture, list_key="goals"))
        Project.__store__.impl.put_row("selftest-proj", {
            "title": "Selftest", "category": "lab", "area": "amplifier",
            "description": "Isolated applier fixture.", "exposure": "private",
            "goals": None, "members": None, "status": "active",
            "board": "selftest-proj", "division": None,
            "context": Project.__fields__["context"].get_default(),
            "owner_ref": "principal://founder", "revision": 1,
            "created_at": "1970-01-01T00:00:00Z",
            "updated_at": "1970-01-01T00:00:00Z",
        })
        previous_validate = citizen._run_validators
        previous_goal_rel, previous_area_rel = globals()["_GOAL_REL"], globals()["_AREA_REL"]
        globals()["_GOAL_REL"], globals()["_AREA_REL"] = goal_file_fixture, area_fixture
        for k in keys:
            os.environ.pop(k, None)
        os.environ["OC_PROJECTS_ROOT"] = os.path.join(tmp, "projects")
        os.environ["OC_MEMORY_ROOT"] = os.path.join(tmp, "memory")
        os.environ["OC_CURATED_MEMORY_ROOT"] = os.path.join(tmp, "provider-memory")
        try:
            import projects_registry as reg
            reg.write("selftest-proj", {})

            it_mem = {"id": "m-1", "target": "memory", "op": "upsert", "content": "selftest 内容",
                      "scope": "project", "slug": "selftest-proj", "title": None, "submitted_at": None}
            res_mem = _apply_memory(it_mem)
            # project memory uses an explicit test root; production is
            # addressed by the storage layer's own project-memory location
            mem_path = os.path.join(tmp, "memory", res_mem["file"])
            chk("memory 落地写入(中心 Memory 空间)", os.path.isfile(mem_path)
                and "selftest 内容" in open(mem_path, encoding="utf-8").read())

            # team writes the declaration source directly, replacing an
            # earlier recommendation-ledger design
            from team.model import Resource as _Res
            res_path = _Res.__store__.path
            res_before = open(res_path, encoding="utf-8").read()
            new_name = "selftest-pub-skill"
            it_team = {"id": "t-1", "target": "team", "op": "upsert", "scope": "resource",
                       "slug": new_name, "title": None,
                       # tier 0 is the base shared shelf, exempt from the
                       # orphan check, or having no binding at all would fail —
                       # exactly the class of case this gate exists to catch
                       "content": ("labels: {kind: skill, hand: '*', project: '*', "
                                   "division: engineering, tier: 0}\n"
                                   "description: 自检用技能条目(公网提交)\n"),
                       "submitted_at": "2026-07-26T00:00:00"}
            try:
                r1 = _apply_team(it_team)
                after = open(res_path, encoding="utf-8").read()
                chk("team resource 条目直接写进 capability catalog", r1["created"]
                    and f"- name: {new_name}\n" in after)
                chk("文件其余注释未被吃掉(yaml round-trip 会吃)",
                    "# team/core/catalog.yaml" in after
                    and after.count("#") >= res_before.count("#"))

                _apply_team({**it_team, "id": "t-2",
                             "content": "labels: {kind: skill, hand: '*', project: '*', "
                                        "division: engineering, tier: 0}\n"
                                        "description: 改过的描述\n"})
                chk("幂等 upsert:同名不重复追加",
                    open(res_path, encoding="utf-8").read().count(f"- name: {new_name}\n") == 1)
                chk("描述被更新", "改过的描述" in open(res_path, encoding="utf-8").read())

                # the single most important case: a failed validation rolls
                # back the whole file, never leaving a half-applied result
                snapshot_txt = open(res_path, encoding="utf-8").read()
                try:
                    _apply_team({**it_team, "id": "t-3", "slug": "selftest-bad-kind",
                                 "content": "labels: {kind: NOT-A-KIND, hand: '*', "
                                            "project: '*'}\ndescription: 非法 kind\n"})
                    chk("非法条目应被 validate_roster 拒", False)
                except ingress.Rejected:
                    chk("非法条目应被 validate_roster 拒", True)
                chk("拒绝后文件完整回滚(无半成品)",
                    open(res_path, encoding="utf-8").read() == snapshot_txt)

                for bad, why in [
                    ({**it_team, "id": "t-4", "content": "name: x\ndescription: y"},
                     "content 带 name 应拒"),
                    ({**it_team, "id": "t-5", "content": "labels: {kind: skill}"},
                     "缺 description 应拒"),
                ]:
                    try:
                        _apply_team(bad)
                        chk(why, False)
                    except ingress.Rejected:
                        chk(why, True)
            finally:
                with open(res_path, "w", encoding="utf-8") as f:
                    f.write(res_before)              # the selftest never leaves a trace
                g = os.path.join(_repo.REPO, "team", "ops", "views",
                                 "gen_roster.py")
                if os.path.isfile(g):
                    subprocess.run([sys.executable, g], capture_output=True,
                                   text=True, timeout=120)

            # Project/Goal/Area use injected fixture stores in this selftest.
            # Their production validators open the process-wide Object DB, so
            # keep validation local to the fixture from this point onward.
            # Team above deliberately runs its real validator to exercise
            # transactional rollback on an invalid catalog entry.
            citizen._run_validators = lambda _validators: None

            # the public side can create a project, matching functional parity
            core = _project_core_dir()
            new_slug = "selftest-new-proj"
            new_path = os.path.join(core, f"{new_slug}.yaml")
            if os.path.isfile(new_path):
                os.remove(new_path)
            it_proj = {"id": "p-1", "target": "project", "op": "upsert", "slug": new_slug,
                       "title": "Selftest New", "category": "lab", "division": "engineering",
                       "scope": "project", "content": "公网提交的路由面",
                       # invariant: a new project must belong to an active
                       # area — an unowned project is an attention black hole
                       "area": "amplifier",
                       "submitted_at": "2026-07-26T00:00:00"}
            try:
                res = _apply_project_intent(it_proj)
                chk("project 意图落到声明层(而非直写 hermes-home)",
                    res["created"] and os.path.isfile(new_path))
                import yaml as _y
                doc = _y.safe_load(open(new_path, encoding="utf-8"))
                chk("声明字段完整", doc["slug"] == new_slug and doc["category"] == "lab"
                    and doc["description"] == "公网提交的路由面")
                chk("新建一律 private(公网不得自己出境)", doc["exposure"] == "private")

                # a one-way door: once the private side flips exposure to
                # public, the public side must never be able to flip it back
                doc["exposure"] = "public"
                with open(new_path, "w", encoding="utf-8") as f:
                    _y.safe_dump(doc, f, allow_unicode=True, sort_keys=False)
                _apply_project_intent({**it_proj, "id": "p-2", "content": "改了描述"})
                doc2 = _y.safe_load(open(new_path, encoding="utf-8"))
                chk("幂等 upsert:描述更新", doc2["description"] == "改了描述")
                chk("exposure 不被公网意图覆写(单向门)", doc2["exposure"] == "public")

                chk("建完项目后 memory 能写(顺序要求而非功能限制)",
                    _apply_memory({"id": "m-2", "target": "memory", "op": "upsert",
                                   "content": "新项目的记忆", "scope": "project",
                                   "slug": new_slug, "title": None,
                                   "submitted_at": None}) is not None)

                bad_cat = {**it_proj, "id": "p-3", "slug": "selftest-badcat",
                           "category": "nonexistent"}
                category_result = _apply_project_intent(bad_cat)
                chk("category 是开放字符串(不伪装成已不存在的 schema 闭集)",
                    category_result.get("created"))

                # an unowned project is blocked right at the entry point,
                # never left for CI to catch later
                try:
                    _apply_project_intent({**it_proj, "id": "p-4", "slug": "selftest-orphan",
                                    "area": None})
                    chk("新建项目缺 area 应拒(无主项目 = 注意力黑洞)", False)
                except ingress.Rejected:
                    chk("新建项目缺 area 应拒(无主项目 = 注意力黑洞)", True)
                try:
                    _apply_project_intent({**it_proj, "id": "p-5", "slug": "selftest-badarea",
                                    "area": "no-such-area"})
                    chk("area 不在 active 闭集应拒", False)
                except ingress.Rejected:
                    chk("area 不在 active 闭集应拒", True)
                try:
                    _apply_project_intent({**it_proj, "id": "p-6", "slug": "selftest-badgoal",
                                    "goals": ["no-such-goal"]})
                    chk("goals 不在 active 闭集应拒", False)
                except ingress.Rejected:
                    chk("goals 不在 active 闭集应拒", True)
            finally:
                for p in (new_path,
                          os.path.join(core, "selftest-badcat.yaml"),
                          os.path.join(core, "selftest-orphan.yaml"),
                          os.path.join(core, "selftest-badarea.yaml"),
                          os.path.join(core, "selftest-badgoal.yaml")):
                    if os.path.isfile(p):
                        os.remove(p)
                subprocess.run([sys.executable,
                                os.path.join(_repo.REPO, "project", "views",
                                             "gen_projects.py")],
                               capture_output=True, text=True, timeout=60)

            # goal is a third declaration table. This group of cases guards
            # two security properties, not functionality: no tool may write
            # budget/status (a metric must not be changeable by the party
            # being measured), and a failed validation rolls back the
            # whole file at the byte level, never leaving a half-applied result
            goals_path = os.path.join(_repo.REPO, _GOAL_REL)
            if os.path.isfile(goals_path):
                goals_before = open(goals_path, encoding="utf-8").read()
                try:
                    g_ok = _apply_goal_intent({"id": "g-1", "target": "goal", "op": "upsert",
                                               "slug": "selftest-goal", "area": "amplifier",
                                               "content": "自检建的目标,理由至少十个字用于过 minLength。",
                                               "title": "自检目标", "horizon": None,
                                               "success": None, "submitted_at": None})
                    chk("goal 新建落地", g_ok.get("ok") and g_ok.get("created"))
                    # ownership must be singular — a goal with no area
                    # counts toward no area's share at all, effectively invisible
                    chk("goal 归属领域落地(0076)", g_ok.get("area") == "amplifier")
                    try:
                        _apply_goal_intent({"id": "g-1b", "target": "goal", "op": "upsert",
                                            "slug": "selftest-goal-2",
                                            # this reason string must itself
                                            # be valid (long enough), or the
                                            # assertion could pass simply
                                            # because the why field was too
                                            # short, while it claims to be
                                            # testing an unrecognized area —
                                            # a false green
                                            "content": "十个字以上的理由,用于让本条只因 area 被拒。",
                                            "area": "no-such-area"})
                        chk("goal 的 area 不在闭集应拒", False)
                    except _REJECTED:
                        chk("goal 的 area 不在闭集应拒", True)

                    # this assertion's shape changed without changing what
                    # it guards. The old model raised in the applier as
                    # defense in depth against an extra budget/status key;
                    # the new model excludes those two fields from the
                    # method signature entirely, so an extra key simply
                    # has nowhere to bind, and the existing value is left
                    # untouched on write. So the correct assertion changed
                    # from "should raise" to "the value wasn't changed" —
                    # the latter is stronger, since it targets what we
                    # actually care about (the value) rather than an
                    # intermediate symptom (whether it raised)
                    for k, bad in (("budget", 99), ("status", "done")):
                        _apply_goal_intent({"id": "g-2", "target": "goal", "op": "upsert",
                                            "slug": "selftest-goal",
                                            "content": "十个字以上的理由,本条应当写入成功。", k: bad})
                        row = next((r for r in _goal_rows() if r.get("slug") == "selftest-goal"),
                                   {})
                        chk(f"goal 的 {k} 任何工具不可写(值未被改动)", row.get(k) != bad)

                    # a failed validation rolls back at the byte level (an
                    # illegal horizon format is caught by the model's own
                    # field decorator; the old schema file has since been removed)
                    pre = open(goals_path, encoding="utf-8").read()
                    try:
                        _apply_goal_intent({"id": "g-3", "target": "goal", "op": "upsert",
                                            "slug": "selftest-goal",
                                            "content": "十个字以上的理由,自检用的合格理由。",
                                            "horizon": "not-a-date"})
                        chk("goal 校验红则整文件回滚",
                            open(goals_path, encoding="utf-8").read() == pre)
                    except _REJECTED:
                        chk("goal 校验红则整文件回滚",
                            open(goals_path, encoding="utf-8").read() == pre)
                finally:
                    with open(goals_path, "w", encoding="utf-8") as f:
                        f.write(goals_before)          # the selftest leaves no trace
                    subprocess.run([sys.executable,
                                    os.path.join(_repo.REPO, "goal", "views",
                                                 "gen_goals.py")],
                                   capture_output=True, text=True, timeout=60)
                chk("goal 自检后 goals.yaml 字节级还原",
                    open(goals_path, encoding="utf-8").read() == goals_before)

            # area is the source of truth for quota — the Goodhart defense
            # moved here from goal
            areas_path = os.path.join(_repo.REPO, _AREA_REL)
            if os.path.isfile(areas_path):
                areas_before = open(areas_path, encoding="utf-8").read()
                try:
                    a_ok = _apply_area_intent({"id": "a-1", "target": "area", "op": "upsert",
                                               "slug": "selftest-area",
                                               "content": "自检建的领域,理由至少十个字用于过 minLength。",
                                               "title": "自检领域", "standard": None,
                                               "objects": None, "submitted_at": None})
                    chk("area 新建落地", a_ok.get("ok") and a_ok.get("created"))
                    # a newly created area is always an empty shell — no
                    # quota, no mismatch contribution, and can't yet take a project
                    chk("area 新建 budget=0(空壳,不占配额)", a_ok.get("budget") == 0)
                    chk("area 新建 status=paused(接不了项目)", a_ok.get("status") == "paused")

                    # same as goal: the assertion shape follows the same
                    # founder-only change to "value unchanged" (see above).
                    # This is the single most important line in the
                    # Goodhart defense — budget is the denominator the
                    # learner is measured against
                    for k, bad in (("budget", 99), ("status", "active")):
                        _apply_area_intent({"id": "a-2", "target": "area", "op": "upsert",
                                            "slug": "selftest-area",
                                            "content": "十个字以上的理由,自检用的合格理由。", k: bad})
                        row = next((r for r in _area_rows() if r.get("slug") == "selftest-area"),
                                   {})
                        chk(f"area 的 {k} 任何工具不可写(Goodhart · 值未被改动)",
                            row.get(k) != bad)

                    # a failed validation rolls back at the byte level (an
                    # illegal object name is caught by the model's own
                    # field decorator; the old schema file has since been removed)
                    pre_a = open(areas_path, encoding="utf-8").read()
                    try:
                        _apply_area_intent({"id": "a-3", "target": "area", "op": "upsert",
                                            "slug": "selftest-area",
                                            "content": "十个字以上的理由,自检用的合格理由。",
                                            "objects": ["bad name"]})
                        chk("area 校验红则整文件回滚",
                            open(areas_path, encoding="utf-8").read() == pre_a)
                    except _REJECTED:
                        chk("area 校验红则整文件回滚",
                            open(areas_path, encoding="utf-8").read() == pre_a)
                finally:
                    with open(areas_path, "w", encoding="utf-8") as f:
                        f.write(areas_before)          # the selftest leaves no trace
                    subprocess.run([sys.executable,
                                    os.path.join(_repo.REPO, "goal", "views",
                                                 "gen_goals.py")],
                                   capture_output=True, text=True, timeout=60)
                chk("area 自检后 areas.yaml 字节级还原",
                    open(areas_path, encoding="utf-8").read() == areas_before)
        finally:
            Project.__store__._impl, Area.__store__._impl, Goal.__store__._impl = previous_impls
            citizen._run_validators = previous_validate
            globals()["_GOAL_REL"], globals()["_AREA_REL"] = previous_goal_rel, previous_area_rel
            for k, v in saved.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v

    print(f"apply appliers selftest: {ok} 过 · {len(fail)} 败")
    for f in fail:
        print(f"  ✗ {f}")
    return not fail


def main(argv=None):
    ap = argparse.ArgumentParser(description="OPC Cockpit 意图流 applier(M1b)")
    ap.add_argument("--bus", default=DEFAULT_BUS)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)

    if a.selftest:
        return 0 if (ingress.selftest() and selftest_appliers()) else 1

    res = run(a.bus, dry_run=a.dry_run)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    if res["rejected"]:
        print(f"\n⚠ {len(res['rejected'])} 条被拒(已留痕到 {STATE})", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
