#!/usr/bin/env python3
"""Storage-backed Team resource usage adapter (popcon-style).

"This resource is actually used a lot" is a *measured* signal and is stored apart
from the *declared* tier: measurements never enter Capability declarations. It lands in Storage's
usage ledger as an append-only spool — one line per event, so it is concurrency
safe with no read-modify-write race — and is aggregated at read time.

Metadata only: name/kind/hand/outcome/ts, never arguments or content (the record
signature does not even accept them).

Writers are fail-safe: a failed ledger write is silent and never blocks the caller.
Telemetry must not drag down what it measures.

Relation to tier: tier is the declared prior (in Team capabilities, selectable), usage is
the measured evidence (this ledger, machine-written). The recommender matches them
at read time, and neither ever writes the other.
"""
import json
import os
import sys
import time

from storage import paths as oc_paths  # noqa: E402
from ..domain.usage import (
    FAIL_OUTCOMES, FUNNEL_KINDS, METERED, NOT_METERED, ROLE_KIND,
    aggregate_usage, usage_event,
)

LEDGER_NAME = "resource-usage.jsonl"


def ledger_path(ensure_dir=False):
    # OC_USAGE_LEDGER names the ledger file explicitly, for e2e and sandbox
    # isolation: an instrumented caller running in a temp directory must never write
    # the real ledger or conjure a provider home inside a worktree, and tests use it
    # to assert on events.
    envp = os.environ.get("OC_USAGE_LEDGER")
    if envp:
        if ensure_dir:
            d = os.path.dirname(os.path.abspath(envp))
            if d:
                os.makedirs(d, exist_ok=True)
        return envp
    return oc_paths.oc_ledger(LEDGER_NAME, ensure_dir=ensure_dir)


_role_counts_loader = None


def configure_role_counts(loader) -> None:
    """Inject the board-backed role counter at the composition edge."""
    global _role_counts_loader
    _role_counts_loader = loader


def _current_user():
    """Who this record belongs to. When it cannot be determined the key is omitted
    (unattributed) rather than defaulted to the founder.

    The correct handling of unattributed is "no such field", not "charged to
    someone": the latter makes one person's spend appear silently on another's
    account.
    """
    return str(os.environ.get("OC_USER") or "")


def record(name, kind=None, hand=None, outcome=None, ts=None, count=1, path=None,
           user=None):
    """Append one usage event (metadata only). Concurrency safe via a single O_APPEND
    line; failures are silent, including while building the event, so a bad
    timestamp never reaches the caller.

    count > 1 means one event stands for N occurrences (used by the gateway scraper
    for counter deltas, avoiding N lines). count <= 0 is skipped.

    The envelope carries an optional `user`. Without it, "how much was spent this
    month" sums across everyone under multiple users and nobody can compute their
    own — a leftover of the single-user assumption.

    It is not made required: telemetry's first discipline is not blocking the
    caller, and making it required would push call sites that cannot determine an
    identity into inventing one. Omitting the key is an honest state.
    """
    if not name:
        return
    try:
        ev = usage_event(
            name=name, now=int(ts if ts is not None else time.time()), kind=kind,
            hand=hand, outcome=outcome, count=count,
            user=user if user is not None else _current_user(),
        )
        if ev is None:
            return
        p = path or ledger_path(ensure_dir=True)
        with open(p, "a", encoding="utf-8") as f:
            f.write(json.dumps(ev, ensure_ascii=False) + "\n")
    except Exception:
        pass  # telemetry never blocks the caller, including while building the event


def read_events(path=None, since_ts=None, kinds=None):
    """Read events one by one, skipping unparseable lines. `since_ts` keeps ts >= it;
    `kinds` keeps only those kinds. Funnel readers use this; resource popularity uses
    usage_counts. A missing ledger yields []."""
    out = []
    try:
        p = path or ledger_path()
    except Exception:
        # A source-only checkout has no activated Storage authority.  Read-side
        # telemetry degrades to an empty spool; writers were already fail-safe.
        return out
    if not os.path.isfile(p):
        return out
    try:
        with open(p, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    ev = json.loads(line)
                except Exception:
                    continue
                if not isinstance(ev, dict) or not ev.get("name"):
                    continue
                if since_ts is not None and int(ev.get("ts", 0)) < int(since_ts):
                    continue
                if kinds is not None and ev.get("kind") not in kinds:
                    continue
                out.append(ev)
    except Exception:
        pass
    return out


def usage_counts(path=None, kinds=None):
    """Aggregate the spool into {name: count}. Successes only — counting known failures
    would let a broken resource inflate its popularity through retries. Learning-funnel
    events are excluded by default, since they are not resource activations; an
    explicit `kinds` allowlist overrides that. A missing ledger yields {}, so readers
    fall back to the tier prior."""
    return aggregate_usage(read_events(path=path, kinds=kinds), kinds=kinds)


# ── Federated read surface: roles from the board, resources from the ledger.
# One read surface, not one storage. ─────────────────────────────────────────
def _role_counts_from_board():
    """A role's usage is card assignment, which is a transaction, and the board is
    authoritative — it never enters the ledger. Returns each assignee's card count.
    With no board reachable, returns None: degrade gracefully and never write the
    ledger."""
    try:
        return _role_counts_loader() if _role_counts_loader is not None else None
    except Exception:
        return None   # board unreachable: the federated surface returns None for roles


def of(kind, name=None, path=None):
    """The unified read surface: federate by kind to the right source, so consumers know
    one door and not the two sources behind it.
      · kind='role' → the board (transaction authority); with a name, that role's
        card count (None when unreachable), otherwise {role: count}
      · other kinds → the ledger; with a name, that resource's activation count,
        otherwise {name: count} for that kind
    METERED/NOT_METERED declare what is counted and what is not."""
    if kind == ROLE_KIND:
        board = _role_counts_from_board()
        if name is None:
            return board          # None (board unreachable) or {role: card count}
        return None if board is None else board.get(name, 0)
    # resource family: read the ledger filtered to this kind, using the allowlist
    # path so the default funnel exclusion does not interfere
    counts = usage_counts(path=path, kinds={kind})
    return counts if name is None else counts.get(name, 0)


def _selftest():
    import tempfile
    ok = True

    def chk(n, c):
        nonlocal ok
        print(("✓" if c else "✗"), n)
        ok = ok and c

    p = os.path.join(tempfile.mkdtemp(), LEDGER_NAME)
    chk("空台账 → {}", usage_counts(path=p) == {})
    record("git-ops", kind="skill", hand="claude-code", outcome="ok", path=p)
    record("git-ops", kind="skill", path=p)
    record("lark-mcp", kind="mcp", path=p)
    record("flaky-mcp", kind="mcp", outcome="error", path=p)   # a failed outcome is not counted
    record("flaky-mcp", kind="mcp", outcome="crashed", path=p)
    record("", path=p)  # an empty name is ignored
    chk("聚合计数正确(git-ops:2 lark-mcp:1)", usage_counts(path=p) == {"git-ops": 2, "lark-mcp": 1})
    chk("失败 outcome 不计入(flaky-mcp 全 error → 不进 counts)", "flaky-mcp" not in usage_counts(path=p))
    record("bulk-mcp", kind="mcp", count=5, path=p)   # one event stands for five
    record("bulk-mcp", kind="mcp", count=0, path=p)   # count <= 0 is skipped
    chk("count>1 一条计 N 次(bulk-mcp=5)", usage_counts(path=p).get("bulk-mcp") == 5)
    # ── Learning-funnel events ──
    record("one-creator", kind="learn_deposit", hand="dev", path=p, ts=100)
    record("weekly-reflect", kind="reflect_run", outcome="ok", path=p, ts=200)
    record("weekly-reflect", kind="reflect_run", outcome="error", path=p, ts=300)
    record("my-skill", kind="skill_candidate", hand="dev", path=p, ts=400)
    record("my-skill", kind="skill_promoted", outcome="candidate", path=p, ts=500)
    chk("漏斗事件默认不进资源 popularity(usage_counts 无 learn_deposit/weekly-reflect/skill_*)",
        not ({"one-creator", "weekly-reflect", "my-skill"} & set(usage_counts(path=p))))
    chk("kinds 白名单显式取漏斗(skill_promoted → my-skill:1)",
        usage_counts(path=p, kinds={"skill_promoted"}) == {"my-skill": 1})
    evs = read_events(path=p, kinds=FUNNEL_KINDS)
    chk("read_events 按 kinds 取全漏斗(5 条,含 error 的 reflect_run)", len(evs) == 5)
    chk("read_events since_ts 过滤(ts>=300 → 3 条)",
        len(read_events(path=p, since_ts=300, kinds=FUNNEL_KINDS)) == 3)
    chk("事件 metadata-only(无 args/内容字段)",
        all(set(json.loads(l)) <= {"ts", "name", "kind", "hand", "user", "outcome", "count"} for l in open(p) if l.strip()))
    chk("写 fail-safe(坏路径不抛)", (record("x", path="/no/such/dir/x.jsonl") or True))
    # ── The federated read surface, of() ──
    chk("of('skill','git-ops') 读账本 → 2", of("skill", "git-ops", path=p) == 2)
    chk("of('mcp') 读账本 → {lark-mcp:1, bulk-mcp:5}", of("mcp", path=p) == {"lark-mcp": 1, "bulk-mcp": 5})
    chk("of('skill','不存在') → 0", of("skill", "nope", path=p) == 0)
    # roles come from the board; offline there is none, so None, and never the ledger
    chk("of('role') 无 board 环境 → None(联邦降级,不写账本)", of("role") is None)
    chk("of('role','dev') 无 board → None", of("role", "dev") is None)
    chk("role 事件从不落账本(账本里无 kind=role)",
        all(json.loads(l).get("kind") != "role" for l in open(p) if l.strip()))
    # coverage declaration
    chk("覆盖表:role/skill/mcp 计量,cc-plugin/command/hook 声明不计",
        set(METERED) == {"role", "skill", "mcp"} and set(NOT_METERED) == {"cc-plugin", "command", "hook"})
    print("\n" + ("== oc_usage selftest PASS ==" if ok else "== oc_usage selftest FAIL =="))
    return 0 if ok else 1


def main(argv=None):
    a = list(sys.argv[1:] if argv is None else argv)
    if a and a[0] == "--selftest":
        return _selftest()
    if a and a[0] == "record":
        import argparse
        ap = argparse.ArgumentParser(prog="oc_usage.py record")
        ap.add_argument("--name", required=True)
        ap.add_argument("--kind")
        ap.add_argument("--hand")
        ap.add_argument("--outcome")
        ns = ap.parse_args(a[1:])
        record(ns.name, kind=ns.kind, hand=ns.hand, outcome=ns.outcome)
        return 0
    if a and a[0] == "counts":
        print(json.dumps(usage_counts(), ensure_ascii=False, indent=2))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
