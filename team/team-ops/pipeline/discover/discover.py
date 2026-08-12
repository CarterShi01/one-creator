#!/usr/bin/env python3
"""Thin glue for discovering resources in the external ecosystem.

Discovers four kinds of resource for team-builder to call. Pure stdlib
(urllib + json), zero dependencies, so it runs in any container with python3 and
never triggers a curl-pipe security scan.

Usage:
  discover.py mcp     <keyword>   # search the official MCP Registry
  discover.py plugin  <keyword>   # the official plugin marketplace plus an index
  discover.py profile <keyword>   # a subagent library index
  discover.py skill   <keyword>   # a ranked/audited skill API, falling back to an index
Discovery is not installation: a hit goes through vetting before it lands.
"""
import json
import os
import re
import sys
import urllib.parse
import urllib.request

RAW = "https://raw.githubusercontent.com"
MCP_REGISTRY = os.environ.get("OC_MCP_REGISTRY", "https://registry.modelcontextprotocol.io")
PLUGIN_INDEXES = os.environ.get(
    "OC_PLUGIN_INDEXES",
    f"{RAW}/anthropics/claude-plugins-official/main/.claude-plugin/marketplace.json,"
    f"{RAW}/jeremylongshore/claude-code-plugins-plus-skills/main/.claude-plugin/marketplace.extended.json",
)
PROFILE_INDEX = os.environ.get("OC_PROFILE_INDEX", f"{RAW}/VoltAgent/awesome-claude-code-subagents/main/README.md")
SKILL_INDEXES = os.environ.get("OC_SKILL_INDEXES", f"{RAW}/travisvn/awesome-claude-skills/main/README.md")
OAS_API = os.environ.get("OC_OAS_API", "https://www.openagentskill.com")


def _fetch(url, timeout=20):
    """GET → text; None on failure, swallowing restricted egress, 4xx and timeouts alike."""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "oc-discover/1.0"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read().decode("utf-8", "replace")
    except Exception:
        return None


def _fetch_json(url, timeout=20):
    t = _fetch(url, timeout)
    if t is None:
        return None
    try:
        return json.loads(t)
    except ValueError:
        return None


def _enc(s):
    return urllib.parse.quote(s, safe="")


def _egress(name):
    print(f"✗ {name} 不可达(egress 受限时正常;deploy 环境重试)。", file=sys.stderr)


def do_mcp(kw):
    d = _fetch_json(f"{MCP_REGISTRY}/v0.1/servers?search={_enc(kw)}&limit=50")
    if d is None:
        _egress("MCP Registry"); return 4
    servers = d.get("servers") or []
    for s in servers:
        srv = s.get("server") or {}
        repo = (srv.get("repository") or {}).get("url", "?")
        print(f"• {srv.get('name', '?')}\n    {srv.get('description', '')}\n    repo: {repo}")
    print(f"—— MCP server 命中 {len(servers)}(发现≠安装:命中→vet→注册 capability catalog kind:mcp)")
    return 0


def do_plugin(kw):
    kwl = kw.lower()
    hit = False
    for u in [x for x in PLUGIN_INDEXES.split(",") if x]:
        d = _fetch_json(u)
        if d is None:
            continue
        hit = True
        print(f"## 源: {u.split('githubusercontent.com/')[-1]}")
        for p in d.get("plugins") or []:
            tags = p.get("keywords") or p.get("tags") or []
            hay = f"{p.get('name', '')} {p.get('description', '')} {' '.join(tags)}".lower()
            if kwl not in hay:
                continue
            score = (p.get("verification") or {}).get("score")
            cat = p.get("category", "-")
            tag = f"{cat}; score={score}" if score is not None else cat
            src = p.get("homepage") or (p.get("source") or {}).get("url") if isinstance(p.get("source"), dict) else p.get("source")
            print(f"• {p.get('name', '?')}  [{tag}]\n    {p.get('description', '')}\n    src: {src}")
    if not hit:
        _egress("plugin marketplace"); return 4
    print("—— plugin(发现≠安装:命中→vet→capability catalog kind:plugin + 创始人 /plugin install)")
    return 0


def do_profile(kw):
    md = _fetch(PROFILE_INDEX)
    if md is None:
        _egress("subagent 库"); return 4
    pat = re.compile(r"^- \[\*\*.*\]\(.*\.md\)", re.I)
    n = 0
    for line in md.splitlines():
        if pat.match(line) and kw.lower() in line.lower():
            print("• " + line[2:]); n += 1
            if n >= 30:
                break
    print(f"—— profile/agent(发现≠安装:命中→fetch 该 .md → 1:1 映射成 roster role + roles/<role>.md)")
    return 0


def do_skill(kw):
    # the primary source: ranking, auditing and a security gate all included
    d = _fetch_json(f"{OAS_API}/api/agent/resolve?task={_enc(kw)}&agent=claude", timeout=25)
    if d is not None:
        print("## 源: OpenAgentSkill(排序+审计 API)")
        cands = ([d.get("selected")] if d.get("selected") else []) + (d.get("alternatives") or [])
        for c in cands:
            sk = (c or {}).get("skill")
            if not sk:
                continue
            reasons = c.get("recommendation_reasons") or []
            print(f"• {sk.get('name') or sk.get('slug')}  [{sk.get('category', '-')}; match={c.get('match_score', '?')}]")
            print(f"    {sk.get('description', '')}")
            print(f"    repo: {sk.get('github_repo', '?')}  | {reasons[0] if reasons else ''}")
            g = c.get("safety_gate") or c.get("decision")
            if isinstance(g, dict):
                gr = "; ".join(g.get("reasons") or [])
                print(f"    gate: {g.get('badge') or g.get('tier') or '?'} · {g.get('recommended_action', '')} [{gr}]")
            elif g is not None:
                print(f"    gate: {g}")
    else:
        print("## 源: OpenAgentSkill 不可达(egress 受限时正常;deploy 重试)")
    # a fallback list, unranked and unaudited
    for u in [x for x in SKILL_INDEXES.split(",") if x]:
        md = _fetch(u)
        if md is None:
            continue
        print(f"## 源: {u.split('githubusercontent.com/')[-1]}")
        n = 0
        for line in md.splitlines():
            if kw.lower() in line.lower() and re.search(r"skill|http", line, re.I):
                print(line); n += 1
                if n >= 20:
                    break
    print("—— skill(① OpenAgentSkill 排序+安全门优先,② awesome-list 粗筛兜底;命中→vet→取或自写 SKILL.md)")
    return 0


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    kw = sys.argv[2] if len(sys.argv) > 2 else ""
    handlers = {"mcp": do_mcp, "plugin": do_plugin, "profile": do_profile, "skill": do_skill}
    if mode not in handlers:
        print("用法: discover.py {mcp|plugin|profile|skill} <关键词>", file=sys.stderr); return 2
    if not kw:
        print(f"用法: discover.py {mode} <关键词>", file=sys.stderr); return 2
    return handlers[mode](kw)


if __name__ == "__main__":
    sys.exit(main())
