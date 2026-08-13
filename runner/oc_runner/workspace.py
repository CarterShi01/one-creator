"""Per-Card workspace isolation for unattended code execution."""

from __future__ import annotations

from dataclasses import dataclass
import os
import re
import subprocess

from .driver import DriverUnavailable


_SAFE_ID = re.compile(r"[^A-Za-z0-9_.-]+")


@dataclass(frozen=True)
class Workspace:
    path: str
    base: str
    isolation: str
    created: bool = False


def _run(args, cwd=None):
    try:
        completed = subprocess.run(args, cwd=cwd, capture_output=True, text=True,
                                   timeout=30, check=False)
    except (OSError, subprocess.SubprocessError) as error:
        raise DriverUnavailable("workspace command failed:%s" % type(error).__name__) from error
    if completed.returncode != 0:
        message = (completed.stderr or completed.stdout or "exit %s" % completed.returncode).strip()
        raise DriverUnavailable("workspace command rejected:%s" % message[:300])
    return completed.stdout.strip()


def _within(path, parent):
    try:
        return os.path.commonpath([os.path.realpath(path), os.path.realpath(parent)]) == os.path.realpath(parent)
    except ValueError:
        return False


class WorkspaceManager:
    def __init__(self, cfg):
        self.cfg = cfg
        options = cfg.get("workspace") or {}
        self.isolation = str(options.get("isolation") or "worktree")
        self.root = os.path.abspath(os.path.expanduser(
            options.get("root") or "~/.oc/workspaces"))
        self.allow_dirty_source = bool(options.get("allow_dirty_source", False))
        self.allow_shared = bool(options.get("allow_shared", False))

    def preflight(self, base_workdir):
        """Validate isolation policy without creating a worktree or side effect."""
        base = os.path.abspath(os.path.expanduser(base_workdir))
        if self.isolation in {"none", "shared"}:
            if not self.allow_shared:
                raise DriverUnavailable(
                    "shared workspace denied; set workspace.allow_shared=true explicitly")
            if not os.path.isdir(base):
                raise DriverUnavailable("configured workdir is missing")
            return base
        if self.isolation != "worktree":
            raise DriverUnavailable("unsupported workspace isolation:%s" % self.isolation)

        top = _run(["git", "rev-parse", "--show-toplevel"], cwd=base)
        top = os.path.realpath(top)
        if not _within(base, top):
            raise DriverUnavailable("configured workdir is outside git root")
        if not self.allow_dirty_source:
            dirty = _run(["git", "status", "--porcelain", "--untracked-files=no"], cwd=top)
            if dirty:
                raise DriverUnavailable("source worktree is dirty; commit/stash or explicitly allow it")
        return top

    def target_for(self, card):
        """Return the deterministic managed path for one execution/Card."""
        execution_id = _SAFE_ID.sub("_", str(card.get("execution_id") or "execution"))[:96]
        card_id = _SAFE_ID.sub("_", str(card.get("id") or "card"))[:64]
        target = os.path.join(self.root, "%s-%s" % (execution_id, card_id))
        if not _within(target, self.root):
            raise DriverUnavailable("workspace target escaped managed root")
        return target

    def prepare(self, card, base_workdir):
        base = os.path.abspath(os.path.expanduser(base_workdir))
        top = self.preflight(base)
        if self.isolation in {"none", "shared"}:
            return Workspace(base, base, "shared", False)

        prior = card.get("_checkpoint") if isinstance(card.get("_checkpoint"), dict) else {}
        prior_handle = prior.get("external_handle") if isinstance(prior.get("external_handle"), dict) else {}
        prior_path = str(prior_handle.get("workspace") or "")
        if prior_path and _within(prior_path, self.root) and os.path.isdir(prior_path):
            return Workspace(os.path.realpath(prior_path), top, "worktree", False)

        target = self.target_for(card)
        os.makedirs(self.root, mode=0o700, exist_ok=True)
        if os.path.exists(target):
            raise DriverUnavailable("workspace path exists but is not a recoverable checkpoint:%s" % target)
        _run(["git", "worktree", "add", "--detach", target, "HEAD"], cwd=top)
        return Workspace(os.path.realpath(target), top, "worktree", True)

    def release(self, workspace, outcome=None):
        # Workspaces are retained by default as execution evidence and for cold
        # recovery.  Cleanup is an explicit maintenance operation; never force
        # delete an Agent's uncommitted files during normal Runner shutdown.
        return {"retained": bool(workspace), "path": workspace.path if workspace else None,
                "outcome": (outcome or {}).get("sig") if isinstance(outcome, dict) else None}


__all__ = ["Workspace", "WorkspaceManager"]
