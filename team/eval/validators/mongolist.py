#!/usr/bin/env python3
"""mongolist.py — execution validator for the `mongolist` role (report §6.1).

Truth source = fixtures/mongolian-shaping-fixtures.csv (id,input,expected_shaped).
A mongolist task is "correct" iff the worker's produced shaping matches the
authoritative expected_shaped for every id. No LLM judge. Also reused by
memory-ablation E1 as a score() function.

Usage:
  mongolist.py <produced.csv>   # produced.csv: columns id,shaped -> PASS/FAIL
  mongolist.py --selftest
Exit codes: 0 PASS, 1 FAIL, 2 SKIP (no fixtures / no produced rows).
"""
import csv, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
FIXTURES = os.path.join(HERE, "fixtures", "mongolian-shaping-fixtures.csv")


def load_fixtures(path=FIXTURES):
    out = {}
    try:
        with open(path, encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                rid = (row.get("id") or "").strip()
                if rid:
                    out[rid] = (row.get("expected_shaped") or "").strip()
    except OSError:
        pass
    return out


def validate(produced):
    """produced: dict id -> shaped. Returns (code, message)."""
    expected = load_fixtures()
    if not expected:
        return 2, "mongolist: SKIP (no fixtures — mongolist must build the truth table)"
    if not produced:
        return 2, "mongolist: SKIP (no produced shaping rows)"
    mismatches = []
    for rid, exp in expected.items():
        got = produced.get(rid)
        if got is None:
            mismatches.append(f"{rid}: missing")
        elif got != exp:
            mismatches.append(f"{rid}: got={got!r} expected={exp!r}")
    if mismatches:
        return 1, "mongolist: FAIL (" + "; ".join(mismatches) + ")"
    return 0, f"mongolist: PASS ({len(expected)} shaping cases match)"


def load_produced(path):
    out = {}
    with open(path, encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            rid = (row.get("id") or "").strip()
            if rid:
                out[rid] = (row.get("shaped") or "").strip()
    return out


def selftest():
    expected = load_fixtures()
    if not expected:
        print("mongolist.py selftest: FAIL (fixtures unreadable)"); sys.exit(1)
    # all-correct produced -> PASS
    good = dict(expected)
    code_good, _ = validate(good)
    # flip one -> FAIL
    bad = dict(expected)
    k = next(iter(bad))
    bad[k] = bad[k] + "_WRONG"
    code_bad, _ = validate(bad)
    # empty -> SKIP
    code_skip, _ = validate({})
    if code_good == 0 and code_bad == 1 and code_skip == 2:
        print("mongolist.py selftest: OK (pass=0 fail=1 skip=2)"); sys.exit(0)
    print(f"mongolist.py selftest: FAIL (good={code_good} bad={code_bad} skip={code_skip})")
    sys.exit(1)


def main():
    if len(sys.argv) < 2:
        print("usage: mongolist.py <produced.csv> | --selftest"); sys.exit(64)
    if sys.argv[1] == "--selftest":
        selftest()
    code, msg = validate(load_produced(sys.argv[1]))
    print(msg)
    sys.exit(code)


if __name__ == "__main__":
    main()
