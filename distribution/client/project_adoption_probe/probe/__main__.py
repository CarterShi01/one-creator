#!/usr/bin/env python3
"""Stable JSON protocol used by the `/adopt` Agent program."""

from __future__ import annotations

import argparse
import hashlib
import json
import os

from distribution.client.project_root import resolve_project_root
from distribution.client.state import ClientLayout

from .cursor import CursorStore
from .inventory import inventory
from .readers import read_delta


def _source_id(machine_ref: str, fingerprint: str, layout: ClientLayout) -> str:
    owner = os.environ.get("OC_PRINCIPAL_REF", "").strip()
    if not owner:
        try:
            owner = (layout.root / "principal-ref").read_text(encoding="utf-8").strip()
        except FileNotFoundError as error:
            raise RuntimeError("OC Client principal identity is incomplete; run /oc repair") from error
    return hashlib.sha256(f"{owner}\0{machine_ref}\0{fingerprint}".encode()).hexdigest()


def main(argv: list[str] | None = None) -> int:
    argv = list(argv or __import__("sys").argv[1:])
    if argv and argv[0] == "commit":
        commit = argparse.ArgumentParser(prog="oc evidence adoption commit")
        commit.add_argument("--source-id", required=True)
        commit.add_argument("--candidate-digest", required=True)
        commit.add_argument("--expected-committed-digest", default="")
        commit.add_argument("--receipt-json", required=True)
        args = commit.parse_args(argv[1:])
        result = CursorStore().commit(
            args.source_id, candidate_digest=args.candidate_digest,
            expected_committed_digest=args.expected_committed_digest,
            server_receipt=json.loads(args.receipt_json),
        )
        print(json.dumps({"schema": "oc.adoption.cursor-commit/1",
                          "source_id": args.source_id,
                          "committed_cursor_digest": result["committed_digest"]},
                         ensure_ascii=False, sort_keys=True))
        return 0
    if argv and argv[0] == "scan":
        argv.pop(0)
    parser = argparse.ArgumentParser(prog="oc-evidence-adoption")
    parser.add_argument("--root", default=os.getcwd())
    parser.add_argument("--machine-ref")
    parser.add_argument("--byte-budget", type=int, default=262_144)
    args = parser.parse_args(argv)
    layout = ClientLayout.resolve().ensure()
    machine_ref = args.machine_ref
    if not machine_ref:
        try:
            machine_ref = (layout.root / "machine-ref").read_text(encoding="utf-8").strip()
        except FileNotFoundError as error:
            raise RuntimeError("OC Client machine identity is incomplete; run /oc repair") from error
    subject = resolve_project_root(args.root)
    result = inventory(subject)
    source_id = _source_id(machine_ref, subject.fingerprint, layout)
    store = CursorStore(layout)
    local = store.read(source_id)
    chunks, cursors = [], dict(local.get("candidate") or local.get("committed") or {})
    remaining = max(1, args.byte_budget)
    for descriptor in result["sessions"]:
        if remaining <= 0:
            break
        key = descriptor["segment_id"]
        chunk = read_delta(descriptor, cursors.get(key), byte_budget=remaining)
        chunks.append(chunk)
        cursors[key] = chunk["candidate_cursor"]
        remaining -= chunk["stats"]["bytes"]
    state = store.save_candidate(source_id, cursors)
    print(json.dumps({"schema": "oc.adoption.probe/1", "source_id": source_id,
                      "inventory": result, "chunks": chunks,
                      "candidate_cursor_digest": state["candidate_digest"],
                      "committed_cursor_digest": state.get("committed_digest", "")},
                     ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
