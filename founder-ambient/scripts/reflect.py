#!/usr/bin/env python3
"""reflect.py — 态势感知 digest runner(declared + derived → policy 求值 → situational)。

骑 reflect 范式(同 learning-loop Line B / oc-reflux-reflect.py),Hermes cron `--no-agent` 触发,零 LLM。
读 declared/*.local.md(frontmatter)+ derived/*.amb.yaml → 对 policies/ 的每条阈值求值 →
命中写 alerts + digest + context_for_brain → 落 situational/situational.local.yaml。

这是"policy 是数据、求值在 runner、不建引擎"的落地:policy 引擎 = 这 ~40 行 + 现成 cron。
ambient-officer role 之后读 situational 出规划提案。
用法:python founder-ambient/scripts/reflect.py [--dry]
"""
from __future__ import annotations
import argparse
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib


def _get(state: dict, path: str):
    """点路径取值,支持 list 过滤语法 a[k=v].b(简化:返回首个匹配)。"""
    cur = state
    for part in path.split("."):
        m = re.match(r"(\w+)\[(\w+)=([^\]]+)\]", part)
        if m and isinstance(cur, dict):
            arr = cur.get(m.group(1), [])
            cur = next((x for x in arr if str(x.get(m.group(2))) == m.group(3)), None)
        elif isinstance(cur, dict):
            cur = cur.get(part)
        else:
            return None
        if cur is None:
            return None
    return cur


def _cmp(op: str, lhs, rhs) -> bool:
    if lhs is None:
        return False
    try:
        if op == "gt":
            return lhs > rhs
        if op == "lt":
            return lhs < rhs
        if op == "gte":
            return lhs >= rhs
        if op == "lte":
            return lhs <= rhs
        if op == "eq":
            return lhs == rhs
        if op == "stale_for":
            return True  # 真实:解析 timestamp diff;占位骨架先记命中结构
    except TypeError:
        return False
    return False


def run(dry: bool) -> int:
    # declared→frontmatter(.md)、observed→derived(.yaml),由 _lib.load_state 按 kind 分派
    states = {name: _lib.load_state(name) for name in _lib.domains()}

    policy_files = _lib.manifest().get("policies", {}).get("files", [])
    alerts, digest = [], []
    for pf in policy_files:
        for pol in _lib.load_yaml(_lib.rel(pf)).get("policies", []):
            when = pol.get("when", {})
            val = _get(states.get(when.get("domain"), {}), when.get("path", ""))
            if _cmp(when.get("op"), val, when.get("value")):
                alerts.append({
                    "domain": when.get("domain"), "severity": pol.get("severity", "info"),
                    "message": pol.get("action", {}).get("message", pol["id"]), "policy": pol["id"],
                })
                digest.append(f"[{pol['id']}] {pol.get('action', {}).get('message', '')}")

    person = states.get("person", {})
    situational = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "alerts": alerts,
        "digest": digest or ["(无命中:无真实数据或全在阈值内)"],
        "context_for_brain": {
            "current_focus": (person.get("context") or {}).get("currently_focused_on", ""),
            "available_bandwidth": (person.get("context") or {}).get("bandwidth", "medium"),
            "blocking": [a["message"] for a in alerts if a["severity"] == "critical"],
        },
    }
    errs = _lib.validate(situational, _lib.load_schema("situational"))
    if errs:
        print("❌ situational 不合 schema:\n  " + "\n  ".join(errs))
        return 1
    if not dry:
        _lib.save_yaml(_lib.rel("situational/situational.local.yaml"), situational)
    print(f"✅ reflect: {len(alerts)} alerts, digest 写入 situational/situational.local.yaml")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="founder-ambient situational reflect")
    ap.add_argument("--dry", action="store_true")
    return run(ap.parse_args().dry)


if __name__ == "__main__":
    sys.exit(main())
