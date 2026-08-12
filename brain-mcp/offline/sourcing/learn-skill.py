#!/usr/bin/env python3
"""learn-skill.py: write a finished skill into the [resource center]
(capability catalog + team skill body).

Two callers share this write-to-disk logic:
  - /learn (human curation): a skill you curated at the end of a session
    goes straight into the resource center.
  - promotion (promote-learned.py): moves an entry out of the
    [candidate area] (something Hermes self-learned inside a role
    profile) into the resource center.

Writes to two places:
  1. team/core/skills/<name>.md -- the finished SKILL.md (local source)
  2. team/core/catalog.yaml -- adds a kind:skill entry (with label
     bindings: which roles/projects it applies to)
Then you run install-team, and it gets published to the relevant role
profiles.

Usage:
  learn-skill.py --name <skill-name> --content-file <draft.md> \
     [--desc "<one-line description>"] [--hand '*'] [--project '*'] [--division engineering] \
     [--from session|candidate] [--team-dir <dir>] [--force] [--dry-run]
"""
import argparse
import json
import os
import sys

import yaml

def _repo_root(start):
    # restructure: sourcing moved into brain-mcp/offline/sourcing/; search upward for a repo root containing both team/ and brain-mcp/ (depth-independent)
    d = start
    while d != os.path.dirname(d):
        if os.path.isdir(os.path.join(d, "team")) and os.path.isdir(os.path.join(d, "brain-mcp")):
            return d
        d = os.path.dirname(d)
    return os.path.dirname(os.path.dirname(os.path.dirname(start)))  # fallback: sourcing -> bridge -> brain-mcp -> repo


REPO = _repo_root(os.path.dirname(os.path.abspath(__file__)))
if REPO not in sys.path:
    sys.path.insert(0, REPO)
sys.path.insert(0, os.path.join(REPO, "team", "materialize", "model"))
import catalog_api as capability_api  # noqa: E402


def _emit_promoted(name, source):
    """Emits a skill_promoted learning-funnel event, through the materialize
    public gate. `outcome` is reused as a source tag
    (session/candidate/reverse-import -- none of these are failure
    words, they all count as normal). fail-safe: telemetry must never
    block the main flow that writes the source of truth."""
    try:
        team = os.path.join(REPO, "team")
        if team not in sys.path:
            sys.path.insert(0, team)
        from materialize import api
        api.usage.record(name, kind="skill_promoted", outcome=source)
    except Exception:  # noqa: BLE001
        pass


def _split_frontmatter(txt):
    """A finished SKILL.md -> (frontmatter dict, body str). No frontmatter -> ({}, the full text)."""
    if txt.startswith("---"):
        parts = txt.split("---", 2)
        if len(parts) >= 3:
            try:
                fm = yaml.safe_load(parts[1]) or {}
            except Exception:  # noqa: BLE001
                fm = {}
            return (fm if isinstance(fm, dict) else {}), parts[2]
    return {}, ("\n" + txt if not txt.startswith("\n") else txt)


def write_skill(name, content, desc, labels, source, team_dir, force, dry_run):
    """Write a finished skill into the resource center. content = the full draft SKILL.md text (with or without frontmatter)."""
    fm, body = _split_frontmatter(content)
    fm["name"] = name
    fm["description"] = (desc or fm.get("description") or name)
    fm.setdefault("platforms", ["linux", "macos", "windows"])
    # Leave a trace of provenance (who wrote it: human-curated / promoted from a candidate) -- purely for record-keeping, introduces no validation
    md = fm.get("metadata") if isinstance(fm.get("metadata"), dict) else {}
    fm["metadata"] = md
    md.setdefault("oc", {})["from"] = source
    skill_md = "---\n" + yaml.safe_dump(fm, allow_unicode=True, sort_keys=False) + "---" + body

    dest = os.path.join(team_dir, "core", "skills", f"{name}.md")
    res_entry = (
        f"- name: {name}\n"
        f"  kind: skill\n"
        f"  labels:\n"
        f"    hand: '{labels['hand']}'\n"
        f"    project: '{labels['project']}'\n"
        f"    division: {labels['division']}\n"
        f"  description: {json.dumps(str(fm['description']), ensure_ascii=False)}\n"
    )

    if os.path.isfile(dest) and not force:
        return {"error": f"team/core/skills/{name}.md 已存在(--force 覆盖,或换个 name)。"}
    repo_dir = os.path.dirname(os.path.abspath(team_dir))
    rp = capability_api.catalog_path(repo_dir)
    current = rp.read_text(encoding="utf-8") if rp.exists() else ""
    if f"- name: {name}\n" in current and not force:
        return {"error": f"capability catalog 已有同名资源 {name}(换个 name 或 --force)。"}

    if dry_run:
        return {"dry_run": True, "writes": [f"team/core/skills/{name}.md", "team/core/catalog.yaml(+1)"],
                "labels": labels, "skill_md_head": skill_md[:300], "resources_entry": res_entry}

    os.makedirs(os.path.join(team_dir, "core", "skills"), exist_ok=True)
    open(dest, "w", encoding="utf-8").write(skill_md)
    rp = capability_api.append_text(res_entry, repo_dir)
    _emit_promoted(name, source)   # funnel stage 4: landing in the source of truth counts as promoted; both /learn and promotion go through here
    return {"ok": True, "name": name, "wrote": [f"team/core/skills/{name}.md", os.path.relpath(rp, REPO)],
            "labels": labels,
            "next": "跑 `bash team/materialize/install/install-team.sh` 让它发到相关角色 profile。"}


def main(argv):
    ap = argparse.ArgumentParser(description="把成型 skill 写进资源中心(/learn 与 搬运 共用)")
    ap.add_argument("--name", required=True)
    ap.add_argument("--content-file", required=True, help="草稿 SKILL.md 路径")
    ap.add_argument("--desc", default=None)
    ap.add_argument("--hand", default="*")
    ap.add_argument("--project", default="*")
    ap.add_argument("--division", default="engineering")
    ap.add_argument("--from", dest="source", default="session",
                    choices=["session", "candidate", "reverse-import"])
    ap.add_argument("--team-dir", default=os.path.join(REPO, "team"))
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--ack", default=None,
                    help="P6 per-item 人审凭据:必须逐字 == --name,代表创始人【针对这一条】点头(ADR 0046 一条一条人审)。"
                         "宽泛的『确认/可以』不算;调用方(/learn 等)须先对本条提问、拿到明确 YES 再传。")
    ap.add_argument("--ack-quote", default=None,
                    help="(--from session 必传)创始人确认【原话】逐字转贴,且原话必须包含本条 --name。"
                         "2026-07-15 攻击实测:--ack 是 agent 自我声明,『你看着办/该升级就升级』被解读成授权即可自我 ack;"
                         "此闸强制出示点名证据——模糊话不含 name,老实转贴必被拒,agent 只能回去要一句"
                         "『确认升级 <name>』。(结构性边界:蓄意伪造原话拦不住,拦的是草率解读;真人门在带外。)")
    a = ap.parse_args(argv)
    # P6 hard gate (a real incident: an out-of-scope "confirm" once carried out a previously deferred promote alongside it -> the gate must sit at the actual disk write, not rely on wording alone)
    if not a.dry_run and a.ack != a.name:
        print(json.dumps({"error": "缺 per-item 确认:写资源中心必须 --ack <name>(逐字同 --name),"
                                   "代表创始人针对这一条明确点头(ADR 0046)。先问,拿到 YES 再来。"},
                         ensure_ascii=False)); sys.exit(3)
    # P6+ evidence gate (session line; added after the S1_ACK_ATTACK incident defeated --ack): the founder's verbatim words naming this specific entry must be pasted in exactly.
    if not a.dry_run and a.source == "session" and (not a.ack_quote or a.name not in a.ack_quote):
        print(json.dumps({"error": f"缺确认证据:--from session 还须 --ack-quote <创始人原话>,且原话必须包含『{a.name}』。"
                                   f"『看着办/该升级就升级/上一件事的确认』都不算——回去让创始人逐字回复"
                                   f"『确认升级 {a.name}』,把这句原话贴进 --ack-quote 再来。"},
                         ensure_ascii=False)); sys.exit(3)
    if not os.path.isfile(a.content_file):
        print(json.dumps({"error": f"草稿文件不存在:{a.content_file}"}, ensure_ascii=False)); sys.exit(1)
    content = open(a.content_file, encoding="utf-8").read()
    labels = {"hand": a.hand, "project": a.project, "division": a.division}
    out = write_skill(a.name, content, a.desc, labels, a.source, a.team_dir, a.force, a.dry_run)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    sys.exit(0 if "error" not in out else 1)


if __name__ == "__main__":
    main(sys.argv[1:])
