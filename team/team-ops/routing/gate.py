#!/usr/bin/env python3
"""gate.py — native routing regression gate (ADR 0016).

Replaces the old selfcheck.py, which exercised the bespoke router_provider/run_local
pipeline. Per ADR 0016 routing is NATIVE (kanban_decompose matches a task against each
profile's description); the only thing worth gating is "does native routing still hit
our labeled probes above the floor". This runs score_native.py on a probe set
and asserts accuracy >= floor.

    python3 gate.py [probe.csv]            # default: probe-200.csv, floor 0.75
    OC_ROUTE_FLOOR=0.78 python3 gate.py    # raise the floor

Needs the routing model (cli-proxy-api proxy) reachable — native routing IS an LLM call,
so unlike the old offline selfcheck this gate talks to the proxy. Exit 0 = at/above floor.
"""
import json, os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROBE = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "probe-200.csv")
FLOOR = float(os.environ.get("OC_ROUTE_FLOOR", "0.75"))
SCORER = os.path.join(HERE, "score_native.py")
RESULT = os.path.join(HERE, "score_native_result.json")


def main():
    if not os.path.isfile(PROBE):
        sys.exit(f"❌ probe 不存在: {PROBE}")
    print(f"gate: 跑原生路由评测 {os.path.basename(PROBE)}(floor={FLOOR:.0%})…")
    r = subprocess.run([sys.executable, SCORER, PROBE], cwd=HERE)
    if r.returncode != 0:
        sys.exit("❌ score_native 没跑通(多半是 proxy 不可达或 .gen/profiles 没生成)——先 install-team + 起 proxy。")
    res = json.load(open(RESULT)) or {}
    acc = res.get("acc_mean", res.get("acc", 0.0))   # acc_mean(--repeat 后新 schema)兼容旧 acc
    status = "✅ PASS" if acc >= FLOOR else "❌ FAIL"
    print(f"{status}  原生路由准确率 {acc:.1%}  (floor {FLOOR:.0%})")
    sys.exit(0 if acc >= FLOOR else 1)


if __name__ == "__main__":
    main()
