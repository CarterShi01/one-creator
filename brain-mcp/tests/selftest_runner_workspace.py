#!/usr/bin/env python3
"""Offline workspace isolation and fail-closed policy checks."""

import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "runner"))

from oc_runner.driver import DriverUnavailable  # noqa: E402
from oc_runner.workspace import WorkspaceManager  # noqa: E402


checks = []


def check(name, condition, detail=""):
    checks.append(bool(condition))
    print(("✅" if condition else "❌"), name, (" — " + str(detail)) if detail else "")


def command(args, cwd):
    subprocess.run(args, cwd=cwd, check=True, capture_output=True, text=True)


def main():
    tmp = tempfile.mkdtemp(prefix="oc-runner-workspace-")
    repo = os.path.join(tmp, "repo")
    managed = os.path.join(tmp, "managed")
    os.makedirs(repo)
    try:
        command(["git", "init", "-q"], repo)
        command(["git", "config", "user.email", "runner@example.invalid"], repo)
        command(["git", "config", "user.name", "Runner Test"], repo)
        path = os.path.join(repo, "README")
        with open(path, "w", encoding="utf-8") as stream:
            stream.write("base\n")
        command(["git", "add", "README"], repo)
        command(["git", "commit", "-qm", "base"], repo)

        cfg = {"workspace": {"isolation": "worktree", "root": managed}}
        manager = WorkspaceManager(cfg)
        card = {"id": "t/unsafe", "execution_id": "exec_1"}
        target_1 = manager.target_for(card)
        target_2 = manager.target_for({"id": "t/unsafe", "execution_id": "exec_2"})
        check("execution_id 派生不同 workspace 路径",
              target_1 != target_2 and "exec_1" in target_1 and "exec_2" in target_2,
              (target_1, target_2))
        ws = manager.prepare(card, repo)
        check("每卡创建受管 detached worktree", ws.created and ws.path.startswith(managed)
              and os.path.isfile(os.path.join(ws.path, "README")), ws)
        check("执行目录不是共享 source checkout", os.path.realpath(ws.path) != os.path.realpath(repo))

        recovered_card = {"id": "t/unsafe", "execution_id": "exec_1",
                          "_checkpoint": {"external_handle": {"workspace": ws.path}}}
        recovered = manager.prepare(recovered_card, repo)
        check("重启按 checkpoint 复用同一 worktree,不复制执行",
              recovered.path == ws.path and not recovered.created, recovered)

        with open(path, "a", encoding="utf-8") as stream:
            stream.write("dirty\n")
        try:
            WorkspaceManager(cfg).prepare({"id": "t2", "execution_id": "exec_2"}, repo)
            dirty_denied = False
        except DriverUnavailable as error:
            dirty_denied = "dirty" in str(error)
        check("source checkout 有 tracked 脏改动时 fail-closed", dirty_denied)

        try:
            WorkspaceManager({"workspace": {"isolation": "shared"}}).prepare(card, repo)
            shared_denied = False
        except DriverUnavailable:
            shared_denied = True
        check("共享目录必须显式 allow_shared 才能启用", shared_denied)
        shared = WorkspaceManager({"workspace": {"isolation": "shared", "allow_shared": True}})
        check("显式风险接受后才返回共享目录", shared.prepare(card, repo).path == os.path.realpath(repo))
    finally:
        # Test-owned temp root only.  Worktree metadata lives under the same
        # disposable repo; removing the whole isolated fixture is recoverable.
        shutil.rmtree(tmp, ignore_errors=True)

    ok = sum(checks)
    print("\n== %d/%d checks passed ==" % (ok, len(checks)))
    return 0 if ok == len(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
