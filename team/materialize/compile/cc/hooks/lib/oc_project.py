#!/usr/bin/env python3
"""The single, anchor-driven criterion for "is this an OC project" plus "what is its
slug".

Every hand-side hook and gate shares this one implementation. opt-in truth is the
anchor existing (or an explicit env override): an `.oc/project` anchor or a
non-empty `OC_PROJECT` means it is an OC project and the slug comes from it;
neither present means it is not, the slug is empty, and gates hard-silence or
deny.

Never falls back to git-remote or basename — that is brain-side registry
resolution, not a hand-side opt-in criterion. Falling back here would let an
onboarded directory's name collide with an already-onboarded slug, misfiring
hooks and leaking someone else's squad. The hand-side criterion recognizes only
an explicit anchor or explicit env.
"""
import os

# The only anchor is `.oc/project` (a directory, containing one line: the slug).
# The old flat `.oc-project` is retired and no longer read.
_ANCHOR = os.path.join(".oc", "project")


def _read_anchor(d):
    """Read the anchor: the first non-empty, non-comment line is the slug. Absent
    returns ""."""
    try:
        with open(os.path.join(d, _ANCHOR), encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#"):
                    return line
    except OSError:
        pass
    return ""


def oc_slug(cwd=None):
    """The OC project slug: env override, then the anchor, then "" (empty means not an
    OC project). No git-remote or basename fallback."""
    env = os.environ.get("OC_PROJECT", "").strip()
    if env:
        return env
    d = (cwd or os.getcwd()).rstrip("/") or "/"
    return _read_anchor(d)


def is_oc_project(cwd=None):
    """Whether this is an OC project: an anchor or explicit env, i.e. oc_slug is
    non-empty."""
    return bool(oc_slug(cwd))


def oc_dir(slug, cwd=None):
    """The current directory's `.oc/`, only when its anchor equals the slug — an env
    override must not write into a different project's `.oc/`. Per-project OC
    caches live under `<repo>/.oc/`, disposable and regenerated from the brain.
    Returns the path, or None when there is no matching anchor, so a caller skips
    rather than breaking anything. The same criterion as squad_gate/squad-sync."""
    base = (cwd or os.getcwd()).rstrip("/") or "/"
    return os.path.join(base, ".oc") if (slug and _read_anchor(base) == slug) else None
