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

It runs on a copy: `OC_PROJECT_CORE` is redirected to a temporary copy of
`project/core/`, deleted in `finally`, and one of the assertions checks that the
real declaration source is untouched.

stdlib + PyYAML.
"""
import os
import shutil
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if REPO not in sys.path:
    sys.path.insert(0, REPO)

OK = []
PROBE = "oc-e2e-demo"


def chk(label, cond, got=None):
    print(("  ✓ " if cond else "  ✗ ") + label + ("" if cond else "\n      got: %r" % (got,)))
    OK.append(bool(cond))


def main():
    real = os.path.join(REPO, "project", "core", "%s.yaml" % PROBE)
    with open(real, encoding="utf-8") as stream:
        before = stream.read()

    root = tempfile.mkdtemp(prefix="oc-lifecycle-")
    try:
        shutil.copytree(os.path.join(REPO, "project", "core"), os.path.join(root, "core"))
        os.environ["OC_PROJECT_CORE"] = os.path.join(root, "core")
        os.environ["OC_ALLOW_DECL_OVERRIDE"] = "1"

        from domain.citizen import CitizenError                       # noqa: PLC0415
        from project.manager import ProjectManager                    # noqa: PLC0415
        from project.model import Project                             # noqa: PLC0415
        manager = ProjectManager()

        print("── 起点 ────────────────────────────────────────────────────")
        chk("① 存量五个全是 active(回填过,不是靠默认值)",
            len(Project.keys(status="active")) == len(Project.keys()),
            (Project.keys(status="active"), Project.keys()))

        print("── active ⇄ paused:可逆 ───────────────────────────────────")
        manager.invoke("project_pause", PROBE)
        chk("② pause 落地", Project.get(PROBE).status == "paused")
        chk("② 暂停的项目**退出闭集**(暂停的意思就是别往里放新东西)",
            "project://%s" % PROBE not in Project.refs(), sorted(Project.refs()))
        chk("② 但档案视图仍看得见 —— 退场不是删除",
            "project://%s" % PROBE in Project.refs(include_retired=True))
        manager.invoke("project_resume", PROBE)
        chk("③ resume 回得来,且重新进闭集",
            Project.get(PROBE).status == "active"
            and "project://%s" % PROBE in Project.refs())

        print("── archived:不可逆 ───────────────────────────────────────")
        manager.invoke("project_archive", PROBE)
        chk("④ archive 落地并退出闭集",
            Project.get(PROBE).status == "archived"
            and "project://%s" % PROBE not in Project.refs())
        try:
            manager.invoke("project_resume", PROBE)
            chk("⑤ archived **回不来**", False, "居然回来了")
        except CitizenError:
            chk("⑤ archived **回不来** —— `from_` 闸挡着,不靠人记得", True)
        try:
            manager.invoke("project_pause", PROBE)
            chk("⑤ archived 也不能 pause", False, "居然能")
        except CitizenError:
            chk("⑤ archived 也不能 pause(终态就是终态)", True)

        print("── status 只有 transition 能写 ────────────────────────────")
        manager.invoke("project_upsert", PROBE, "改一句描述")
        chk("⑥ `project_upsert` 改不了 status(transition_only)",
            Project.get(PROBE).status == "archived", Project.get(PROBE).status)
        chk("⑥ 而它确实写成功了(改的是别的字段)",
            Project.get(PROBE).description == "改一句描述")
    finally:
        os.environ.pop("OC_PROJECT_CORE", None)
        os.environ.pop("OC_ALLOW_DECL_OVERRIDE", None)
        shutil.rmtree(root, ignore_errors=True)

    with open(real, encoding="utf-8") as stream:
        chk("⑦ 真声明源零改动(全程在副本上跑)", stream.read() == before)

    print("\nproject lifecycle selftest: %d 过 · %d 败" % (sum(OK), len(OK) - sum(OK)))
    return all(OK)


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
