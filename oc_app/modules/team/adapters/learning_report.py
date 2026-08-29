#!/usr/bin/env python3
"""Current Team learning-governance report.

Facts come from Team DraftDecision, current Contexture Team declarations, the OC
usage ledger, and the Hermes Provider metadata API.  The report does not scan
retired ``team/`` source trees or Provider Home.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time

from . import hermes_usage, usage, usage_sweep
from substrate.tool_access.providers.lark.notification import send_text
from storage import paths as storage_paths

DAY = 86_400
REPORT_STATE = "learning-report-state.json"


def _timestamp(value) -> float:
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value or "").strip()
    if not text:
        return 0.0
    try:
        from datetime import datetime
        return datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return 0.0


def _skill_drafts(drafts) -> list[dict]:
    return [row for row in drafts or () if row.get("target_scope") == "resource"
            and str(row.get("kind") or "") in {"skill", "skill_candidate"}]


def _provider_metabolism(entries: dict[str, dict]) -> dict:
    states: dict[str, int] = {}
    pinned = 0
    for skills in entries.values():
        for entry in skills.values():
            state = str(entry.get("state") or "unknown")
            states[state] = states.get(state, 0) + 1
            pinned += int(bool(entry.get("pinned")))
    return {"states": states, "pinned": pinned}


def build_report(*, now=None, days=7, drafts=(), declared_skills=(), ledger=None,
                 sweep=None, provider_entries=None) -> str:
    now = float(now if now is not None else time.time())
    start = now - days * DAY
    candidates = _skill_drafts(drafts)
    created = [row for row in candidates if _timestamp(row.get("created_at")) >= start]
    approved = [row for row in candidates if row.get("status") == "approved"]
    approved_window = [row for row in approved
                       if _timestamp((row.get("decision") or {}).get("at")) >= start]
    declared = {str(name) for name in declared_skills}
    applied = sorted({str(row.get("name")) for row in approved
                      if str(row.get("name")) in declared})
    pending = [row for row in candidates if row.get("status") == "pending"]

    events = usage.read_events(path=ledger, since_ts=now - 30 * DAY, kinds={"skill"})
    activated = {str(row.get("name")) for row in events
                 if row.get("outcome") not in usage.FAIL_OUTCOMES}
    active_applied = sorted(set(applied) & activated)

    if sweep is None:
        try:
            sweep_results, sweep_at = usage_sweep.read_state()
        except Exception:
            sweep_results, sweep_at = None, 0.0
    else:
        sweep_results, sweep_at = sweep

    provider_error = None
    if provider_entries is None:
        try:
            provider_entries = hermes_usage.usage_entries()
        except Exception as error:  # noqa: BLE001 - render unavailable explicitly
            provider_entries = {}
            provider_error = type(error).__name__
    metabolism = _provider_metabolism(provider_entries)

    def age(ts):
        if not ts:
            return "n/a"
        hours = max(0.0, now - float(ts)) / 3600
        return f"{hours / 24:.1f}d" if hours >= 24 else f"{hours:.1f}h"

    total = len(applied)
    active = len(active_applied)
    lines = [
        f"# Team 学习治理周报 {time.strftime('%Y-%m-%d', time.localtime(now))}(近 {days} 天)",
        "",
        f"**北极星(已应用 skill 的 30 天激活率)**:{active}/{total}"
        + (f"({active / total:.0%})" if total else "(暂无已应用的学习型 skill)"),
        "",
        "## 沉淀漏斗",
        "",
        f"- 新建 skill draft:{len(created)}",
        f"- 本期批准:{len(approved_window)}",
        f"- 已批准且已进入当前 Contexture Team 声明:{len(applied)}",
        f"- 待人审:{len(pending)}",
        "",
        "## 复利",
        "",
    ]
    if applied:
        for name in applied:
            lines.append(f"- {name}:" + ("近 30 天已激活" if name in activated else "⚠️ 近 30 天零激活"))
    else:
        lines.append("(暂无从批准 draft 应用到 Team 声明的 skill)")
    lines += [
        "",
        "## Hermes 原生 skill 代谢",
        "",
        (f"- 状态分布:{metabolism['states'] or '空'} · pinned:{metabolism['pinned']}"
         if provider_error is None else f"- unavailable:{provider_error}"),
        "",
        "## 健康",
        "",
        f"- usage sweep 最近成功:{age(sweep_at)} 前" if sweep_at else "- usage sweep:**从未成功或状态不可读 ⚠️**",
        f"- usage sweep 探头:{sorted((sweep_results or {}).keys()) or 'n/a'}",
        "- 学习晋级仍需人审并经 PR/apply；报告不会自动提升 Team 声明。",
        "",
    ]
    return "\n".join(lines)


def deliver(text: str) -> dict:
    """Write the report to Notebook and send a short Lark summary."""
    result = {}
    notebook = os.environ.get("OC_NOTEBOOK_DIR") or "/notebook"
    try:
        directory = os.path.join(notebook, "reports")
        os.makedirs(directory, exist_ok=True)
        path = os.path.join(directory, f"learning-weekly-{time.strftime('%Y-%m-%d')}.md")
        with open(path, "w", encoding="utf-8") as stream:
            stream.write(text)
        result["notebook"] = path
    except OSError as error:
        result["notebook_error"] = str(error)
    try:
        ok, detail = send_text("📚 Team 学习治理周报\n" + "\n".join(text.splitlines()[:12])
                               + "\n(全文在 Notebook reports/)")
        result["lark"] = detail if ok else "failed: " + detail
    except Exception as error:  # noqa: BLE001 - one delivery must not hide the other
        result["lark_error"] = str(error)
    return result


def delivery_ok(delivery: dict) -> bool:
    """A successful report must reach both durable Notebook and Lark."""
    return not (delivery.get("notebook_error") or delivery.get("lark_error")
                or str(delivery.get("lark") or "").startswith("failed:")
                or not delivery.get("notebook") or not delivery.get("lark"))


def write_receipt(delivery: dict, *, now=None) -> str:
    path = storage_paths.oc_ledger(REPORT_STATE, ensure_dir=True)
    payload = {"at": float(now if now is not None else time.time()),
               "ok": delivery_ok(delivery), "delivery": delivery}
    temporary = path + ".tmp"
    with open(temporary, "w", encoding="utf-8") as stream:
        json.dump(payload, stream, ensure_ascii=False, sort_keys=True)
        stream.write("\n")
    os.replace(temporary, path)
    return path


def _facts():
    from oc_app.bootstrap.services import ApplicationServices
    services = ApplicationServices(principal="learning-report", founder=True)
    drafts = services.team_api.list_drafts(status="").get("drafts") or []
    skills = [row["name"] for row in services.team_api.list_resources("skill").get("resources") or []]
    return drafts, skills


def _selftest() -> int:
    now = 1_800_000_000
    drafts = [
        {"name": "active-skill", "kind": "skill_candidate", "target_scope": "resource",
         "status": "approved", "created_at": "2027-01-14T08:00:00+00:00",
         "decision": {"at": "2027-01-14T09:00:00+00:00"}},
        {"name": "waiting-skill", "kind": "skill_candidate", "target_scope": "resource",
         "status": "pending", "created_at": "2027-01-14T08:00:00+00:00"},
    ]
    import tempfile
    ledger = os.path.join(tempfile.mkdtemp(), "usage.jsonl")
    usage.record("active-skill", kind="skill", hand="hermes", path=ledger, ts=now - DAY)
    report = build_report(now=now, drafts=drafts, declared_skills={"active-skill"}, ledger=ledger,
                          sweep=({"hermes": {}}, now - 3600),
                          provider_entries={"dev": {"x": {"state": "active", "pinned": True}}})
    assert "1/1(100%)" in report
    assert "待人审:1" in report
    assert "状态分布:{'active': 1} · pinned:1" in report
    print("learning report: current Team draft and Provider contracts pass")
    return 0


def main(argv=None) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    if "--selftest" in arguments:
        return _selftest()
    parser = argparse.ArgumentParser()
    parser.add_argument("--days", type=int, default=7)
    parser.add_argument("--deliver", action="store_true")
    options = parser.parse_args(arguments)
    drafts, skills = _facts()
    text = build_report(days=options.days, drafts=drafts, declared_skills=skills)
    print(text)
    if options.deliver:
        result = deliver(text)
        write_receipt(result)
        print("\n---\n" + json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
