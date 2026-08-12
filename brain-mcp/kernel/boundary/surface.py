"""brain-mcp - surface: capability-manifest resolution, replacing an
older environment-variable-based persona switch.

After a later decision, the capability surface and data ownership were
split apart: capability is uniformly exposed to any authenticated
connection; business data is isolated per request by a runtime gate
keyed on principal, project, and WorkItem; auditing is carried by
principal addressing and the mutation contract.

Every provider — whichever ones exist — is a Hand, and none gets a
separate Brain capability surface just because its lifecycle differs.
The cockpit is likewise only an interaction surface; business authority
still lives in Brain MCP's own domain-facing gates.

"""
import json
import os

from persona import PANEL_SURFACE, COCKPIT_SURFACE, HAND_SURFACE, FULL_SURFACE  # the
# tool-set source of truth still lives in the persona module, avoiding a duplicate definition

# the cockpit's own role name — the founder's orchestration console,
# not a roster role
COCKPIT_ROLES = frozenset({"cockpit", "orchestrator"})
BOT_ROLES = frozenset({"cockpit-bot"})
_ACTIVE_IDS = None


def register_active_ids(fn):
    global _ACTIVE_IDS
    _ACTIVE_IDS = fn

# which principals can use the cockpit surface. In a single process,
# this is the cockpit's own authorization gate, replacing an older
# approach of an exclusively bound port plus a network ACL.
#
# the source of truth is the platform's own users table: any active
# user reaches the cockpit surface — under a single-tenant, multi-member
# shape, a member is expected to use the cockpit to see shared projects
# anyway. The owner-versus-member distinction doesn't live at this
# layer: the capability surface can't judge "is this the owner," that
# judgment happens inside the user-management tool bodies themselves,
# two orthogonal gates.
#
# an environment variable listing cockpit principals is kept as one
# half of a union, not replaced: first, as a bootstrap path — the users
# table doesn't exist yet on first deployment, and nobody should be
# locked out before it does; second, as a rollback path — removing the
# users table falls straight back to pure environment-variable behavior
def cockpit_principals():
    raw = os.environ.get("OC_COCKPIT_PRINCIPALS", "founder")
    from_env = {p.strip() for p in raw.split(",") if p.strip()}
    try:
        return frozenset(from_env | set(_ACTIVE_IDS())) if _ACTIVE_IDS else frozenset(from_env)
    except Exception:  # noqa: BLE001  an unreadable users table
    # doesn't mean the cockpit is unavailable; falls back to the
    # environment variable, failing open to the older behavior
        return frozenset(from_env)


def surface_for(principal, role):
    """Maps (principal, role) to the tool set that should be registered or
    exposed. Always the full set, since a later decision.

    ## Why this is safe to always grant in full

    An earlier decision split "capability" and "data" apart completely:

      - capability is granted uniformly by one authentication gate,
        sitting on the public-facing edge (credentials or a token) —
        reaching brain-mcp at all already means authenticated. Slicing
        the capability surface again by (principal, role) here would be
        answering a question that's already been answered.
      - data is isolated uniformly by one ownership rule, applied per
        request, at row granularity, fail-closed. Isolation between
        users lives there, not here.

    So this function collapsing into a single line isn't abandoning
    isolation — it's moving isolation to the layer it actually belongs
    on. That layer was fully wired up first, covering board recall, work
    operations, plan committing, learning deposits, memory, records, and
    sessions, and guarded by an exhaustive selftest, before this line
    was allowed to exist — the reverse order would have left a real gap
    where capability had already opened up but isolation hadn't been
    wired in yet.

    The parameters are kept even though they no longer participate in
    the decision: call sites still pass them, and changing the signature
    in the same pass would bury this collapse inside a pile of unrelated
    changes. Cleaning up call sites is a separate, later step.
    """
    return FULL_SURFACE


def is_cockpit(principal, role):
    """Always true since the same decision — the cockpit surface and the
hand surface are no longer two separate surfaces. Same reasoning as the
surface-resolution function above."""
    return True


# manifest materialization — a build-time artifact; the server reads
# the matching manifest for a connection's own (principal, role) pair
def emit_manifests(out_dir, roster_roles):
    """Writes one manifest JSON per roster role, plus one for the cockpit,
    into an output directory. roster_roles is a plain list of role
    names; a worker role uses one representative principal, which
    doesn't affect its hand-surface result."""
    os.makedirs(out_dir, exist_ok=True)
    written = []
    for r in roster_roles:
        surf = sorted(surface_for("worker", r))
        json.dump({"role": r, "principal_class": "worker", "surface": surf, "cockpit": False},
                  open(os.path.join(out_dir, f"{r}.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        written.append(r)
    # cockpit, founder-authorized
    json.dump({"role": "cockpit", "principal_class": "founder", "surface": sorted(COCKPIT_SURFACE), "cockpit": True},
              open(os.path.join(out_dir, "cockpit.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    written.append("cockpit")
    json.dump({"role": "cockpit-bot", "principal_class": "founder", "surface": sorted(PANEL_SURFACE), "cockpit": True},
              open(os.path.join(out_dir, "cockpit-bot.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    written.append("cockpit-bot")
    return written


def selftest():
    """The capability surface's red/green selftest — the contract has been
    replaced once by a later decision, and this covers the new contract.

    ## What the old contract guarded, and where that went

    An earlier version of this test held a long blocklist: 25 tools a
    worker hand must never have, each paired with an argument for why a
    hand shouldn't get it. Those arguments weren't invalidated, they
    were relocated:

      - "can't touch another user's data" moved to the row-level
        ownership filtering module, guarded exhaustively by a dedicated
        selftest — every tool either passes through that gate or has an
        exemption reason explicitly written down. That exhaustive check
        is stronger than the old blocklist: a missed blocklist entry
        fails open silently; a missed exhaustive-check entry fails
        loudly and immediately.
      - "can't touch it while unauthenticated" moved to the
        authentication gate itself, sitting on the public-facing edge.

    So this function no longer asserts "who can't see which tool" — that
    question now has exactly one answer. It instead asserts three
    things, each one evidence that the collapse didn't collapse into
    something broken.

    The third assertion matters especially: granting the capability
    surface in full is only safe once isolation has genuinely moved
    away from here. If the isolation module were ever deleted while this
    still grants everything unconditionally, that would be a pure,
    unguarded opening. Writing that dependency as an assertion exists
    specifically so it can't be deleted without something noticing.
    """
    errs = []

    # assertion one: identical regardless — authenticated means
    # everything, independent of (principal, role), per the "capability
    # is undifferentiated" decision
    for principal, role in (("founder", "cockpit"), ("founder", "cockpit-bot"),
                            ("tseme", "cockpit"), ("tseme", "cockpit-bot"),
                            ("worker", "dev"), ("worker", "notebook-editor"),
                            ("", ""), ("anyone", "no-such-role")):
        if surface_for(principal, role) != FULL_SURFACE:
            errs.append(f"能力面应恒为全量:({principal!r},{role!r}) 拿到的不是 FULL_SURFACE")
        if not is_cockpit(principal, role):
            errs.append(f"is_cockpit 应恒真:({principal!r},{role!r})")

    # assertion two: completeness — the collapse is a union of three
    # sets, and must never end up with fewer tools than before
    for name, surf in (("HAND", HAND_SURFACE), ("COCKPIT", COCKPIT_SURFACE),
                       ("PANEL", PANEL_SURFACE)):
        missing = surf - FULL_SURFACE
        if missing:
            errs.append(f"塌缩丢了 {name} 面的工具:{sorted(missing)}")
    # two groups of positive assertions from an earlier decision are
    # kept exactly as they were — they guard "this must be present on
    # the surface," independent of who can use it; losing them would
    # make the panel-to-brain hop silently stop working
    if not (FULL_SURFACE >= {"session_create", "session_list", "session_get",
                             "session_append_turn", "session_delete"}):
        errs.append("ADR 0088:session_* 必须在面里(否则会话功能默默不工作)")
    if not (FULL_SURFACE >= {"agent_run_start", "agent_run_observe", "agent_run_status"}):
        errs.append("ADR 0088:agent 中继必须在面里(否则 panel→brain 那一跳跑不通)")
    if not (FULL_SURFACE >= {"cron_get", "cron_runs", "cron_run_output", "cron_status"}):
        errs.append("cron 只读四件必须在面里(否则答不出『定时任务在跑什么』)")
    if "team_commit" not in FULL_SURFACE:
        errs.append("面里缺 team_commit(ADR 0089:任何手都可发起规划)")

    # assertion three: isolation genuinely moved away — the precondition
    # that lets the capability surface be granted unconditionally.
    # this isn't formalism: without it, deleting the isolation module
    # would silently turn "always full, because isolation lives
    # elsewhere" into "always full, because there's no isolation at
    # all," with nothing left to raise an error
    import os as _os
    _gate = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "scope.py")
    if not _os.path.isfile(_gate):
        errs.append("★ 隔离闸 kernel/boundary/scope.py 不见了 —— 能力面一律放行的前提没了")
    else:
        _src = open(_gate, encoding="utf-8").read()
        if "VIEWER.resolve" not in _src or "can_see" not in _src:
            errs.append("★ 隔离闸还在但不再判身份/可见性 —— 同上,前提没了")

    print("=== surface selftest ===")
    if errs:
        for e in errs:
            print("  ✗", e)
        print(f"FAIL: {len(errs)} 错")
        return 1
    print(f"✓ PASS:能力无差别(恒 {len(FULL_SURFACE)} 件)· 塌缩不丢工具 · 隔离闸在位")
    return 0


if __name__ == "__main__":
    import sys
    sys.exit(selftest())
