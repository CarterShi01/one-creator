#!/usr/bin/env python3
"""Provider-aware, out-of-band interaction receipts for E2E transcripts.

This is deliberately a small verification-plane contract.  It does not make
authorization or pricing decisions and never invents cash cost when the
provider/accounting provenance is absent.
"""
from __future__ import annotations

import argparse
import json
import sys
from typing import Any, Iterable

SCHEMA = "oc.interaction-receipt/1"
_HANDS = {"claude-code", "codex", "hermes", "unknown"}
_ADAPTERS = {"host-cli", "openai-compatible", "gateway", "unknown"}
_PROVIDERS = {"anthropic", "openai", "tencent-tokenhub", "unknown"}
_ACCOUNTING = {"subscription-quota", "provider-cash", "unknown"}


def _num(value: Any, name: str, *, integer: bool = False) -> int | float:
    if value is None:
        return 0
    try:
        result = int(value) if integer else float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be numeric") from exc
    if result < 0:
        raise ValueError(f"{name} must be non-negative")
    return result


def _first(*values: Any) -> Any:
    for value in values:
        if value is not None:
            return value
    return None


def _usage_from_event(event: dict[str, Any]) -> dict[str, int]:
    usage = event.get("usage") or {}
    # Claude stream-json uses snake_case; modelUsage uses camelCase.
    return {
        "input_tokens": int(_num(_first(usage.get("input_tokens"), usage.get("inputTokens"),
                                         event.get("input_tokens")), "input_tokens", integer=True)),
        "cached_input_tokens": int(_num(_first(usage.get("cache_read_input_tokens"),
                                                   usage.get("cacheReadInputTokens"),
                                                   usage.get("cached_input_tokens")),
                                            "cached_input_tokens", integer=True)),
        "cache_write_input_tokens": int(_num(_first(usage.get("cache_creation_input_tokens"),
                                                        usage.get("cacheCreationInputTokens"),
                                                        usage.get("cache_write_input_tokens")),
                                                 "cache_write_input_tokens", integer=True)),
        "output_tokens": int(_num(_first(usage.get("output_tokens"), usage.get("outputTokens"),
                                          event.get("output_tokens")), "output_tokens", integer=True)),
    }


def _disclosure_from_events(rows: list[dict[str, Any]]) -> dict[str, list[str]]:
    advertised: set[str] = set()
    loaded: set[str] = set()
    for row in rows:
        if row.get("type") == "system":
            advertised.update(str(item) for item in row.get("slash_commands") or ()
                              if str(item).startswith(("one-creator:", "/one-creator:")))
        message = row.get("message") or {}
        for block in message.get("content") or () if isinstance(message, dict) else ():
            if isinstance(block, dict) and block.get("type") == "tool_use":
                loaded.add(str(block.get("name")))
    return {"advertised_entries": sorted(advertised),
            "loaded_tool_schemas": sorted(loaded), "loaded_skill_bodies": []}


def receipt_from_events(events: Iterable[dict[str, Any]], *, run_id: str,
                        suite: str = "e2e", case: str = "unknown",
                        hand: str = "unknown", adapter: str = "unknown",
                        provider: str = "unknown", accounting: str = "unknown",
                        model: str | None = None, intent: str = "advance-work",
                        profile_refs: Iterable[str] = (),
                        disclosure: dict[str, Any] | None = None) -> dict[str, Any]:
    if not str(run_id).strip():
        raise ValueError("run_id is required")
    for value, allowed, name in ((hand, _HANDS, "hand"), (adapter, _ADAPTERS, "adapter"),
                                 (provider, _PROVIDERS, "provider"), (accounting, _ACCOUNTING, "accounting")):
        if value not in allowed:
            raise ValueError(f"unsupported {name}: {value}")
    rows = [row for row in events if isinstance(row, dict)]
    result = next((row for row in reversed(rows) if row.get("type") == "result"), {})
    usage = {"input_tokens": 0, "cached_input_tokens": 0,
             "cache_write_input_tokens": 0, "output_tokens": 0}
    for row in rows:
        if row.get("type") == "result":
            usage = _usage_from_event(row)
    # Provider ``num_turns`` is authoritative.  Counting assistant events is
    # misleading because one model turn can emit several streamed messages.
    turns = int(_num(result.get("num_turns"), "turns", integer=True))
    latency_ms = int(_num(result.get("duration_ms"), "latency_ms", integer=True))
    observed_disclosure = _disclosure_from_events(rows)
    supplied_disclosure = disclosure or {}
    receipt: dict[str, Any] = {
        "schema": SCHEMA, "run_id": str(run_id), "suite": suite, "case": case,
        "hand": hand, "adapter": adapter, "provider": provider,
        "accounting": accounting, "model": model or "unknown", "intent": intent,
        "profile_refs": list(profile_refs),
        "disclosure": {
            "advertised_entries": list(supplied_disclosure.get("advertised_entries",
                                                               observed_disclosure["advertised_entries"])),
            "loaded_tool_schemas": list(supplied_disclosure.get("loaded_tool_schemas",
                                                                  observed_disclosure["loaded_tool_schemas"])),
            "loaded_skill_bodies": list(supplied_disclosure.get("loaded_skill_bodies",
                                                                  observed_disclosure["loaded_skill_bodies"])),
            **{key: value for key, value in supplied_disclosure.items()
               if key not in {"advertised_entries", "loaded_tool_schemas", "loaded_skill_bodies"}},
        },
        "requests": sum(1 for row in rows if row.get("type") in {"assistant", "user"}),
        "turns": turns, "usage": usage, "latency_ms": latency_ms,
        "result": "fail" if result.get("is_error") else "pass",
    }
    if result.get("total_cost_usd") is not None:
        # This is a provider-reported meter observation, not an OC cash
        # estimate.  Keep it even for subscription quota so an audit can
        # reconcile the transcript without inventing a currency conversion.
        receipt["provider_reported_cost_usd"] = _num(result["total_cost_usd"], "total_cost_usd")
    # Provider-reported cash is retained only with explicit provider-cash
    # provenance. Subscription meters and unknown providers report usage only.
    if accounting == "provider-cash" and provider != "unknown" and result.get("total_cost_usd") is not None:
        receipt["estimated_cost"] = {"currency": "USD", "amount": _num(result["total_cost_usd"], "total_cost_usd"),
                                      "estimated": False}
    return receipt


def load_events(path: str) -> list[dict[str, Any]]:
    rows = []
    with open(path, encoding="utf-8", errors="replace") as stream:
        for raw in stream:
            try:
                value = json.loads(raw)
            except json.JSONDecodeError:
                continue
            if isinstance(value, dict):
                rows.append(value)
    return rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("events")
    parser.add_argument("--out", required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--case", default="unknown")
    parser.add_argument("--hand", default="claude-code")
    parser.add_argument("--adapter", default="host-cli")
    parser.add_argument("--provider", default="anthropic")
    parser.add_argument("--accounting", default="unknown")
    parser.add_argument("--model", default="unknown")
    args = parser.parse_args(argv)
    receipt = receipt_from_events(load_events(args.events), run_id=args.run_id, case=args.case,
                                  hand=args.hand, adapter=args.adapter, provider=args.provider,
                                  accounting=args.accounting, model=args.model)
    with open(args.out, "w", encoding="utf-8") as stream:
        json.dump(receipt, stream, ensure_ascii=False, indent=2, sort_keys=True)
        stream.write("\n")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except ValueError as exc:
        print(f"interaction receipt: {exc}", file=sys.stderr)
        raise SystemExit(2)
