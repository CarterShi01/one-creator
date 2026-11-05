"""Mock-private adapter to the pinned Hermes native schedule store."""
from __future__ import annotations
import re
from pathlib import Path
from .domain import CronInvalid, CronNotFound

_cron_jobs = None
UPDATABLE = frozenset({"name", "prompt", "schedule", "deliver", "skills", "model",
                       "provider", "enabled", "script", "workdir"})


def register_cron_jobs(fn):
    global _cron_jobs
    _cron_jobs = fn


def _jobs():
    if _cron_jobs is None:
        raise RuntimeError("native schedule store is unavailable")
    return _cron_jobs()


def _as_dict(raw):
    return raw if isinstance(raw, dict) else dict(vars(raw)) if hasattr(raw, "__dict__") else None


def check_job_id(value):
    value = str(value or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9_.-]{0,63}", value):
        raise CronInvalid("invalid job_id")
    return value


def shape_detail(raw):
    row = raw or {}
    keys = {"id", "name", "schedule", "schedule_display", "state", "next_run_at",
            "last_run_at", "last_status", "last_error", "profile", "model", "provider",
            "deliver", "prompt", "script", "project_ref", "profile_ref", "last_session_ref"}
    return {**{key: row.get(key) for key in keys}, "enabled": bool(row.get("enabled", True)),
            "no_agent": bool(row.get("no_agent")), "skills": list(row.get("skills") or [])[:32]}


def detail(job_id):
    raw = _as_dict(_jobs().get_job(check_job_id(job_id)))
    if raw is None:
        raise CronNotFound("cron job not found")
    return shape_detail(raw)


def output_dir():
    root = getattr(_jobs(), "OUTPUT_DIR", None)
    if not root:
        raise RuntimeError("native output root is unavailable")
    return str(Path(root).resolve())


def _run_path(job_id, filename):
    job = check_job_id(job_id)
    if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}\.md", str(filename)):
        raise CronInvalid("invalid filename")
    root = Path(output_dir()).resolve()
    path = (root / job / filename).resolve()
    if not path.is_relative_to(root):
        raise CronInvalid("invalid filename")
    return path


def usage_metadata(text):
    head = str(text).split("## Response", 1)[0].split("# Response", 1)[0]
    result = {}
    for key, label in (("model", "Model(?: Used)?"), ("provider", "Provider")):
        match = re.search(r"\*\*" + label + r":\*\*\s*([^\n]+)", head, re.I)
        if match:
            result[key] = match[1].strip()
    for key, label in (("input_tokens", "input|in"), ("output_tokens", "output|out")):
        match = re.search(r"([0-9][0-9,]*)\s*(?:" + label + r")\b", head, re.I)
        if match:
            result[key] = int(match[1].replace(",", ""))
    if "input_tokens" in result or "output_tokens" in result:
        result["total_tokens"] = result.get("input_tokens", 0) + result.get("output_tokens", 0)
    for key, label in (("estimated_cost_usd", "Estimated cost|Cost"), ("duration_seconds", "Duration|Elapsed")):
        match = re.search(r"\*\*(?:" + label + r"):\*\*\s*[^\d\n]*([\d.]+)", head, re.I)
        if match:
            try:
                result[key] = float(match[1])
            except ValueError:
                pass
    return result


def snippet(text, limit=600):
    return re.split(r"(?m)^##? Response[^\n]*\n", str(text), maxsplit=1)[-1].strip()[:limit] or "(empty)"


def runs(job_id, offset=0, limit=50):
    job = check_job_id(job_id)
    try:
        offset, limit = max(0, int(offset)), max(1, min(500, int(limit)))
    except (TypeError, ValueError):
        raise CronInvalid("offset and limit must be integers") from None
    root = Path(output_dir())
    entries = []
    folder = (root / job).resolve()
    if not folder.is_relative_to(root):
        raise CronInvalid("invalid output directory")
    for candidate in folder.glob("*.md"):
        try:
            path = _run_path(job, candidate.name)
            entries.append((path.stat().st_mtime, path))
        except (OSError, CronInvalid):
            continue
    entries.sort(key=lambda row: row[0], reverse=True)
    page = []
    for modified, path in entries[offset:offset + limit]:
        try:
            page.append({"filename": path.name, "modified": modified, "size": path.stat().st_size,
                         "usage": usage_metadata(path.read_text(encoding="utf-8", errors="replace"))})
        except OSError:
            continue
    return {"job_id": job, "runs": page, "total": len(entries), "offset": offset}


def run_output(job_id, filename):
    path = _run_path(job_id, filename)
    if not path.is_file():
        raise CronNotFound("run not found")
    content = path.read_text(encoding="utf-8", errors="replace")
    return {"job_id": job_id, "filename": filename, "content": content,
            "snippet": snippet(content), "usage": usage_metadata(content)}


def create(prompt, schedule, name=None, deliver=None, skills=None, model=None, provider=None):
    if not str(prompt or "").strip() or not str(schedule or "").strip():
        raise CronInvalid("prompt and schedule are required")
    return shape_detail(_as_dict(_jobs().create_job(prompt=prompt, schedule=schedule,
        name=name or None, deliver=deliver or "local", skills=list(skills or []),
        model=model or None, provider=provider or None)))


def update(job_id, updates):
    payload = {key: (value or None) if key in {"model", "provider"} else value
               for key, value in updates.items() if key in UPDATABLE and
               (value is not None or key in {"model", "provider"})}
    if not payload:
        raise CronInvalid("no updatable fields provided")
    raw = _jobs().update_job(check_job_id(job_id), payload)
    if not raw:
        raise CronNotFound("cron job not found")
    return shape_detail(_as_dict(raw))


def delete(job_id):
    job = check_job_id(job_id)
    if not _jobs().remove_job(job):
        raise CronNotFound("cron job not found")
    return {"ok": True, "job_id": job}


def pause(job_id, reason=None):
    raw = _jobs().pause_job(check_job_id(job_id), reason=reason)
    if not raw:
        raise CronNotFound("cron job not found")
    return shape_detail(_as_dict(raw))


def resume(job_id):
    raw = _jobs().resume_job(check_job_id(job_id))
    if not raw:
        raise CronNotFound("cron job not found")
    return shape_detail(_as_dict(raw))