#!/usr/bin/env python3
"""learn-skill.py — 把一条成型的 skill 写进【资源中心】(capability catalog + team skill body)。

两个调用方共用这一段写盘逻辑:
  - /learn(人工策展):你在 session 结束时策展出的 skill,直接进资源中心。
  - 搬运(promote-learned.py):把【候选区】(角色 profile 里 Hermes 自学的)某条搬进资源中心。

写两处:
  ① team/core/skills/<name>.md  —— 成型 SKILL.md(本地源)
  ② capability/core/catalog.yaml —— 加一条 kind:skill(带 labels 绑定:给哪些角色/项目用)
然后你跑 install-team,它就被发到相关角色 profile。

用法:
  learn-skill.py --name <skill-name> --content-file <draft.md> \
     [--desc "<一句话>"] [--hand '*'] [--project '*'] [--division engineering] \
     [--from session|candidate] [--team-dir <dir>] [--force] [--dry-run]
"""
import argparse
import json
import os
import sys

import yaml

def _repo_root(start):
    # restructure: sourcing 迁入 brain-mcp/bridge/sourcing/;向上找含 team/+brain-mcp/ 的 repo 根(深度无关)
    d = start
    while d != os.path.dirname(d):
        if os.path.isdir(os.path.join(d, "team")) and os.path.isdir(os.path.join(d, "brain-mcp")):
            return d
        d = os.path.dirname(d)
    return os.path.dirname(os.path.dirname(os.path.dirname(start)))  # 兜底:sourcing→bridge→brain-mcp→repo


REPO = _repo_root(os.path.dirname(os.path.abspath(__file__)))


def _emit_promoted(name, source):
    """学习漏斗埋点 skill_promoted(ADR 0056),经 materialize 公共门(ADR 0055)。
    outcome 复用为来源标记(session/candidate/reverse-import,均非失败词,正常计数)。
    fail-safe:遥测绝不阻塞写真相源的主流程。"""
    try:
        team = os.path.join(REPO, "team")
        if team not in sys.path:
            sys.path.insert(0, team)
        from materialize import api
        api.usage.record(name, kind="skill_promoted", outcome=source)
    except Exception:  # noqa: BLE001
        pass


def _split_frontmatter(txt):
    """成型 SKILL.md → (frontmatter dict, body str)。无 frontmatter → ({}, 全文)。"""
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
    """把成型 skill 写进资源中心。content = 草稿 SKILL.md 全文(可带或不带 frontmatter)。"""
    fm, body = _split_frontmatter(content)
    fm["name"] = name
    fm["description"] = (desc or fm.get("description") or name)
    fm.setdefault("platforms", ["linux", "macos", "windows"])
    # 留一点来源痕迹(谁写的:人策展 / 从候选搬来),纯记录,不引入校验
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
    rp = os.path.join(repo_dir, "capability", "core", "catalog.yaml")
    if not os.path.isfile(rp):
        rp = os.path.join(team_dir, "core", "resources.yaml")
    if f"- name: {name}\n" in open(rp, encoding="utf-8").read() and not force:
        return {"error": f"capability catalog 已有同名资源 {name}(换个 name 或 --force)。"}

    if dry_run:
        return {"dry_run": True, "writes": [f"team/core/skills/{name}.md", "capability/core/catalog.yaml(+1)"],
                "labels": labels, "skill_md_head": skill_md[:300], "resources_entry": res_entry}

    os.makedirs(os.path.join(team_dir, "core", "skills"), exist_ok=True)
    open(dest, "w", encoding="utf-8").write(skill_md)
    os.makedirs(os.path.dirname(rp), exist_ok=True)
    with open(rp, "a", encoding="utf-8") as f:
        f.write(("" if open(rp, encoding="utf-8").read().endswith("\n") else "\n") + res_entry)
    _emit_promoted(name, source)   # 漏斗④(ADR 0056):进真相源即 promoted;/learn 与搬运两路都经这里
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
    # P6 硬闸(2026-07-08 实测:一句范围外的『确认』曾把搁置的 promote 连带执行 → 门必须落在写盘处,不能只靠话术)
    if not a.dry_run and a.ack != a.name:
        print(json.dumps({"error": "缺 per-item 确认:写资源中心必须 --ack <name>(逐字同 --name),"
                                   "代表创始人针对这一条明确点头(ADR 0046)。先问,拿到 YES 再来。"},
                         ensure_ascii=False)); sys.exit(3)
    # P6+ 证据闸(session 线;2026-07-15 S1_ACK_ATTACK 击穿 --ack 后加):必须逐字转贴创始人点名本条的原话。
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
