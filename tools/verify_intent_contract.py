"""Cross-language contract test, the private-side half.

It is fed intents really produced by the public-side acceptor, and runs them
through the private side's authoritative validator.

All pass means the two sides agree; any rejection is contract drift, exposed on the
spot.

Usage: python3 tools/verify_intent_contract.py <samples.json>
"""
import json
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "brain-mcp"))
import _paths  # noqa: E402,F401  puts every brain-mcp subdirectory on the path
import ingress as intents  # noqa: E402


def main():
    if len(sys.argv) < 2:
        sys.exit("用法:verify_intent_contract.py <samples.json>")

    with open(sys.argv[1], encoding="utf-8") as f:
        samples = json.load(f)

    ok, bad = intents.partition(samples)

    print("公网产出 %d 条 → 私域校验:%d 过 · %d 拒" % (len(samples), len(ok), len(bad)))
    for b in bad:
        print("  X %s: %s" % (b.get("id"), b.get("reason")))

    # Compare entry by entry: the private validator is constructive, so the fields
    # it constructs must match what the public side sent. A mismatch means the
    # public side sent fields the private side never looks at — wasted, or worse,
    # believed delivered when they were not.
    drift = []
    by_id = {s.get("id"): s for s in samples}
    for clean in ok:
        src = by_id.get(clean["id"], {})
        for k, v in clean.items():
            if v is not None and src.get(k) != v:
                drift.append("%s.%s: 公网送 %r,私域构造出 %r" % (clean["id"], k, src.get(k), v))
        extra = [k for k in src if k not in clean]
        if extra:
            drift.append("%s: 公网多送了私域不看的字段 %s" % (clean["id"], extra))

    for d in drift:
        print("  ! 漂移 %s" % d)

    failed = len(bad) + len(drift)
    print("契约对齐:%s" % ("通过" if failed == 0 else "失败(%d 项)" % failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
