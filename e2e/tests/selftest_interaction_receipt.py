#!/usr/bin/env python3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from interaction_receipt import receipt_from_events  # noqa: E402


def main():
    events = [{"type": "assistant"}, {"type": "result", "num_turns": 3,
               "duration_ms": 1200, "total_cost_usd": 0.25,
               "usage": {"input_tokens": 10, "cache_read_input_tokens": 20,
                          "cache_creation_input_tokens": 5, "output_tokens": 7}}]
    sub = receipt_from_events(events, run_id="r1", hand="claude-code", adapter="host-cli",
                              provider="anthropic", accounting="subscription-quota", model="sonnet")
    assert sub["usage"] == {"input_tokens": 10, "cached_input_tokens": 20,
                             "cache_write_input_tokens": 5, "output_tokens": 7}
    assert "estimated_cost" not in sub and sub["provider_reported_cost_usd"] == 0.25
    cash = receipt_from_events(events, run_id="r2", hand="hermes", adapter="gateway",
                               provider="tencent-tokenhub", accounting="provider-cash")
    assert cash["estimated_cost"]["amount"] == 0.25
    try:
        receipt_from_events([{"type": "result", "usage": {"output_tokens": -1}}], run_id="bad")
    except ValueError:
        pass
    else:
        raise AssertionError("negative usage must fail closed")
    print("interaction receipt selftest: all green")


if __name__ == "__main__":
    main()
