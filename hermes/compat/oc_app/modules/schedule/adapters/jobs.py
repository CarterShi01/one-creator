"""Hermes-backed physical job adapter for the Schedule domain.

Source of truth: the same underlying cron jobs store the webui's own
cron API reads and writes. OC and the webui are two peer-level
consumers, with no dependency on each other.  These operations execute
inside the Hermes Schedule Provider host; OC App reaches that host over
the private provider protocol instead of importing Hermes in-process.

## Division of labor with the cron adapter (don't conflate the two)

| | the cron adapter | this module |
|---|---|---|
| direction | read-only | read and write |
| exit point | goes into the snapshot (resident, feeding every cockpit consumer) | on demand (called only when a specific job is opened) |
| body/prompt | never exposed (egress exposes only whether a prompt exists) | exposed (editing a job requires seeing it first) |
| gate | none (the snapshot is already a projection) | founder-console exclusive |

A job's body is only ever exposed on the on-demand path, never entering
the snapshot — the same discipline used elsewhere for a card's own body
being its single exit point. A snapshot is always metadata-only.

## Cost discipline

This whole module is Zone 0 data operations only: reading and writing
the jobs file, reading run-output markdown files, never calling a
model. The only thing that ever triggers a model is a separate
"run now" module, deliberately kept in its own file so this rule stays
true for everything in this one.

"""
import os
import re

from hermes.instances.cron.domain import CronInvalid, CronNotFound

_cron_jobs = None


def register_cron_jobs(fn):
    """Bind the provider's public job-store port at process composition."""
    global _cron_jobs
    _cron_jobs = fn if callable(fn) else None

# matches the webui's own pattern exactly. A job id is normally 12 hex
# characters, but this is deliberately loosened slightly in case
# upstream's format ever changes — the point isn't how strict this is,
# it's that it blocks a parent-directory traversal sequence
_JOB_ID = re.compile(r"^[A-Za-z0-9_-][A-Za-z0-9_.-]{0,63}$")
# a run-output filename: <timestamp>.md. Same principle — trusts only
# an allowlist, never a blocklist
_FILENAME = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}\.md$")


def _jobs():
    if _cron_jobs is None:
        raise RuntimeError("Hermes cron jobs provider is not configured")
    return _cron_jobs()


def check_job_id(job_id):
    """Guards a job id. Fails closed: raises on a malformed shape, never
    proceeding on a best-effort basis.

    Without this gate, a job id like a parent-directory traversal
    sequence would let a caller enumerate filenames in directories
    adjacent to the output directory. The pattern allows anything except
    a leading dot, so a single or double dot still needs to be excluded
    explicitly.
    """
    value = str(job_id or "").strip()
    if not value or value in (".", "..") or not _JOB_ID.match(value):
        raise CronInvalid("invalid job_id")
    return value


def output_dir():
    """The run-output root directory.

    Read from the upstream jobs module's own constant, never assembled
    by concatenating a home-directory path here — computing it
    independently would create a second, competing source of truth for
    "where output lives," and the moment upstream ever changed how it
    pins that path, the two would silently diverge — the webui reading
    the new location while the cockpit kept reading the old one, with
    neither side raising an error. Falls back only when upstream truly
    has no such attribute at all, and that fallback is explicit.
    """
    root = getattr(_jobs(), "OUTPUT_DIR", None)
    if root:
        return os.path.abspath(str(root))
    raise RuntimeError("Hermes cron jobs provider did not expose OUTPUT_DIR")


def _run_path(job_id, filename):
    """Converts a (job_id, filename) pair into an absolute path. Doubly
    fail-closed: a shape allowlist plus a real-path containment check.

    Both are needed: the pattern blocks most attempts, and a
    containment check performed after resolving the real path blocks the
    remaining class involving symbolic links — the string that gets
    validated and the path that actually gets opened aren't guaranteed
    to be the same thing, a classic check-then-use gap.
    """
    job = check_job_id(job_id)
    name = str(filename or "").strip()
    if not name or not _FILENAME.match(name):
        raise CronInvalid("invalid filename")
    root = os.path.realpath(output_dir())
    path = os.path.realpath(os.path.join(root, job, name))
    if path != root and not path.startswith(root + os.sep):
        raise CronInvalid("invalid filename")
    return path


# run-output parsing, ported from the webui's own route module,
# behavior matched line for line
# ported rather than called directly, since those two functions are
# private to the webui's own module — the standing rule against coupling
# to an upstream private surface. Both are pure string-to-dict/string
# functions, cheap to port and testable offline, worth the duplication

def usage_metadata(text):
    """Parses token and cost metadata out of a cron output markdown file's
    front matter.

    Matches the webui's own usage-metadata parser. Every field is
    optional — a field that can't be parsed simply doesn't appear in the
    result, never filled with zero: a cost displayed as $0.00 and "cost
    wasn't recorded this run" are two different facts.
    """
    head = str(text or "").split("## Response", 1)[0].split("# Response", 1)[0]
    usage = {}

    def _intish(value):
        cleaned = re.sub(r"[^0-9]", "", value or "")
        return int(cleaned) if cleaned else None

    def _floatish(value):
        match = re.search(r"[-+]?\d+(?:\.\d+)?", (value or "").replace(",", ""))
        return float(match.group(0)) if match else None

    for raw_line in head.splitlines():
        line = raw_line.strip()
        model = re.match(r"\*\*(?:Model|Model Used):\*\*\s*(.+)$", line, re.I)
        if model:
            usage["model"] = model.group(1).strip()
            continue
        provider = re.match(r"\*\*Provider:\*\*\s*(.+)$", line, re.I)
        if provider:
            usage["provider"] = provider.group(1).strip()
            continue
        cost = re.match(r"\*\*(?:Estimated cost|Cost):\*\*\s*(.+)$", line, re.I)
        if cost:
            value = _floatish(cost.group(1))
            if value is not None:
                usage["estimated_cost_usd"] = value
            continue
        duration = re.match(r"\*\*(?:Duration|Elapsed):\*\*\s*(.+)$", line, re.I)
        if duration:
            value = _floatish(duration.group(1))
            if value is not None:
                usage["duration_seconds"] = value
            continue
        tokens = re.match(r"\*\*Tokens:\*\*\s*(.+)$", line, re.I)
        if tokens:
            value = tokens.group(1)
            got_in = re.search(r"([0-9][0-9,]*)\s*(?:input|in)\b", value, re.I)
            got_out = re.search(r"([0-9][0-9,]*)\s*(?:output|out)\b", value, re.I)
            got_total = re.search(r"([0-9][0-9,]*)\s*(?:total\s*)?tokens?\b", value, re.I)
            if got_in:
                usage["input_tokens"] = _intish(got_in.group(1))
            if got_out:
                usage["output_tokens"] = _intish(got_out.group(1))
            if got_total and "total_tokens" not in usage:
                usage["total_tokens"] = _intish(got_total.group(1))

    if "total_tokens" not in usage:
        total = sum(int(usage.get(k) or 0) for k in ("input_tokens", "output_tokens"))
        if total:
            usage["total_tokens"] = total
    return usage


def snippet(text, limit=600):
    """Takes the body after a Response heading as a preview. Matches the
webui's own snippet function."""
    lines = str(text or "").split("\n")
    index = -1
    for i, line in enumerate(lines):
        if line.startswith("## Response") or line.startswith("# Response"):
            index = i
            break
    body = ("\n".join(lines[index + 1:]) if index >= 0 else "\n".join(lines)).strip()
    return body[:limit] or "(empty)"


# reads

def _as_dict(job):
    if isinstance(job, dict):
        return job
    return dict(vars(job)) if hasattr(job, "__dict__") else None


def detail(job_id):
    """One job's on-demand detail, including its body — prompt or script.

    This is the single exit point for a cron job's own body. A
    constructive allowlist — whatever isn't picked doesn't exist:
    workdir is never exposed, since it's a private host's absolute
    path, topology rather than state, the same criterion applied
    elsewhere to error text; toast_notifications is never exposed,
    since it's a webui UI preference irrelevant to the cockpit.
    """
    value = check_job_id(job_id)
    raw = _as_dict(_jobs().get_job(value))
    if raw is None:
        raise CronNotFound("cron job not found")
    return shape_detail(raw)


def shape_detail(raw):
    """Converts a raw dict into the detail projection. Kept as its own
function so a selftest can feed it a malformed dict directly to verify
the allowlist, with no dependency installed."""
    j = raw or {}
    enabled = bool(j.get("enabled", True))
    skills = [str(s)[:64] for s in (j.get("skills") or []) if str(s or "").strip()][:32]
    shaped = {
        "id": str(j.get("id") or "")[:64],
        "name": str(j.get("name") or "")[:160],
        "schedule": str(j.get("schedule") or "")[:120],
        "schedule_display": str(j.get("schedule_display") or "")[:160] or None,
        "enabled": enabled,
        "state": str(j.get("state") or "")[:40] or None,
        "next_run_at": j.get("next_run_at") or None,
        "last_run_at": j.get("last_run_at") or None,
        "last_status": str(j.get("last_status") or "")[:40] or None,
        "last_error": str(j.get("last_error") or "")[:2000] or None,
        "profile": str(j.get("profile") or "")[:64] or None,
        "model": str(j.get("model") or "")[:64] or None,
        "provider": str(j.get("provider") or "")[:64] or None,
        "deliver": str(j.get("deliver") or "")[:64] or None,
        "skills": skills,
        "no_agent": bool(j.get("no_agent")),
        # the body — exposed only on this on-demand path, never
        # entering the snapshot
        "prompt": str(j.get("prompt") or "") or None,
        "script": str(j.get("script") or "") or None,
    }
    # Relations are optional and only leave the provider when it supplies an
    # explicit semantic identity. Display names above are never promoted into
    # synthetic refs.
    for key in ("project_ref", "profile_ref", "last_session_ref"):
        if isinstance(j.get(key), str) and j[key].strip():
            shaped[key] = j[key][:2048]
    return shaped


def runs(job_id, offset=0, limit=50):
    """A job's run history: file listing plus usage, never including the body.

    The body has its own dedicated function instead — a list view
    renders dozens of runs at once, and attaching every entry's body
    would mean stuffing an entire directory's worth of agent output into
    a single response.
    """
    value = check_job_id(job_id)
    try:
        offset = max(0, int(offset))
        limit = max(1, min(500, int(limit)))
    except (TypeError, ValueError):
        raise CronInvalid("offset and limit must be integers")

    folder = os.path.join(output_dir(), value)
    if not os.path.isdir(folder):
        # a missing directory means this job has never run — an
        # authoritative empty result, not a lookup failure
        return {"job_id": value, "runs": [], "total": 0, "offset": offset}

    names = [n for n in os.listdir(folder) if n.endswith(".md")]
    entries = []
    for name in names:
        path = os.path.join(folder, name)
        try:
            entries.append((os.stat(path).st_mtime, name, path))
        except OSError:
            continue  # deleted between listing and stat; skipped
            # rather than crashing the whole page
    entries.sort(key=lambda item: item[0], reverse=True)

    page = []
    for mtime, name, path in entries[offset:offset + limit]:
        try:
            size = os.path.getsize(path)
            with open(path, encoding="utf-8", errors="replace") as handle:
                usage = usage_metadata(handle.read())
        except OSError:
            continue
        page.append({"filename": name, "size": size, "modified": mtime, "usage": usage})
    return {"job_id": value, "runs": page, "total": len(entries), "offset": offset}


def run_output(job_id, filename):
    """One run's output: full body, preview, and usage."""
    path = _run_path(job_id, filename)
    if not os.path.isfile(path):
        raise CronNotFound("run not found")
    with open(path, encoding="utf-8", errors="replace") as handle:
        content = handle.read()
    return {
        "job_id": str(job_id),
        "filename": str(filename),
        "content": content,
        "snippet": snippet(content),
        "usage": usage_metadata(content),
    }


# writes

def create(prompt, schedule, name=None, deliver=None, skills=None, model=None, provider=None):
    """Creates a new job. The parameter set matches the webui's own create
    handler, since the upstream create function only accepts these seven.

    prompt is free text, and it becomes an agent instruction on a
    schedule, with nobody in the loop to review it. This path is
    therefore reachable only from the founder console, and never enters
    the broader panel surface — letting an LLM create scheduled prompts
    of its own would turn the injection surface into something that can
    self-replicate.
    """
    if not str(prompt or "").strip():
        raise CronInvalid("prompt is required")
    if not str(schedule or "").strip():
        raise CronInvalid("schedule is required")
    job = _jobs().create_job(
        prompt=prompt,
        schedule=schedule,
        name=name or None,
        deliver=deliver or "local",
        skills=list(skills or []),
        model=model or None,
        provider=provider or None,
    )
    return shape_detail(_as_dict(job) or {})


# a closed set of editable fields — deliberately not "forward the body
# unchanged": the upstream update function accepts any key at all, while
# the cockpit shouldn't be able to touch fields owned by the scheduler
# itself, such as id, last-run time, or repeat-completion state
UPDATABLE = frozenset({
    "name", "prompt", "schedule", "deliver", "skills",
    "model", "provider", "enabled", "script", "workdir",
})


def update(job_id, updates):
    """Edits a job. Normalization matches the webui's own update handler:

    model and provider passed as an empty string become None — the only
    way to express "clear this override."
    Any other key passed as None is dropped entirely, meaning "leave
    this field alone," not "clear it." Distinguishing the two matters: a
    field a frontend form simply left blank and a field explicitly
    cleared can't be allowed to collapse into the same behavior.
    """
    value = check_job_id(job_id)
    payload = {}
    for key, raw in (updates or {}).items():
        if key not in UPDATABLE:
            continue
        if key in ("model", "provider"):
            payload[key] = raw if raw else None
        elif raw is not None:
            payload[key] = raw
    if not payload:
        raise CronInvalid("no updatable fields provided")
    job = _jobs().update_job(value, payload)
    if not job:
        raise CronNotFound("cron job not found")
    return shape_detail(_as_dict(job) or {})


def delete(job_id):
    value = check_job_id(job_id)
    if not _jobs().remove_job(value):
        raise CronNotFound("cron job not found")
    return {"ok": True, "job_id": value}


def pause(job_id, reason=None):
    value = check_job_id(job_id)
    job = _jobs().pause_job(value, reason=reason)
    if not job:
        raise CronNotFound("cron job not found")
    return shape_detail(_as_dict(job) or {})


def resume(job_id):
    value = check_job_id(job_id)
    job = _jobs().resume_job(value)
    if not job:
        raise CronNotFound("cron job not found")
    return shape_detail(_as_dict(job) or {})
