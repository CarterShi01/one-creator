#!/usr/bin/env python3
"""Native Hermes skill usage adapter.

Hermes carries its own per-skill usage sidecar, automatically bumped on view and
use. Production reads its metadata projection through the Hermes Provider API,
then records counter deltas into the OC usage ledger. Direct filesystem reading is
retained only as an isolated-test seam. The events share a kind with CC-side
otel_ingest, so reports can aggregate activation without importing Provider shape.

Styled after gateway_scrape.py: a counter accumulates, side state records the
last-seen value, only the delta is recorded, and a counter going down (a skill
deleted and rebuilt) re-records from the current value. Runs periodically; the
state key is "<profile>/<skill>" so profiles never cross-contaminate.

Usage:
  python3 -m oc_app.hosts.workers.team_usage
  python3 -m oc_app.modules.team.adapters.hermes_usage --selftest
"""
import json
import os
import sys
from . import usage as oc_usage

STATE_NAME = "hermes-usage-state.json"


def _activity(entry):
    """One usage.json record → an activation count (use plus view; patch is
    self-evolution, not use, and is not counted)."""
    counts = (entry.get('use_count', 0), entry.get('view_count', 0))
    if any(type(value) is not int or value < 0 for value in counts):
        raise ValueError('invalid Hermes usage counter')
    return sum(counts)


def _filesystem_usage_entries(home):
    """Scan the base home plus each profile's usage file → {profile: {skill: entry}}.
    The base home's profile name is recorded as "_base". Consumers can reuse
    this metadata-only view; this module extracts activation counts itself."""
    out = {}
    spots = [("_base", os.path.join(home, "skills", ".usage.json"))]
    pdir = os.path.join(home, "profiles")
    if os.path.isdir(pdir):
        for role in sorted(os.listdir(pdir)):
            spots.append((role, os.path.join(pdir, role, "skills", ".usage.json")))
    for profile, p in spots:
        if not os.path.isfile(p):
            continue
        try:
            data = json.load(open(p, encoding="utf-8"))
        except Exception:  # noqa: BLE001
            continue
        if isinstance(data, dict):
            out[profile] = {s: e for s, e in data.items() if isinstance(e, dict)}
    return out


def usage_entries(home=None):
    """Read Provider-native usage through its API.

    An explicit ``home`` is retained only for isolated adapter tests. Production
    callers use the Provider contract and never scan Provider Home from OC App.
    """
    if home is not None:
        return _filesystem_usage_entries(home)
    from hermes.api.provider_client import skill_usage
    return skill_usage()


def collect(home):
    """→ {"<profile>/<skill>": activity} (use plus view counts, for delta bookkeeping)."""
    return {f"{profile}/{skill}": _activity(entry)
            for profile, skills in usage_entries(home).items()
            for skill, entry in skills.items()}


def provider_loader(endpoint, key=''):
    """Capture the public HTTP endpoint/credential at host composition, not scrape.

    OC consumes /v1/usage/skills; no provider implementation/home access.
    """
    import urllib.request
    from urllib.parse import urlsplit
    parsed = urlsplit(endpoint or '')
    if parsed.scheme not in ('http', 'https') or not parsed.netloc or parsed.username or parsed.query or parsed.fragment:
        raise ValueError('explicit public Hermes endpoint required')
    url = endpoint.rstrip('/') + '/v1/usage/skills'
    headers = {'Accept': 'application/json'}
    if key:
        headers['Authorization'] = 'Bearer ' + key
    def load():
        with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=10) as response:
            payload = json.loads(response.read())
        if not isinstance(payload, dict) or payload.get('ok') is not True or not isinstance(payload.get('profiles'), dict):
            raise ValueError('invalid-provider-response')
        return payload['profiles']
    return load


def scrape(*, store, source=None, entries_loader=None):
    """Public provider API only; no provider home/cursor access in production."""
    try:
        if not source or entries_loader is None:
            raise ValueError('Hermes source/endpoint not configured')
        observed = store.cursor(source)
        entries = entries_loader()
        current = {f'{profile}/{skill}': _activity(entry)
                   for profile, skills in entries.items() for skill, entry in skills.items()}
        return store.counters(source=source, observed=observed, current=current,
                              kind='skill', hand='hermes', name_for_key=lambda key: key.split('/',1)[1])
    except Exception:
        store.warning(replayable=True)
        return {'__error__': 'hermes collection failed; cursor retained'}


def _selftest():
    import tempfile
    ok = True

    def chk(n, c):
        nonlocal ok
        print(("✓" if c else "✗"), n)
        ok = ok and c

    home = tempfile.mkdtemp()

    def _write(profile, data):
        d = (os.path.join(home, "skills") if profile == "_base"
             else os.path.join(home, "profiles", profile, "skills"))
        os.makedirs(d, exist_ok=True)
        json.dump(data, open(os.path.join(d, ".usage.json"), "w"))

    _write("_base", {"ascii-art": {"use_count": 1, "view_count": 1, "state": "active"}})
    _write("dev", {"writing-plans": {"use_count": 2, "view_count": 1},
                   "unused": {"use_count": 0, "view_count": 0}})
    chk("collect:base=_base + per-profile,计 use+view",
        collect(home) == {"_base/ascii-art": 2, "dev/writing-plans": 3, "dev/unused": 0})

    from oc_app.tests.team_sql_fixture import fixture
    with fixture() as runtime:
        store = oc_usage.UsageStore(factory=runtime.relational)
        loader = lambda: usage_entries(home)
        chk("首次 delta = 全量(0 激活的不记)",
            scrape(store=store, source='hermes:test', entries_loader=loader) == {"_base/ascii-art": 2, "dev/writing-plans": 3})
        chk("再扫无变化 → delta 空", scrape(store=store, source='hermes:test', entries_loader=loader) == {})
        _write("dev", {"writing-plans": {"use_count": 4, "view_count": 1}})
        chk("增量:dev/writing-plans +2", scrape(store=store, source='hermes:test', entries_loader=loader) == {"dev/writing-plans": 2})
        _write("dev", {"writing-plans": {"use_count": 1, "view_count": 0}})
        chk("计数变小 → 从当前值记(1)", scrape(store=store, source='hermes:test', entries_loader=loader) == {"dev/writing-plans": 1})
        chk("台账按 skill 名聚合(writing-plans 3+2+1=6,ascii-art 2,kind=skill 计入 popularity)",
            store.usage_counts() == {"writing-plans": 6, "ascii-art": 2})
        chk("事件带 hand=hermes", all(e.get('hand') == 'hermes' for e in store.read_events()))
        chk("home 无 .usage.json → 优雅空", scrape(store=store, source='hermes:empty', entries_loader=lambda: {}) == {})
    print("\n" + ("== hermes_usage_scrape selftest PASS ==" if ok else "== hermes_usage_scrape selftest FAIL =="))
    return 0 if ok else 1


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(_selftest())
    raise SystemExit('Use the configured oc_app.hosts.workers.team_usage host')
