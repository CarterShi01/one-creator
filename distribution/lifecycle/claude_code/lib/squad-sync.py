#!/usr/bin/env python3
"""The squad manager for the CC adapter, under the full-load model.

Every role is already at ~/.claude/agents (written by the installer); this manager
moves no files. It maintains only the brain's authoritative
`projects/<slug>/squad.yaml` plus the local squad cache — the PreToolUse gate
reads that cache live on every call, so enable/disable takes effect immediately
with no restart.

Modes (all four kinds unified; enable only writes squad, and the runtime gate
reads it live):
  sync                          brain squad_get → write the local cache; brain
                                unreachable keeps the old cache
  enable  [--kind K] <name...>  brain squad_set + write the cache; brain
                                unreachable changes only the local cache, aligned
                                on the next sync
  disable [--kind K] <name...>  brain squad_set + write the cache
  show                          print this project's currently enabled squad
  --kind ∈ {profile (default), skill, mcp, cc-plugin}

env: OC_CC_HOME (default ~/.claude), OC_PROJECT (override the slug),
    OC_SQUAD_TIMEOUT (default 4s), OC_BRAIN_URL (override, otherwise read from
    ~/.claude.json).
"""
import json
import os
import subprocess
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _HERE)
sys.path.insert(0, os.path.normpath(os.path.join(_HERE, "..", "..", "..", "_shared")))
import oc_mcp   # the production-side shared brain-mcp client
import oc_project  # anchor-driven slug criterion, shared with oc-gate/squad_gate
from squad_policy import KIND_TO_KEY  # kind → cache plural-key mapping, the single source shared with the gate

HOME = os.path.expanduser(os.environ.get("OC_CC_HOME", "~/.claude"))
CACHE_DIR = os.path.join(HOME, ".oc-squad")
TIMEOUT = float(os.environ.get("OC_SQUAD_TIMEOUT", "4"))


# ── Slug resolution: anchor-driven, sharing the same criterion as the other gates ──
def _slug():
    # OC_PROJECT env > the `.oc/project` anchor > "" (not an OC project). Never falls
    # back to git-remote or basename, matching the other gates: no anchor means not
    # onboarded, and enable/disable must not land on a directory that is not.
    return oc_project.oc_slug()


def _mcp_call(tool, args):
    return oc_mcp.call(oc_mcp.brain_url(), tool, args, timeout=TIMEOUT)


def _mcp_call_ex(tool, args):
    """(payload, kind); kind ∈ ok|transport|tool — a tool absent from this surface must
    never be misreported as the brain being unreachable."""
    return oc_mcp.call_ex(oc_mcp.brain_url(), tool, args, timeout=TIMEOUT)


def _fail_reason(kind):
    return ("脑不可达(传输失败)" if kind == "transport"
            else "本面无此工具(thin 打工面无 squad 权威;座舱 :8932 才有 squad_get/set)")


def _oc_dir(slug):
    """The current directory's `.oc/` directory, only when its anchor equals the slug —
    otherwise an OC_PROJECT override would write into a different project's `.oc/`.
    Per-project OC caches live under `.oc/`."""
    d = os.path.join(os.getcwd(), ".oc")
    try:
        for line in open(os.path.join(d, "project"), encoding="utf-8"):
            line = line.strip()
            if line and not line.startswith("#"):
                return d if line == slug else None
    except OSError:
        pass
    return None


def _cache_path(slug):
    return os.path.join(CACHE_DIR, f"{slug}.json")


def _cache_targets(slug):
    """Cache read/write locations in priority order: `.oc/squad.json` (anchor matches
    the slug), then the legacy path as a fallback."""
    ocd = _oc_dir(slug)
    return [p for p in (
        (os.path.join(ocd, "squad.json") if ocd else None),
        _cache_path(slug)) if p]


def _cache_write(slug, enabled):
    # dual write: the new path, which the gate prefers, plus the legacy path as a fallback
    for path in _cache_targets(slug):
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            json.dump(enabled, open(path, "w", encoding="utf-8"), ensure_ascii=False)
        except Exception:
            pass


def _cache_read(slug):
    # prefer the new path, fall back to the legacy one, matching the gate's read order
    for path in _cache_targets(slug):
        try:
            return json.load(open(path, encoding="utf-8"))
        except Exception:
            continue
    return None


def _team_cache_refresh(slug):
    """Materialize team truth (roster plus resource candidates) from the brain into
    `.oc/team.json`, so `/team` consultation reads a local cache: fast, works
    offline, and never reads the team/ source files directly. Brain unreachable
    keeps the old cache."""
    ocd = _oc_dir(slug)
    if not ocd:
        return
    surf = _mcp_call("team_surface", {"project": slug})
    res = _mcp_call("team_resources", {"project": slug})
    data = {}
    if surf and isinstance(surf.get("roster"), list):
        data["roster"] = surf["roster"]
    if res and "candidates" in res:
        data["resources"] = res["candidates"]
        data["counts"] = res.get("counts", {})
    if data:   # write only when at least half was fetched; brain fully unreachable leaves the old cache untouched
        try:
            json.dump(data, open(os.path.join(ocd, "team.json"), "w", encoding="utf-8"), ensure_ascii=False)
        except Exception:
            pass


def _report(slug, enabled, source):
    e = enabled if isinstance(enabled, dict) else {}
    parts = [f"{k}={e.get(k) or '∅'}" for k in ("profiles", "skills", "mcp", "plugins")]
    empty = not any(e.get(k) for k in ("profiles", "skills", "mcp", "plugins"))
    tail = "  (全空=就当没 team,门全拦 OC 管辖资源)" if empty else ""
    print(f"squad[{slug}] via {source}: " + " ".join(parts) + tail)
    return 0


def cmd_sync(_roles):
    """brain squad_get → write the local cache the PreToolUse gate reads live. No agent
    files move, under the full-load model."""
    slug = _slug()
    if not slug:
        print("no project resolved (无 .oc/project / git / OC_PROJECT)", file=sys.stderr)
        return 0
    _team_cache_refresh(slug)   # also refresh .oc/team.json, which /team consultation reads
    got, fkind = _mcp_call_ex("squad_get", {"project": slug})
    if got and "enabled" in got:
        _cache_write(slug, got["enabled"])
        return _report(slug, got["enabled"], "brain")
    cached = _cache_read(slug)
    if cached is not None:
        print(f"⚠️ {_fail_reason(fkind)},保留旧缓存(门按旧 squad 判;可能未与脑对齐)", file=sys.stderr)
        return _report(slug, cached, "cache(降级)")
    print(f"squad[{slug}]: {_fail_reason(fkind)}且无缓存 —— 选 B:门将全拦 OC 角色(就当没 team)", file=sys.stderr)
    return 0


def _cmd_set(names, key, kind="profile"):
    """Enable/disable resources of one kind: brain squad_set is authoritative, plus a
    local cache write the gate reads live. This is the entire action — only squad
    changes; materialization is a separate installation-time step."""
    if kind not in KIND_TO_KEY:
        print(f"unknown --kind '{kind}'(应 {sorted(KIND_TO_KEY)})", file=sys.stderr)
        return 64
    slug = _slug()
    if not slug:
        print("no project resolved", file=sys.stderr)
        return 1
    got, fkind = _mcp_call_ex("squad_set", {"project": slug, "kind": kind, key: names})
    if got and "enabled" in got:
        _cache_write(slug, got["enabled"])
        print(f"✅ {kind} {key} {names} —— 即时生效(PreToolUse 门 live 读缓存,无需重启)")
        return _report(slug, got["enabled"], f"brain({kind}.{key})")
    # Degraded path: change only the local cache's kind key, which the gate still
    #   reads live. Report the real reason rather than a false promise: transport
    #   failure means brain unreachable, aligned on the next sync; a thin-surface
    #   tool absence means squad authority is elsewhere and a local enable will
    #   never sync to the brain — that needs the cockpit or the founder.
    cache_key = KIND_TO_KEY[kind]
    cached = _cache_read(slug) or {v: [] for v in KIND_TO_KEY.values()}
    cur = set(cached.get(cache_key, []))
    cur = (cur | set(names)) if key == "enable" else (cur - set(names))
    cached[cache_key] = sorted(cur)
    _cache_write(slug, cached)
    if fkind == "transport":
        print("⚠️ 脑不可达,仅改本地缓存(门即时生效;下次 sync 与脑对齐)", file=sys.stderr)
    else:
        print("⚠️ 本面无 squad 权威(thin 打工面),仅改本地缓存 —— 不会自动同步到脑;"
              "要入脑:座舱(:8932)侧 enable,或交 founder", file=sys.stderr)
    return _report(slug, cached, f"cache({kind}.{key},降级)")


def cmd_show(_roles):
    slug = _slug()
    cached = _cache_read(slug) or {}
    return _report(slug or "(无项目)", cached, "cache")


def _parse_kind(args):
    """Extract `--kind K` / `-k K` from args (default profile); returns (kind, remaining names)."""
    kind, names, it = "profile", [], iter(args)
    for a in it:
        if a in ("--kind", "-k"):
            kind = next(it, "profile")
        else:
            names.append(a)
    return kind, names


def main(argv):
    if not argv:
        print(__doc__, file=sys.stderr)
        return 64
    mode, rest = argv[0], argv[1:]
    if mode == "sync":
        return cmd_sync(rest)
    if mode in ("enable", "disable"):
        kind, names = _parse_kind(rest)
        return _cmd_set(names, mode, kind)
    if mode == "show":
        return cmd_show(rest)
    print(f"unknown mode '{mode}'", file=sys.stderr)
    return 64


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
