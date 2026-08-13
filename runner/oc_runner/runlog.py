#!/usr/bin/env python3
"""oc_runner/runlog.py — local JSONL run logs for `oc run`."""
from __future__ import annotations

import json
import os
import time


def now_iso():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def safe_part(value):
    text = str(value or "unknown")
    out = []
    for ch in text:
        out.append(ch if ch.isalnum() or ch in "._-" else "_")
    return "".join(out)[:96] or "unknown"


class RunLog:
    def __init__(self, root, *, project, board, card_id, run_id):
        day = time.strftime("%Y-%m-%d", time.gmtime())
        self.dir = os.path.join(os.path.expanduser(root), safe_part(project), day)
        os.makedirs(self.dir, mode=0o700, exist_ok=True)
        try:
            os.chmod(self.dir, 0o700)
        except OSError:
            pass
        self.path = os.path.join(
            self.dir,
            "%s-%s-%s.jsonl" % (safe_part(board), safe_part(card_id), safe_part(run_id)),
        )

    def append(self, kind, payload):
        row = {"at": now_iso(), "kind": kind, "payload": payload}
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
        try:
            os.chmod(self.path, 0o600)
        except OSError:
            pass
        return row


def prune(root, keep_days):
    root = os.path.expanduser(root)
    try:
        keep = max(1, int(keep_days or 30))
    except (TypeError, ValueError):
        keep = 30
    cutoff = time.time() - keep * 24 * 3600
    removed = 0
    if not os.path.isdir(root):
        return 0
    for base, _dirs, files in os.walk(root):
        for name in files:
            if not name.endswith(".jsonl"):
                continue
            path = os.path.join(base, name)
            try:
                if os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
            except OSError:
                pass
    return removed
