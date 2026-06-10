#!/usr/bin/env python3
"""CLI — prepare a goal into a reviewed board (ADR-0002 "prepare-only", #1).

Runs INSIDE the hermes-agent container (needs hermes_cli + the ① auxiliary client
that the decomposer reasons on). It NEVER executes/spawns cards: it front-loads on
① (decompose) and applies the HITL gate overlay; YOU pull the staged cards in
interactive Claude Code (②). Gate-tripping cards are sticky-blocked (or flagged if
not yet ready) and wait for your YES.

Usage:
  python /one-creator/brain-mcp/plan.py "<goal>" [--board B] [--context C]
                                        [--allow-live-dispatcher]

Exit codes: 0 ok · 1 error · 2 refused (e.g. live dispatcher — see the printed decision).
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import plan_tools as P  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description="ADR-0002 prepare-only goal→board glue")
    ap.add_argument("goal", help="the high-level goal to prepare")
    ap.add_argument("--board", default=None)
    ap.add_argument("--context", default=None)
    ap.add_argument("--allow-live-dispatcher", action="store_true",
                    help="override the dispatcher guard (DANGEROUS: staging may auto-spawn)")
    a = ap.parse_args()

    res = P.prepare_goal(a.goal, board=a.board, context=a.context,
                         allow_live_dispatcher=a.allow_live_dispatcher)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    if res.get("refused"):
        sys.exit(2)
    if res.get("error"):
        sys.exit(1)


if __name__ == "__main__":
    main()
