#!/usr/bin/env python3
"""Reconcile source-controlled schedules into the isolated Cron Hermes Home."""
from __future__ import annotations

import argparse
import json
import os
import stat
import sys
from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parent
MANIFEST = ROOT / "jobs.json"


def _desired() -> dict:
    value = json.loads(MANIFEST.read_text(encoding="utf-8"))
    if value.get("schema") != "oc.hermes-cron-schedules/1":
        raise ValueError("unsupported schedule manifest")
    return value


def _install_script(source: Path, destination: Path, *, check: bool) -> bool:
    body = source.read_bytes()
    current = destination.read_bytes() if destination.is_file() else None
    executable = bool(destination.stat().st_mode & stat.S_IXUSR) if destination.exists() else False
    changed = current != body or not executable
    if changed and not check:
        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary = destination.with_suffix(destination.suffix + ".tmp")
        temporary.write_bytes(body)
        temporary.chmod(0o755)
        os.replace(temporary, destination)
    return changed


def _timezone_drift(job: dict) -> bool:
    """Detect next-run values computed before the declared container TZ applied."""
    schedule = job.get("schedule") or {}
    raw = str(job.get("next_run_at") or "")
    if not isinstance(schedule, dict) or schedule.get("kind") != "cron" or not raw:
        return False
    try:
        stamp = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return True
    expected = datetime.fromtimestamp(stamp.timestamp()).astimezone().utcoffset()
    return stamp.utcoffset() != expected


def reconcile(*, check: bool = False) -> dict:
    from cron import jobs as cron_jobs

    manifest = _desired()
    expected_timezone = str(manifest.get("timezone") or "")
    if expected_timezone and os.environ.get("TZ") != expected_timezone:
        raise RuntimeError(
            f"system schedule timezone mismatch: TZ={os.environ.get('TZ')!r}, "
            f"expected {expected_timezone!r}"
        )
    home = Path(os.environ.get("HERMES_HOME", str(Path.home() / ".hermes")))
    scripts = home / "scripts"
    existing = cron_jobs.load_jobs()
    by_name: dict[str, list[dict]] = {}
    for row in existing:
        by_name.setdefault(str(row.get("name") or ""), []).append(row)
    duplicates = sorted(name for name, rows in by_name.items() if name and len(rows) > 1)
    if duplicates:
        raise RuntimeError("duplicate schedule names:" + ",".join(duplicates))

    result = {"created": [], "updated": [], "paused": [], "unchanged": [],
              "scripts": [], "check": check}
    fields = ("schedule", "prompt", "script", "deliver", "workdir", "no_agent",
              "skills", "enabled_toolsets", "model", "provider", "reasoning_effort")
    for desired in manifest.get("jobs") or []:
        name = str(desired["name"])
        script = str(desired.get("script") or "") or None
        prompt_file = str(desired.get("prompt_file") or "") or None
        if bool(script) == bool(prompt_file):
            raise ValueError("system schedule must declare exactly one script or prompt_file")
        prompt = None
        if script:
            if "/" in script or script.startswith("."):
                raise ValueError("system schedule script must be a basename")
            if _install_script(ROOT / "scripts" / script, scripts / script, check=check):
                result["scripts"].append(script)
        else:
            if "/" in prompt_file or prompt_file.startswith("."):
                raise ValueError("system schedule prompt_file must be a basename")
            prompt = (ROOT / "prompts" / prompt_file).read_text(encoding="utf-8").strip()
            if not prompt:
                raise ValueError("system schedule prompt must not be empty")
        expected = {
            "schedule": desired["schedule"], "prompt": prompt or "", "script": script,
            "deliver": str(desired.get("deliver") or "local"),
            "workdir": str(desired.get("workdir") or "") or None,
            "no_agent": bool(desired.get("no_agent", bool(script))),
            "skills": list(desired.get("skills") or []),
            "enabled_toolsets": list(desired.get("enabled_toolsets") or []) or None,
            "model": str(desired.get("model") or "") or None,
            "provider": str(desired.get("provider") or "") or None,
            "reasoning_effort": str(desired.get("reasoning_effort") or "") or None,
        }
        rows = by_name.get(name) or []
        if not rows:
            if check:
                result["created"].append(name)
                continue
            made = cron_jobs.create_job(expected["prompt"], str(expected["schedule"]),
                name=name, deliver=expected["deliver"], script=expected["script"],
                workdir=expected["workdir"], no_agent=expected["no_agent"],
                skills=expected["skills"], enabled_toolsets=expected["enabled_toolsets"],
                model=expected["model"], provider=expected["provider"],
                reasoning_effort=expected["reasoning_effort"])
            if not desired.get("enabled", True):
                cron_jobs.pause_job(str(made["id"]), "disabled by OC system schedule manifest")
            result["created"].append(name)
            continue
        current = rows[0]
        def current_value(field: str):
            value = current.get(field)
            # Hermes persists cron expressions as a typed schedule object.
            if field == "schedule" and isinstance(value, dict):
                return value.get("expr")
            return value

        updates = {field: expected.get(field) for field in fields
                   if current_value(field) != expected.get(field)}
        if _timezone_drift(current):
            updates["schedule"] = desired["schedule"]
        enabled = bool(desired.get("enabled", True))
        if updates or bool(current.get("enabled", True)) != enabled:
            if not check:
                if updates:
                    cron_jobs.update_job(str(current["id"]), updates)
                if enabled:
                    cron_jobs.resume_job(str(current["id"]))
                else:
                    cron_jobs.pause_job(str(current["id"]), "disabled by OC system schedule manifest")
            result["updated"].append(name)
        else:
            result["unchanged"].append(name)

    for retired in manifest.get("retired") or []:
        name = str(retired.get("name") or "")
        for row in by_name.get(name) or []:
            if bool(row.get("enabled", True)):
                if not check:
                    cron_jobs.pause_job(str(row["id"]), str(retired.get("reason") or "retired"))
                result["paused"].append(name)
    return result


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    options = parser.parse_args(argv)
    result = reconcile(check=options.check)
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    dirty = bool(result["created"] or result["updated"] or result["paused"] or result["scripts"])
    return 1 if options.check and dirty else 0


if __name__ == "__main__":
    raise SystemExit(main())
