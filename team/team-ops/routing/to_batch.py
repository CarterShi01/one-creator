#!/usr/bin/env python3
"""ADR 0016 — convert a labeled probe CSV into a batch_runner dataset (jsonl).

Native ``batch_runner.py`` (Hermes) is the eval ENGINE we reuse instead of the bespoke run_local.py:
it runs the real agent over a jsonl dataset in parallel, with checkpointing + trajectory capture.
For routing eval, run the cto profile over these prompts and read back the assignee; for execution
eval, run the assignee profile over the card and check the deliverable.

Usage:  python3 to_batch.py <probe.csv> <out.jsonl>
Then (on a live Hermes container):
  python3 batch_runner.py --dataset_file=<out.jsonl> --run_name=route_eval   # + cto profile/distribution
  python3 score_native.py <probe.csv> --mode native                          # score the assignees
"""
import csv, json, sys

probe, out = sys.argv[1], sys.argv[2]
n = 0
with open(out, "w", encoding="utf-8") as f:
    for i, r in enumerate(csv.DictReader(open(probe, encoding="utf-8"))):
        task = (r.get("task") or "").strip()
        if not task:
            continue
        f.write(json.dumps({
            "id": f"probe-{i}",
            "prompt": f"把这条任务路由给最该 OWN 它的角色,只回角色名:{task}",
            "expected_role": (r.get("expected_role") or "").strip(),
        }, ensure_ascii=False) + "\n")
        n += 1
print(f"to_batch: {n} 行 → {out}(喂 batch_runner;assignee 用 score_native --mode native 打分)")
