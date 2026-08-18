"""Public read boundary for observed activity: presence, panorama and candidates.

Every function here is pure. Rows come in as arguments, foreign facts come in as
arguments, and a projection comes out. Nothing in this module opens a database,
resolves a path or knows that Backlog, leases or teams exist — those belong to
whoever calls it. That is what makes the whole domain testable offline, and it is
the same boundary `infra/api.py` holds for declarations.

The one judgement encoded here is **staleness**, and it has a single rule: a row
older than its kind's threshold is `unknown`, never `offline`. "I have not heard
from it" and "it is not working" are different claims, and only the second one
would justify acting.
"""

import datetime as DT
import fnmatch
import os

import yaml


HERE = os.path.dirname(os.path.abspath(__file__))
CORE = os.path.join(HERE, "core")

# Freshness of a row, in three values. `fresh`/`stale` are facts about the clock;
# `unknown` is what a consumer must treat both `stale` and "no row at all" as.
FRESH, STALE, UNKNOWN = "fresh", "stale", "unknown"


class ActivityDeclarationError(ValueError):
    """`core/scan.yaml` does not satisfy the contract this module relies on."""


def _load_yaml(path):
    with open(path, encoding="utf-8") as stream:
        return yaml.safe_load(stream) or {}


def policy(core_dir=None):
    """Return the scan/presence/candidate policy, validated on the way out.

    Validated here rather than at the call site because every consumer would
    otherwise repeat the same three checks, and the one that forgets is the one
    that silently runs with a zero threshold.
    """
    document = _load_yaml(os.path.join(core_dir or CORE, "scan.yaml"))
    presence = dict(document.get("presence") or {})
    scan = dict(document.get("scan") or {})
    candidates = dict(document.get("candidates") or {})
    for section, key in (("presence", "runner_seconds"),
                         ("presence", "interactive_seconds"),
                         ("scan", "retention_days"),
                         ("candidates", "min_turns"),
                         ("candidates", "window_days")):
        source = {"presence": presence, "scan": scan, "candidates": candidates}[section]
        value = source.get(key)
        if not isinstance(value, int) or value <= 0:
            raise ActivityDeclarationError(
                "scan.yaml %s.%s must be a positive integer, got %r" % (section, key, value))
    if scan.get("retention_days") < candidates.get("window_days"):
        # A candidate window wider than retention ranks directories whose
        # evidence has already been deleted: the list would name a directory and
        # then be unable to show a single session behind it.
        raise ActivityDeclarationError(
            "scan.retention_days (%s) must not be shorter than candidates.window_days (%s)"
            % (scan.get("retention_days"), candidates.get("window_days")))
    return {"presence": presence, "scan": scan, "candidates": candidates}


# ── Time helpers ────────────────────────────────────────────────────────────
def parse(stamp):
    """Parse an ISO-8601 stamp into an aware datetime, or None when unusable.

    Unparseable is never coerced to "now" or to epoch: both would invent a
    freshness this domain does not have. Callers receive None and report unknown.
    """
    text = str(stamp or "").strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        value = DT.datetime.fromisoformat(text)
    except ValueError:
        return None
    return value if value.tzinfo else value.replace(tzinfo=DT.timezone.utc)


def _age_seconds(stamp, now):
    moment = parse(stamp)
    if moment is None:
        return None
    return (now - moment).total_seconds()


def now_utc():
    return DT.datetime.now(DT.timezone.utc)


def iso(moment=None):
    return (moment or now_utc()).isoformat().replace("+00:00", "Z")


# ── Presence ────────────────────────────────────────────────────────────────
def freshness(row, *, now, policy_document):
    """Classify one presence row against its kind's threshold."""
    presence = policy_document.get("presence") or {}
    limit = (presence.get("interactive_seconds")
             if str(row.get("kind")) == "interactive"
             else presence.get("runner_seconds"))
    age = _age_seconds(row.get("last_seen"), now)
    if age is None or limit is None:
        return UNKNOWN, age
    return (FRESH if age <= float(limit) else STALE), age


def presence(rows, *, now=None, policy_document=None, kind=None):
    """Project presence rows for a reader, newest first.

    `health` is what the seat said about itself; `freshness` is what the clock
    says about that statement. Both are reported, and they are never merged: a
    seat can be `ok` and stale (it died right after saying it was fine), which is
    precisely the case a merged field would hide.
    """
    now = now or now_utc()
    policy_document = policy_document or policy()
    out = []
    for row in rows or []:
        if kind and str(row.get("kind")) != kind:
            continue
        state, age = freshness(row, now=now, policy_document=policy_document)
        out.append({
            "node_id": str(row.get("node_id") or ""),
            "kind": str(row.get("kind") or ""),
            "driver": str(row.get("driver") or ""),
            "executor": str(row.get("executor") or ""),
            "hand_ref": row.get("hand_ref") or None,
            "machine_ref": row.get("machine_ref") or None,
            "projects": list(row.get("projects") or []),
            "project": row.get("project") or None,
            "capacity": int(row.get("capacity") or 0),
            "active": int(row.get("active") or 0),
            "health": str(row.get("health") or "unknown"),
            "renew_errors": int(row.get("renew_errors") or 0),
            "last_error": str(row.get("last_error") or ""),
            "last_seen": str(row.get("last_seen") or ""),
            "age_seconds": None if age is None else round(age, 1),
            "freshness": state,
            # The single field a consumer should branch on. Deliberately not
            # named `online`: the answer to "is it online" is genuinely unknown
            # for a stale row, and a boolean cannot say so.
            "known": state == FRESH,
        })
    return sorted(out, key=lambda item: (item["freshness"] != FRESH, item["node_id"]))


def schedulable(rows, *, now=None, policy_document=None):
    """Presence rows a placement pre-filter may consider.

    Four independent reasons to refuse, each of which has been a real incident
    class somewhere: not a Runner (a person is sitting there), not fresh (we do
    not know it exists), not healthy (it told us it cannot work), and full.
    """
    return [row for row in presence(rows, now=now, policy_document=policy_document)
            if row["kind"] == "runner"
            and row["known"]
            and row["health"] == "ok"
            and row["capacity"] > row["active"]]


# ── Sightings and candidates ────────────────────────────────────────────────
def ignored(path, policy_document):
    """True when a working directory must never be reported or ranked."""
    patterns = ((policy_document.get("scan") or {}).get("ignore_path_globs") or [])
    text = str(path or "")
    return any(fnmatch.fnmatch(text, str(pattern)) for pattern in patterns)


def candidates(machines, *, now=None, policy_document=None):
    """Directories with real agent activity that are not OC projects yet.

    A difference, not a list: observed working directories minus the ones
    carrying a `.oc/project` anchor minus the ones a person already dismissed.
    The same shape as Infra's procedure gap (`produces` minus reality) — a
    difference stays honest because it is recomputed, while a stored list of
    "things to onboard" drifts the moment someone onboards one.
    """
    now = now or now_utc()
    policy_document = policy_document or policy()
    rules = policy_document.get("candidates") or {}
    window = float(rules.get("window_days") or 0) * 86400.0
    min_turns = int(rules.get("min_turns") or 0)

    grouped = {}
    for machine in machines or []:
        name = str(machine.get("machine") or "")
        dismissed = {str(row.get("repo_root") or "")
                     for row in (machine.get("dismissals") or [])}
        for row in machine.get("sightings") or []:
            root = str(row.get("repo_root") or "")
            if not root or row.get("project") or root in dismissed:
                continue
            if ignored(root, policy_document):
                continue
            age = _age_seconds(row.get("last_at"), now)
            if age is None or (window and age > window):
                continue
            key = (name, root)
            entry = grouped.setdefault(key, {
                "machine": name,
                "machine_ref": machine.get("machine_ref"),
                "repo_root": root,
                "sessions": 0,
                "turns": 0,
                "engines": set(),
                "last_at": "",
                "first_at": "",
                "head_line": "",
            })
            entry["sessions"] += 1
            entry["turns"] += int(row.get("turns") or 0)
            entry["engines"].add(str(row.get("engine") or "unknown"))
            last_at = str(row.get("last_at") or "")
            line = str(row.get("head_line") or "")
            # The most recent session's opening line, not the first ever: what
            # someone is doing there now is what makes the decision. On a tie —
            # or when the newest session has no line — an older line still beats
            # showing nothing, since a candidate with only a path is one a person
            # cannot decide on at all.
            if last_at > entry["last_at"]:
                entry["last_at"] = last_at
                entry["head_line"] = line or entry["head_line"]
            elif line and not entry["head_line"]:
                entry["head_line"] = line
            first_at = str(row.get("first_at") or "")
            if not entry["first_at"] or (first_at and first_at < entry["first_at"]):
                entry["first_at"] = first_at

    out = []
    for entry in grouped.values():
        if entry["turns"] < min_turns:
            continue
        entry["engines"] = sorted(entry["engines"])
        out.append(entry)
    # Most turns first: effort already spent is the best available proxy for
    # "this is real work that deserves a home".
    out.sort(key=lambda item: (-item["turns"], -item["sessions"], item["repo_root"]))
    limit = int(rules.get("max_open") or 0)
    return out[:limit] if limit else out


def project_activity(machines, *, now=None, policy_document=None):
    """Per-project evidence of recent work, for projects that are already OC's.

    The mirror image of `candidates()` over the same rows: anchored sessions say
    when a project was last actually touched, which no declaration can answer.
    """
    now = now or now_utc()
    policy_document = policy_document or policy()
    out = {}
    for machine in machines or []:
        for row in machine.get("sightings") or []:
            slug = str(row.get("project") or "")
            if not slug:
                continue
            entry = out.setdefault(slug, {"project": slug, "sessions": 0, "turns": 0,
                                          "machines": set(), "last_at": ""})
            entry["sessions"] += 1
            entry["turns"] += int(row.get("turns") or 0)
            entry["machines"].add(str(machine.get("machine") or ""))
            last_at = str(row.get("last_at") or "")
            if last_at > entry["last_at"]:
                entry["last_at"] = last_at
    for entry in out.values():
        entry["machines"] = sorted(entry["machines"])
    return sorted(out.values(), key=lambda item: item["last_at"], reverse=True)


# ── Panorama ────────────────────────────────────────────────────────────────
def panorama(nodes, machines, *, seats=(), work=(), roles=None,
             now=None, policy_document=None):
    """Join presence with declared seats and current work into one row per seat.

    Arguments carry every foreign fact, because this function must not be able to
    reach for one it was not given:

      `seats`  declared seats from Infra: [{hand_ref, machine_ref, engine, title}]
      `work`   what is being executed now: [{node_id, card_ref, project, workitem_ref}]
      `roles`  optional {role: [placement, ...]} — how the work is meant to be done

    A declared seat with no presence row still appears, as `unknown`. That is the
    whole point of joining against declarations instead of listing what happens
    to have reported: the seat that stopped beating is exactly the one worth
    seeing, and a list built only from live rows makes it disappear.
    """
    now = now or now_utc()
    policy_document = policy_document or policy()
    projected = presence(nodes, now=now, policy_document=policy_document)
    by_hand = {}
    for row in projected:
        if row["hand_ref"]:
            by_hand.setdefault(row["hand_ref"], []).append(row)

    work_by_node = {}
    for item in work or []:
        work_by_node.setdefault(str(item.get("node_id") or ""), []).append({
            "card_ref": item.get("card_ref"),
            "project": item.get("project"),
            "workitem_ref": item.get("workitem_ref"),
            "role": item.get("role"),
        })

    activity_by_project = {row["project"]: row for row in
                           project_activity(machines, now=now,
                                            policy_document=policy_document)}

    rows, seen = [], set()
    for seat in seats or []:
        hand_ref = str(seat.get("hand_ref") or "")
        present = by_hand.get(hand_ref) or []
        seen.update(id(row) for row in present)
        if not present:
            # Built through the same row helper as every other row. A seat with
            # no presence differs in its values, never in its shape: a consumer
            # that has to branch on which keys exist will eventually forget to.
            rows.append(_panorama_row(_absent_presence(), seat, work_by_node, roles))
            continue
        for row in present:
            rows.append(_panorama_row(row, seat, work_by_node, roles))

    # Presence from a seat Infra never declared. Reported rather than dropped:
    # silently hiding it would make an undeclared machine invisible precisely
    # when someone needs to notice it exists.
    for row in projected:
        if id(row) in seen:
            continue
        rows.append(_panorama_row(row, {}, work_by_node, roles, undeclared=True))

    return {
        "at": iso(now),
        "seats": rows,
        "projects": sorted(activity_by_project.values(),
                           key=lambda item: item["last_at"], reverse=True),
        "unknown_seats": sum(1 for row in rows if not row["known"]),
    }


def _absent_presence():
    """The presence projection of a seat that has never reported."""
    return {"node_id": None, "kind": None, "driver": "", "executor": "",
            "hand_ref": None, "machine_ref": None, "projects": [], "project": None,
            "capacity": 0, "active": 0, "health": "unknown", "renew_errors": 0,
            "last_error": "", "last_seen": "", "age_seconds": None,
            "freshness": UNKNOWN, "known": False}


def _panorama_row(row, seat, work_by_node, roles, undeclared=False):
    doing = list(work_by_node.get(row["node_id"]) or [])
    if roles:
        for item in doing:
            if item.get("role"):
                item["placements"] = list(roles.get(item["role"]) or [])
    return {
        "hand_ref": row["hand_ref"] or seat.get("hand_ref"),
        "machine_ref": row["machine_ref"] or seat.get("machine_ref"),
        "engine": seat.get("engine") or row["executor"] or None,
        "title": seat.get("title"),
        "node_id": row["node_id"],
        "kind": row["kind"],
        "freshness": row["freshness"],
        "known": row["known"],
        "health": row["health"],
        "capacity": row["capacity"],
        "active": row["active"],
        "projects": row["projects"],
        "project": row["project"],
        "last_seen": row["last_seen"],
        "age_seconds": row["age_seconds"],
        "last_error": row["last_error"],
        "doing": doing,
        "undeclared": undeclared,
    }


def merge_sightings(rows):
    """Collapse one session's several files into one row.

    Claude Code splits a long or resumed session across files, and real data
    confirms it: on one machine, 12 of 280 sessions appeared more than once. So a
    repeated id is a fact about the format, not a probe bug — rejecting the scan
    over it would make every real machine fail to report anything.

    Reconciliation keeps the whole session's shape: turns and bytes add up, the
    window spans from the earliest start to the latest activity, and the
    descriptive fields come from the most recent file, which is the one that
    reflects where the work ended up.
    """
    merged = {}
    for row in rows or []:
        key = (str(row.get("engine") or ""), str(row.get("session_id") or ""))
        if not key[1]:
            continue
        current = merged.get(key)
        if current is None:
            merged[key] = dict(row)
            continue
        newer = str(row.get("last_at") or "") >= str(current.get("last_at") or "")
        base = dict(row if newer else current)
        base["turns"] = int(current.get("turns") or 0) + int(row.get("turns") or 0)
        base["size_bytes"] = (int(current.get("size_bytes") or 0)
                              + int(row.get("size_bytes") or 0))
        first = [value for value in (current.get("first_at"), row.get("first_at")) if value]
        base["first_at"] = min(first) if first else base.get("first_at")
        last = [value for value in (current.get("last_at"), row.get("last_at")) if value]
        base["last_at"] = max(last) if last else base.get("last_at")
        merged[key] = base
    return sorted(merged.values(), key=lambda item: str(item.get("last_at") or ""),
                  reverse=True)


def prune(sightings, *, now=None, policy_document=None):
    """Drop sightings past the retention window; the caller writes the result back."""
    now = now or now_utc()
    policy_document = policy_document or policy()
    keep = float((policy_document.get("scan") or {}).get("retention_days") or 0) * 86400.0
    if not keep:
        return list(sightings or [])
    out = []
    for row in sightings or []:
        age = _age_seconds(row.get("last_at"), now)
        if age is None or age <= keep:
            out.append(row)
    return out


__all__ = ["ActivityDeclarationError", "FRESH", "STALE", "UNKNOWN", "candidates",
           "freshness", "ignored", "iso", "merge_sightings", "now_utc", "panorama",
           "parse", "policy", "presence", "project_activity", "prune", "schedulable"]
