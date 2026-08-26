"""Who is reporting: this machine, this seat, and the project it is sitting in.

Three rules, each of which exists because its opposite produces a plausible lie:

  · the machine name comes from installation, not from the hostname alone — two
    laptops called `mbp` would otherwise share one row and overwrite each other
  · the project comes from the `.oc/project` anchor and nowhere else, through the
    one policy module the repository owns (vendored into this component at build
    time); a directory-name guess binds a session to the wrong project's state
  · a session id, when the caller can supply one, becomes part of the seat id, so
    two concurrent sessions on one machine are two seats rather than one row they
    take turns overwriting
"""

import json
import os
import platform
import re
import sys


_SLUG = re.compile(r"[^a-z0-9._-]+")


def config():
    """Installation-time facts, written by `oc activity install`."""
    path = os.path.join(_home(), "config.json")
    try:
        with open(path, encoding="utf-8") as stream:
            return json.load(stream) or {}
    except (OSError, ValueError):
        return {}


def _home():
    return os.path.expanduser(os.environ.get("OC_ACTIVITY_HOME") or "~/.oc/client/components/activity")


def machine():
    """This machine's slug: explicit configuration first, hostname as a fallback."""
    explicit = (os.environ.get("OC_MACHINE") or config().get("machine") or "").strip()
    if explicit:
        return _slugify(explicit)
    return _slugify(platform.node() or "unknown-host")


def machine_ref():
    """`machine://<name>` when this machine is a declared one, else empty.

    Empty rather than invented: an undeclared machine is a real situation (a new
    laptop, a colleague's box), and the panorama reports it as undeclared. Minting
    a ref for it would make it indistinguishable from one Infra actually declares.
    """
    declared = (os.environ.get("OC_MACHINE_REF") or config().get("machine_ref") or "").strip()
    return declared if declared.startswith("machine://") else ""


def engine():
    """Which hand this seat is: `claude-code`, `codex`, or unknown."""
    explicit = (os.environ.get("OC_ENGINE") or os.environ.get("OC_HAND") or "").strip().lower()
    if explicit in ("cc", "claude", "claude-code"):
        return "claude-code"
    if explicit in ("codex",):
        return "codex"
    if os.environ.get("CLAUDE_CODE_ENTRYPOINT") or os.environ.get("CLAUDECODE"):
        return "claude-code"
    if os.environ.get("CODEX_HOME"):
        return "codex"
    return "unknown"


def hand_ref():
    """`hand://<seat>`, from installation. Empty when this seat is not declared."""
    declared = (os.environ.get("OC_HAND_REF") or config().get("hand_ref") or "").strip()
    return declared if declared.startswith("hand://") else ""


def node_id(session_id=None):
    """A stable id for this seat: `<machine>:<engine>[:<session>]`."""
    parts = [machine(), engine()]
    session = _slugify(str(session_id or "").strip())[:40]
    if session:
        parts.append(session)
    return ":".join(part for part in parts if part)


def project(cwd=None):
    """The project slug from the `.oc/project` anchor, or empty outside one.

    Delegates to `distribution/lifecycle/policy/oc_project.py`, which already
    refuses every heuristic fallback. A second implementation here would be a
    second answer to "which project is this", and the wrong one binds a session
    to another project's memory.
    """
    module = _anchor_module()
    if module is None:
        return ""
    try:
        return str(module.oc_slug(cwd or os.getcwd()) or "")
    except Exception:                       # noqa: BLE001 -- no anchor is not an error
        return ""


def _anchor_module():
    """Locate the shared anchor policy: vendored beside this file, else in a checkout.

    The installed component ships its own copy (the packaging step vendors it),
    so the first candidate always hits in production. The repository path is for
    running out of a checkout. There is deliberately no third fallback and no
    inline reimplementation — a probe that cannot read the anchor must report no
    project, never guess one from the directory name.
    """
    here = os.path.dirname(os.path.abspath(__file__))
    repo = os.path.dirname(os.path.dirname(here))
    candidates = [here,
                  os.path.join(repo, "distribution", "lifecycle", "policy")]
    for directory in candidates:
        if os.path.isfile(os.path.join(directory, "oc_project.py")):
            if directory not in sys.path:
                sys.path.insert(0, directory)
            try:
                import oc_project
                return oc_project
            except Exception:               # noqa: BLE001
                return None
    return None


def _slugify(value):
    return _SLUG.sub("-", str(value or "").strip().lower()).strip("-")


__all__ = ["config", "engine", "hand_ref", "machine", "machine_ref", "node_id",
           "project"]
