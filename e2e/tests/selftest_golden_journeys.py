#!/usr/bin/env python3
"""Deterministic P4 golden journeys.

These are the user intents that later live runs must exercise.  This gate only
checks that every intent has one existing short entrypoint and that its receipt
can report the disclosure/cost dimensions; it never calls a model.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "distribution"), str(ROOT / "distribution" / "entrypoints"),
                str(ROOT / "e2e" / "lib")]
from entrypoints.loader import load_all  # noqa: E402
from interaction_receipt import receipt_from_events  # noqa: E402


JOURNEYS = (
    ("first-use", "第一次使用：我该从哪里开始？", "entrypoint://oc/project", "discover"),
    ("ask", "这件事合理吗，先帮我推敲一下", "entrypoint://oc/ask", "ask"),
    ("do", "把这个意图落地并开始推进", "entrypoint://oc/do", "advance-work"),
    ("next", "现在有哪些事需要我决定？", "entrypoint://oc/next", "human-decision"),
    ("worker-claim", "继续领取并执行当前工作", "entrypoint://oc/work", "execute-work"),
)


def main():
    specs = {item["ref"]: item for item in load_all()}
    assert len(JOURNEYS) == 5
    for case, prompt, ref, intent in JOURNEYS:
        spec = specs.get(ref)
        assert spec, f"{case}: missing {ref}"
        assert 0 < len(spec["discovery_description"]) <= 180
        receipt = receipt_from_events(
            [{"type": "result", "num_turns": 1, "duration_ms": 1,
              "usage": {"input_tokens": 0, "output_tokens": 0}}],
            run_id=f"golden:{case}", suite="golden", case=case,
            hand="unknown", adapter="unknown", provider="unknown",
            accounting="unknown", intent=intent,
            disclosure={"advertised_entries": [ref]},
        )
        assert receipt["disclosure"]["advertised_entries"] == [ref]
        assert "estimated_cost" not in receipt
        print(f"golden {case}: {prompt} -> {ref}")
    print("golden journeys selftest: all green")


if __name__ == "__main__":
    main()
