"""brain-mcp · learning reflux -- closes the loop, feeding learning back
into the brain while the mouth is still on the hand (and keeping it
portable).

Hermes, Claude Code, and Codex all produce conclusions worth reusing
across tasks; if each kept them only in its own hand-local memory,
they'd be locked inside that Provider. This module flows curated
learning back through Brain into Storage's `project.memory`, where a
standing Hermes Provider later triggers optional Role/skill curation on
a schedule. Hermes here is the hand executing scheduled reflection, not
the authority over Memory or Team. There are two paths:

  1. DETERMINISTIC deposit (always on -- the hand-side reconstruction of
     the "active persistence" half of background review): at the end of
     a session, CC writes high-value conclusions that would change
     future cross-task decisions into **project memory** via brain-mcp
     (Storage `project.memory`, git-backed and portable), and queues them
     into a weekly "pending replay" digest.
     -- Reuses memory_tools.write(); never touches the human-curated
     MEMORY.md/USER.md.

  2. Skill self-evolution (reflux v2, weekly): **this module only
     handles deposit and digest**; the actual "feeding the live brain"
     step happens on the agent-container side, in
     brain-mcp/oc-reflux-reflect.py, via the public `hermes chat` CLI
     (memory on by default) -- per role: under each role's profile, that
     role's weekly digest is distilled into that role's own skill, with
     curator governance.
     -- v1's approach ("forging a primary turn via a POST to :8642") has
     been removed (it reinvented an existing wheel and coupled to
     internal defaults; an audit judged it off-track).

Memory/skill layering: memory is shared per **project** (deposit
scope=project), skill is private per **role** (reflect lands in each
role's own profile). Each deposit is tagged with [slug][role] so reflect
can deterministically group by role (role = the card's assignee, never
guessed by an LLM).

CLI:
  python reflux.py deposit "<high-value conclusion>" [--slug one-creator] [--role dev] [--title "..."]
  python reflux.py digest [--by-role]      # prints the current pending-replay digest (doesn't send it; --by-role groups by role)
"""
import json
import os
import sys
import time

import memory_center as MC
import memory_tools as M  # sibling — reuse the portable write path (never touches curated MEMORY/USER)
import principal_ctx
import storage_port


def _emit_usage(**kw):
    """Learning-funnel telemetry point -> Team's public usage ledger API.
    fail-safe: telemetry never blocks the main deposit flow (gate
    unreachable / sandboxed with no team directory -> fails silently)."""
    try:
        repo = os.path.dirname(os.path.dirname(os.path.dirname(
            os.path.dirname(os.path.abspath(__file__)))))
        if repo not in sys.path:
            sys.path.append(repo)
        from team import usage
        usage.record(**kw)
    except Exception:  # noqa: BLE001 — telemetry must never break the caller
        pass


# ── paths ──────────────────────────────────────────────────────────────────


def _reflux_dir():
    """Where the weekly pending digest + shipped archive live."""
    base = os.environ.get("OC_REFLUX_DIR")
    if not base:
        if not storage_port.configured():
            raise RuntimeError(
                "Storage port is not configured; set OC_REFLUX_DIR only for an isolated test")
        base = storage_port.container("ledger.reflux")
    return os.path.abspath(os.path.expanduser(base))


def _pending_path():
    return os.path.join(_reflux_dir(), "pending.md")


def _default_slug():
    """The project this brain instance belongs to (board slug). Reflux deposits default here."""
    return os.environ.get("OC_REFLUX_SLUG") or os.environ.get("OC_PROJECT") or "one-creator"


# ── ① deterministic deposit ────────────────────────────────────────────────


def deposit(content, slug=None, role=None, title=None, queue=True, principal=None):
    """Persist a high-value learning to portable project memory AND queue it for weekly reflect.

    `role` = the role/seat this learning belongs to (= the card's assignee, e.g. 'dev'); it tags the
    queued line so the weekly reflect groups by role and self-evolves skills into THAT role's profile
    (memory is shared per project, skill is private per role). No role -> 'general' (goes to the
    generic bucket, not tied to a specific role).
    Returns {persisted, queued} — `persisted` is memory_tools.write()'s result (the durable,
    git-backed write); `queued` records the append to the weekly digest (None if queue=False)."""
    content = (content or "").strip()
    if not content:
        return {"error": "empty content"}
    slug = slug or _default_slug()
    # Public use cases authorize at the scope boundary, then pass the caller
    # explicitly across the IO worker boundary.  Reading only a ContextVar
    # here made that second check lose an otherwise valid private/tailnet
    # process principal and reject a write that SCOPE had already approved.
    principal = principal or principal_ctx.current_or("") or ""
    if not MC.can_see(slug, principal):
        return {"error": "not_authorized"}
    role = (role or "general").strip() or "general"
    persisted = M.write(content, scope="project", slug=slug, title=title)
    queued = None
    if queue and "error" not in persisted:
        os.makedirs(_reflux_dir(), exist_ok=True)
        stamp = time.strftime("%Y-%m-%d %H:%M", time.localtime())
        line = f"- ({stamp}) [{slug}][{role}] {title + ': ' if title else ''}{content}\n"
        try:
            with open(_pending_path(), "a", encoding="utf-8") as f:
                f.write(line)
            queued = {"ok": True, "pending": os.path.relpath(_pending_path(), _reflux_dir())}
        except OSError as e:  # noqa: BLE001 — queue is best-effort; the durable write already happened
            queued = {"error": f"queue failed: {e}"}
    if "error" not in persisted:
        _emit_usage(name=slug, kind="learn_deposit", hand=role)   # funnel stage 1
    return {"persisted": persisted, "queued": queued}


def build_digest(max_chars=8000):
    """Read the pending-reflection accumulator → the digest text to replay (or '' if empty)."""
    p = _pending_path()
    if not os.path.isfile(p):
        return ""
    try:
        with open(p, encoding="utf-8") as f:
            text = f.read().strip()
    except OSError:
        return ""
    if len(text) > max_chars:  # keep most-recent lines under the cap
        text = text[-max_chars:]
        text = text[text.index("\n") + 1:] if "\n" in text else text
    return text


def _rotate_pending():
    """Archive the shipped digest so the next week starts clean (recoverable, never deleted)."""
    p = _pending_path()
    if not os.path.isfile(p):
        return None
    shipped_dir = os.path.join(_reflux_dir(), "shipped")
    os.makedirs(shipped_dir, exist_ok=True)
    dest = os.path.join(shipped_dir, time.strftime("%Y%m%d-%H%M%S.md", time.localtime()))
    try:
        os.replace(p, dest)
        return os.path.relpath(dest, _reflux_dir())
    except OSError:
        return None


# -- 2. weekly reflect INPUT: group the pending digest by role --
# The reflect itself -- `hermes chat` per role -> role-scoped skill
# self-evolution -- lives agent-side in brain-mcp/oc-reflux-reflect.py (only that
# container can import run_agent). This module only prepares + rotates its input.


def _parse_role(line):
    """Pull the [role] out of a pending line `- (stamp) [slug][role] ...`.

    v1 lines (only `[slug]`, no role) fall back to 'general' — backward compatible."""
    try:
        after = line.split(")", 1)[1].lstrip()      # "[slug][role] ..."
        if after.startswith("["):
            parts = after.split("]")                  # ['[slug', '[role', ' ...']
            if len(parts) >= 2 and parts[1].lstrip().startswith("["):
                return parts[1].lstrip().lstrip("[").strip() or "general"
    except (IndexError, ValueError):
        pass
    return "general"


def build_digest_by_role(max_chars=8000):
    """Parse the pending queue → {role: digest_text}, grouped by the [role] tag.

    Each role's digest is what the weekly reflect feeds to `hermes chat` (memory on) under THAT
    role's profile, so skill self-evolution lands in the right seat (see the memory/skill layering
    note in the module docstring)."""
    p = _pending_path()
    if not os.path.isfile(p):
        return {}
    try:
        with open(p, encoding="utf-8") as f:
            lines = [ln for ln in f.read().splitlines() if ln.strip()]
    except OSError:
        return {}
    groups = {}
    for ln in lines:
        groups.setdefault(_parse_role(ln), []).append(ln)
    return {role: "\n".join(ls)[-max_chars:] for role, ls in groups.items()}


# ── CLI ─────────────────────────────────────────────────────────────────────


def _main(argv):
    import argparse
    ap = argparse.ArgumentParser(description="OC learning reflux (ADR 0021)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("deposit", help="persist a high-value learning + queue for weekly reflect")
    d.add_argument("content")
    d.add_argument("--slug", default=None)
    d.add_argument("--role", default=None, help="seat this learning belongs to (= card assignee, e.g. dev)")
    d.add_argument("--title", default=None)
    d.add_argument("--no-queue", action="store_true")
    dg = sub.add_parser("digest", help="print the current pending digest (does not send)")
    dg.add_argument("--by-role", action="store_true", help="group by role (what reflect consumes)")
    a = ap.parse_args(argv)

    if a.cmd == "deposit":
        print(json.dumps(deposit(a.content, slug=a.slug, role=a.role, title=a.title,
                                 queue=not a.no_queue), ensure_ascii=False, indent=2))
    elif a.cmd == "digest":
        if a.by_role:
            print(json.dumps(build_digest_by_role(), ensure_ascii=False, indent=2)
                  if build_digest_by_role() else "(pending digest is empty)")
        else:
            print(build_digest() or "(pending digest is empty)")


if __name__ == "__main__":
    import sys
    _main(sys.argv[1:])
