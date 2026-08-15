#!/usr/bin/env python3
"""promote-learned.py — moves one skill from the candidate area into the resource center (a
human-gated action).

The candidate area is where the skills Hermes self-learns weekly land, inside each role profile
(profiles/<role>/skills/). They sit there until you decide one is worth keeping, at which point it
gets moved into the resource center (team's single source of truth), after which it gets distributed
through Agent Profile and Distribution like any other declared skill.

How it works: finds the SKILL.md named <skill> under profiles/<role>/skills, reuses learn-skill.py to
write it into the resource center (team/core/skills/ + team/core/catalog.yaml, with label bindings),
then deletes the original candidate copy. Errors if it's already in the resource center.

Usage:
  promote-learned.py --role dev --skill <name>
     [--division engineering] [--hand '*'] [--project '*'] [--force] [--dry-run]
     [--hermes-home <dir>]  # explicit Provider admin pin; defaults to the managed Provider Home
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))


def _repo_root(start):
    # sourcing moved into brain-mcp/offline/sourcing/; walk up to find the repo root that contains
    # both team/ and brain-mcp/ (depth-independent)
    d = start
    while d != os.path.dirname(d):
        if os.path.isdir(os.path.join(d, "team")) and os.path.isdir(os.path.join(d, "brain-mcp")):
            return d
        d = os.path.dirname(d)
    return os.path.dirname(os.path.dirname(os.path.dirname(start)))  # fallback: sourcing -> bridge -> brain-mcp -> repo


REPO = _repo_root(HERE)
if REPO not in sys.path:
    sys.path.insert(0, REPO)
from storage import paths as oc_paths  # noqa: E402


def _role_division(role):
    try:
        roster = yaml.safe_load(open(os.path.join(REPO, "team", "core", "roster.yaml"), encoding="utf-8"))
        for node in roster.get("roles", roster.get("nodes", [])) or []:
            if node.get("name") == role:
                return (node.get("labels") or {}).get("division") or "engineering"
    except Exception:  # noqa: BLE001
        pass
    return "engineering"


def _resolve_home(arg):
    """Resolve Provider Home without a repo/home-directory fallback."""
    home = arg or os.environ.get("HERMES_HOME")
    if not home:
        home = oc_paths.resolve_hermes_home()
    return os.path.abspath(os.path.expanduser(home))


def _find_candidate(home, role, skill):
    """Finds the directory named <skill> (containing a SKILL.md) under profiles/<role>/skills. Returns the SKILL.md path, or None."""
    base = os.path.join(home, "profiles", role, "skills")
    for root, dirs, files in os.walk(base):
        if os.path.basename(root) == skill and "SKILL.md" in files:
            return os.path.join(root, "SKILL.md")
    return None


def main(argv):
    ap = argparse.ArgumentParser(description="搬运:候选区 skill → 资源中心(人工门)")
    ap.add_argument("--role", required=True)
    ap.add_argument("--skill", required=True, help="候选 skill 的目录名(= name)")
    ap.add_argument("--division", default=None)
    ap.add_argument("--hand", default="*")
    ap.add_argument("--project", default="*")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--hermes-home", default=None)
    ap.add_argument("--team-dir", default=os.path.join(REPO, "team"))
    a = ap.parse_args(argv)
    a.hermes_home = _resolve_home(a.hermes_home)

    src = _find_candidate(a.hermes_home, a.role, a.skill)
    if not src:
        print(json.dumps({"error": f"候选区里没找到 {a.role}/{a.skill}(profiles/{a.role}/skills/.../{a.skill}/SKILL.md)"},
                         ensure_ascii=False)); sys.exit(1)
    content = open(src, encoding="utf-8").read()

    # A deterministic safety floor: the LLM's five-dimension evaluation (skill-eval-gate) lives on
    # the team-builder agent side; this only catches the safety veto -- hitting a secret pattern or
    # a destructive command is a hard block, and only --force can override it.
    import re as _re
    _DANGER = [r'-----BEGIN [A-Z ]*PRIVATE KEY', r'AKIA[0-9A-Z]{16}', r'sk-[A-Za-z0-9-]{20,}',
               r'rm\s+-rf\s+/', r'curl[^\n]*\|\s*(sh|bash)']   # sk- with a hyphen covers sk-ant-/sk-proj-; deliberately excludes eval( (a common false positive in markdown)
    _hit = [p for p in _DANGER if _re.search(p, content)]
    if _hit and not a.force:
        print(json.dumps({"error": f"eval-gate 安全底线 block:命中危险模式 {_hit};人工核实后 --force 方可越过",
                          "verdict": "block"}, ensure_ascii=False)); sys.exit(2)

    # desc comes from frontmatter
    desc = a.skill
    if content.startswith("---"):
        try:
            fm = yaml.safe_load(content.split("---", 2)[1]) or {}
            desc = fm.get("description") or a.skill
        except Exception:  # noqa: BLE001
            pass
    div = a.division or _role_division(a.role)

    with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8") as tf:
        tf.write(content); draft = tf.name
    # A promote is always a human clicking promote on one specific item, in the webui or on the
    # command line -- per-item human review already happened at the point this was triggered, so
    # this passes that ack through (the hard write-approval gate).
    cmd = [sys.executable, os.path.join(HERE, "learn-skill.py"),
           "--name", a.skill, "--content-file", draft, "--desc", str(desc),
           "--hand", a.hand, "--project", a.project, "--division", div, "--from", "candidate",
           "--team-dir", a.team_dir, "--ack", a.skill]
    if a.force:
        cmd.append("--force")
    if a.dry_run:
        cmd.append("--dry-run")
    r = subprocess.run(cmd, capture_output=True, text=True)
    os.unlink(draft)
    try:
        res = json.loads(r.stdout)
    except Exception:  # noqa: BLE001
        res = {"error": (r.stderr or r.stdout)[-300:]}
    # Once the write into the resource center succeeds, delete the candidate copy (the content is
    # now in as-code and traceable) and remove the entry from the candidate ledger (one fewer red
    # dot).
    if res.get("ok") and not a.dry_run:
        shutil.rmtree(os.path.dirname(src), ignore_errors=True)
        res["removed_candidate"] = os.path.relpath(os.path.dirname(src), a.hermes_home)
        _led = oc_paths.oc_ledger(".oc-candidates.json")
        if os.path.isfile(_led):
            try:
                _data = [e for e in json.load(open(_led, encoding="utf-8"))
                         if not (isinstance(e, dict) and e.get("role") == a.role and e.get("skill") == a.skill)]
                json.dump(_data, open(_led, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
                res["ledger_updated"] = True
            except Exception:  # noqa: BLE001
                pass
        # Refresh portal.json (one fewer red dot in the webui) -- best-effort, and goes through
        # the proper entry point rather than assembling the path by hand.
        try:
            subprocess.run([sys.executable, os.path.join(REPO, "team", "ops", "views", "gen_portal.py")],
                           capture_output=True, timeout=60)
        except Exception:  # noqa: BLE001
            pass
    print(json.dumps(res, ensure_ascii=False, indent=2))
    sys.exit(0 if "error" not in res else 1)


if __name__ == "__main__":
    main(sys.argv[1:])
