#!/usr/bin/env python3
"""Behavioural gate over the Project exit axis.

    python3 project/project-ops/selftest_lifecycle.py

Three transitions and one discipline:

    active ⇄ paused           reversible — "not for now"
    active|paused → archived  irreversible — an exit state is not a deletion, but
                              there is no way back
    the closed set takes active only — it is the option set an agent chooses from,
                              not an archive for a person to browse

The one that matters most: `archived` having no way back is held by the base's
`from_` gate, not by anyone remembering. A reversible terminal state is not
terminal.

It runs against in-memory implementations of the injected Project/Area/Goal
stores, seeded from the repo declarations.  The production Object DB and the repo
declarations are both read-only throughout the test.

stdlib + PyYAML.
"""
import contextlib
import copy
import os
import sys

import yaml

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if REPO not in sys.path:
    sys.path.insert(0, REPO)

OK = []
PROBE = "oc-e2e-demo"


class _MemRows:
    """Minimal CAS-capable implementation of the InjectedStore rows contract."""

    label = "selftest://project-lifecycle"

    def __init__(self, rows, key="slug"):
        self.key = key
        self.data = {row[key]: copy.deepcopy(row) for row in rows}

    def rows(self):
        return [copy.deepcopy(self.data[key]) for key in sorted(self.data)]

    def get_row(self, key):
        row = self.data.get(key)
        return copy.deepcopy(row) if row is not None else None

    def snapshot(self, key):
        return self.get_row(key)

    def put_row(self, key, entry, expected=None):
        current = self.data.get(key)
        actual = current.get("revision") if current else None
        # expected=None is also the InjectedStore rollback contract: restore the
        # pre-write snapshot unconditionally after a failed post-write validator.
        if current is not None and expected is not None and expected != actual:
            from domain import ConflictError
            raise ConflictError("%s revision is %r, expected %r" %
                                (key, actual, expected))
        if entry is None:
            self.data.pop(key, None)
        else:
            replacement = copy.deepcopy(entry)
            replacement[self.key] = key
            self.data[key] = replacement

    def lock(self, _key):
        return contextlib.nullcontext()


def _load_list(path, key):
    with open(path, encoding="utf-8") as stream:
        return list((yaml.safe_load(stream) or {}).get(key) or [])


def _custody(row, *, context=None):
    out = dict(row)
    if context is not None:
        out.setdefault("context", copy.deepcopy(context))
    out.setdefault("owner_ref", "principal://founder")
    out.setdefault("revision", 1)
    out.setdefault("created_at", "1970-01-01T00:00:00Z")
    out.setdefault("updated_at", "1970-01-01T00:00:00Z")
    return out


def chk(label, cond, got=None):
    print(("  ✓ " if cond else "  ✗ ") + label + ("" if cond else "\n      got: %r" % (got,)))
    OK.append(bool(cond))


def main():
    real = os.path.join(REPO, "project", "core", "%s.yaml" % PROBE)
    with open(real, encoding="utf-8") as stream:
        before = stream.read()

    from goal.model import Area, Goal                              # noqa: PLC0415
    from project.manager import ProjectManager                    # noqa: PLC0415
    from project.model import Project                             # noqa: PLC0415

    areas = [_custody(row) for row in
             _load_list(os.path.join(REPO, "goal", "core", "areas.yaml"), "areas")]
    goals = [_custody(row, context=Goal.__fields__["context"].get_default()) for row in
             _load_list(os.path.join(REPO, "goal", "core", "goals.yaml"), "goals")]
    projects = []
    for filename in sorted(os.listdir(os.path.join(REPO, "project", "core"))):
        if not filename.endswith(".yaml") or filename == "labels.yaml":
            continue
        with open(os.path.join(REPO, "project", "core", filename), encoding="utf-8") as stream:
            projects.append(_custody(yaml.safe_load(stream) or {},
                                     context=Project.__fields__["context"].get_default()))

    import domain.citizen as citizen                                # noqa: PLC0415

    stores = (Project.__store__, Area.__store__, Goal.__store__)
    previous = tuple(store._impl for store in stores)
    previous_validator = citizen._run_validators
    try:
        Project.__store__.bind(_MemRows(projects))
        Area.__store__.bind(_MemRows(areas))
        Goal.__store__.bind(_MemRows(goals))
        from domain.citizen import CitizenError                       # noqa: PLC0415

        # Production validators reopen the central Object DB in a subprocess.
        # This behavioral selftest owns an isolated in-memory composition root,
        # so run the same Project invariant gate against that root in-process.
        def validate_in_memory(validators):
            if not validators:
                return
            errors = Project.check_all()
            if errors:
                raise CitizenError("in-memory Project validation failed: %s" %
                                   "; ".join(errors))

        citizen._run_validators = validate_in_memory
        manager = ProjectManager()

        print("── 起点 ────────────────────────────────────────────────────")
        chk("① 活项目显式 active，历史 tombstone 显式 archived",
            len(Project.keys(status="active")) == len(Project.keys()) - 1
            and Project.get("notebook-manager").status == "archived",
            (Project.keys(status="active"), Project.keys()))

        print("── active ⇄ paused:可逆 ───────────────────────────────────")
        manager.invoke("project_pause", PROBE,
                       expected_revision=Project.get(PROBE).revision)
        chk("② pause 落地", Project.get(PROBE).status == "paused")
        chk("② 暂停的项目**退出闭集**(暂停的意思就是别往里放新东西)",
            "project://%s" % PROBE not in Project.refs(), sorted(Project.refs()))
        chk("② 但档案视图仍看得见 —— 退场不是删除",
            "project://%s" % PROBE in Project.refs(include_retired=True))
        manager.invoke("project_resume", PROBE,
                       expected_revision=Project.get(PROBE).revision)
        chk("③ resume 回得来,且重新进闭集",
            Project.get(PROBE).status == "active"
            and "project://%s" % PROBE in Project.refs())

        print("── archived:不可逆 ───────────────────────────────────────")
        manager.invoke("project_archive", PROBE,
                       expected_revision=Project.get(PROBE).revision)
        chk("④ archive 落地并退出闭集",
            Project.get(PROBE).status == "archived"
            and "project://%s" % PROBE not in Project.refs())
        try:
            manager.invoke("project_resume", PROBE,
                           expected_revision=Project.get(PROBE).revision)
            chk("⑤ archived **回不来**", False, "居然回来了")
        except CitizenError:
            chk("⑤ archived **回不来** —— `from_` 闸挡着,不靠人记得", True)
        try:
            manager.invoke("project_pause", PROBE,
                           expected_revision=Project.get(PROBE).revision)
            chk("⑤ archived 也不能 pause", False, "居然能")
        except CitizenError:
            chk("⑤ archived 也不能 pause(终态就是终态)", True)

        print("── status 只有 transition 能写 ────────────────────────────")
        manager.invoke("project_upsert", PROBE, "改一句描述",
                       expected_revision=Project.get(PROBE).revision)
        chk("⑥ `project_upsert` 改不了 status(transition_only)",
            Project.get(PROBE).status == "archived", Project.get(PROBE).status)
        chk("⑥ 而它确实写成功了(改的是别的字段)",
            Project.get(PROBE).description == "改一句描述")
    finally:
        citizen._run_validators = previous_validator
        for store, impl in zip(stores, previous):
            store._impl = impl

    with open(real, encoding="utf-8") as stream:
        chk("⑦ 真声明源零改动(全程在内存 Store 上跑)", stream.read() == before)

    print("\nproject lifecycle selftest: %d 过 · %d 败" % (sum(OK), len(OK) - sum(OK)))
    return all(OK)


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
