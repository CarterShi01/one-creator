#!/usr/bin/env python3
"""team-ops-mcp: the tool layer for team-builder (stdio MCP).

Wraps the team-ops pipeline's node scripts as typed tools, so team-builder calls
them like functions instead of reconstructing bash from prose. The tool
descriptions are the routing surface an agent picks a tool by.

glue-only: this service wraps existing scripts and rebuilds no analysis or
scanning engine; a script degrades gracefully when a third-party dependency is
missing.

Run (a profile pulls it up over stdio):
    python3 oc_app/domains/team/assets/governance/mcp/server.py
Registered by adding a stdio command entry to the team-builder profile's config.
"""
import json
import os
import socket
import subprocess
import sys

from mcp.server.fastmcp import FastMCP

# repo root: mcp → governance → assets → team → domains → oc_app → repo
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))))))
TEAM = os.path.join(REPO, "oc_app", "domains", "team")
PIPE = os.path.join(TEAM, "assets", "governance", "pipeline")
CHECKUP = os.path.join(TEAM, "assets", "governance", "checkup.py")
TEAM_CORE = os.path.join(TEAM, "infrastructure", "declaration_data", "core")

mcp = FastMCP("team-ops")


def _storage():
    if REPO not in sys.path:
        sys.path.append(REPO)
    import storage
    if not storage.configured():
        raise RuntimeError("OC Storage 未配置；Team MCP 不允许回退到 HERMES_HOME")
    storage.require_activation(storage.OC_CORE_SCOPE)
    return storage


def _squad_path(slug):
    storage = _storage()
    return os.fspath(storage.location("project.squad", project=slug).path)


def _run(cmd, timeout=90):
    """Run a script and return a structured result. JSON stdout parses into `data`;
    otherwise it goes into `text`. Never raises: a failure returns {ok:false,...} so
    the agent gets a clear signal instead of an exception."""
    try:
        p = subprocess.run(cmd, cwd=REPO, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "timeout", "cmd": cmd, "timeout_s": timeout}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": str(e), "cmd": cmd}
    out = (p.stdout or "").strip()
    res = {"ok": p.returncode == 0, "exit_code": p.returncode}
    if p.stderr and p.stderr.strip():
        res["stderr_tail"] = p.stderr.strip()[-600:]
    try:
        res["data"] = json.loads(out)
    except (ValueError, TypeError):
        res["text"] = out
    return res


@mcp.tool()
def team_discover(kind: str, query: str) -> dict:
    """Search the external ecosystem for a reusable capability. Discovery, not install.

    kind: which resource to look for — skill, mcp, plugin, or profile.
    query: keywords or a one-line description of the task.
    Returns candidates; a hit goes through team_vet then team_write to land it.
    """
    if kind not in {"skill", "mcp", "plugin", "profile"}:
        return {"ok": False, "error": f"kind 必须是 skill/mcp/plugin/profile,收到 {kind!r}"}
    return _run(["python3", os.path.join(PIPE, "discover", "discover.py"), kind, query])


@mcp.tool()
def team_evaluate(repo: str) -> dict:
    """Assess an open-source project's health, feeding the reuse-vs-write-it-yourself
    decision.

    repo: "owner/name".
    Returns {license, stars, forks, open_issues, desc}. The OpenSSF security score
    is not available from this endpoint; get it from the Scorecard CLI separately.
    """
    return _run(["python3", os.path.join(PIPE, "evaluate", "health.py"), repo])


@mcp.tool()
def team_vet(target: str, kind: str = "skill") -> dict:
    """Third-party security vetting before installing a candidate: injection,
    credential exfiltration, secrets.

    target: the local path of a downloaded candidate.
    kind: "skill" or "mcp", deciding which scanner runs.
    Returns findings plus a gate verdict. A missing scanner degrades to an install
    hint rather than a dead end; any finding is a human-in-the-loop gate, since
    third-party code is untrusted and installing it is a founder decision either
    way.
    """
    return _run(["bash", os.path.join(PIPE, "vet", "vet.sh"), target, "--kind", kind])


@mcp.tool()
def team_checkup(mode: str = "resource") -> dict:
    """Cross-cutting team checkup: finds structural debt and reports what needs
    governing.

        mode: "resource" (orphans, missing/duplicate descriptions, scope bloat —
              static, no LLM, fastest)
              "roster" (a quick routing probe, needs the LLM proxy)
              "roster-full" (a full, expensive stable-confusion evaluation)
              "usage" (assignment volume and zero-assignment roles from the board)
    The report is acted on per STEWARDSHIP.md's add/change/merge/retire discipline.
    """
    if mode == "resource":
        return _run(["python3", CHECKUP], timeout=120)
    if mode == "roster":
        return _run(["python3", CHECKUP, "--routing"], timeout=180)
    if mode == "roster-full":
        return _run(["python3", CHECKUP, "--full-routing"], timeout=900)
    if mode == "usage":
        return _run(["python3", CHECKUP, "--usage"], timeout=120)
    return {"ok": False, "error": f"mode 必须是 resource/roster/roster-full/usage,收到 {mode!r}"}


@mcp.tool()
def team_roster_read(what: str = "roster", slug: str = "") -> dict:
    """Read the current team truth source; always read this before answering a
    question about team state, never answer from memory.

    what: "roster" (roles, descriptions, bindings), "resources" (the equipment
          registry), or "squad" (one project's enabled subset, needs slug).
    slug: the project slug when what="squad".
    Returns the corresponding source file's content.
    """
    if what == "roster":
        path = os.path.join(TEAM_CORE, "roster.yaml")
    elif what == "resources":
        path = os.path.join(TEAM_CORE, "catalog.yaml")
    elif what == "squad":
        if not slug:
            return {"ok": False, "error": "what=squad 需传 slug"}
        path = _squad_path(slug)
        if not path:
            return {"ok": False, "error": "找不到 squad authority"}
    else:
        return {"ok": False, "error": f"what 必须是 roster/resources/squad,收到 {what!r}"}
    if not os.path.isfile(path):
        return {"ok": False, "error": f"不存在: {path}"}
    rel = os.path.relpath(path, REPO) if path.startswith(REPO) else path
    with open(path, encoding="utf-8") as f:
        return {"ok": True, "path": rel, "content": f.read()}


@mcp.tool()
def team_apply(message: str, deploy_only: bool = False, install_args: str = "") -> dict:
    """Land a change: a path-scoped local commit of the team/ truth source, plus a
    brain-side deploy.

    message: the commit message (ignored when deploy_only=True).
    deploy_only: skip the commit, just redeploy.
    install_args: extra arguments for the installer.
    Returns the commit short-sha and the deploy result. Pushing to the main branch
    is not this tool's job — the container has no push credentials. Before an
    irreversible or outward-facing action, present the plan and diff to the founder
    and get a yes first.
    """
    cmd = ["bash", os.path.join(PIPE, "apply", "apply.sh")]
    cmd += ["--deploy-only"] if deploy_only else [message]
    if install_args.strip():
        cmd += install_args.split()
    return _run(cmd, timeout=300)


def _probe_hand(eng):
    """Probe one engine or hand's online status, best-effort, never raising. Not active
    means planned; self means online; tcp means the port is reachable; local-config
    means the credential is present, so configured."""
    if eng.get("status") != "active":
        return "planned"
    probe = (eng.get("card") or {}).get("probe") or {}
    kind = probe.get("kind")
    if kind == "self":
        return "online"
    if kind == "tcp":
        target = os.path.expandvars(probe.get("target", ""))
        host, _, port = target.rpartition(":")
        if not host or not port.isdigit():
            return "unprobed"
        try:
            socket.create_connection((host, int(port)), timeout=2).close()
            return "online"
        except OSError:
            return "offline"
    if kind == "local-config":
        try:
            provider = os.fspath(_storage().provider_home("hermes").path)
        except Exception:  # noqa: BLE001  a liveness probe is always best-effort
            return "unprobed"
        cands = [os.path.join(provider, "claude-code", ".claude.json"),
                 os.path.join(provider, "claude-code", ".credentials.json")]
        return "configured" if any(os.path.isfile(c) for c in cands) else "unprobed"
    return "unprobed"


@mcp.tool()
def team_hands() -> dict:
    """List the currently connected peer Hands, their capability cards, and their
    online status.

    Call before dispatching work or choosing a hand — coding and multi-file work
    goes to CC, Windows desktop to Codex, pure brain consultation and governance to
    Hermes. The source is hands.yaml's capability cards plus a live probe.
    """
    try:
        import yaml
        with open(os.path.join(TEAM_CORE, "hands.yaml"), encoding="utf-8") as f:
            engines = (yaml.safe_load(f) or {}).get("hands") or {}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": f"读 hands.yaml 失败: {e}"}
    hands = [{"name": n, "status": _probe_hand(e), "card": e.get("card") or {}} for n, e in engines.items()]
    return {"ok": True, "hands": hands}


@mcp.tool()
def team_project_context(slug: str) -> dict:
    """Call before discussing a specific project's team building, to get that
    project's live state.

    slug: the project slug. Returns the project's team context —
    - squad:    which roles/equipment are enabled for it
    - identity: the project's profile (an optional about.yaml plus a recent tail of
                project memory decisions)
    - work:     a pointer to OC App's WorkItem/Backlog query surface; business
                data is never re-parsed inside this adapter
    Call before answering "what's this project's team missing"; progress and card
    state come from the owning OC App roles.
    """
    if not slug:
        return {"ok": False, "error": "需传 slug"}
    try:
        storage = _storage()
    except Exception as error:  # noqa: BLE001
        return {"ok": False, "error": str(error)}
    out = {"ok": True, "slug": slug}
    # squad
    try:
        import yaml
        sp = _squad_path(slug)
        out["squad"] = yaml.safe_load(open(sp, encoding="utf-8")) if os.path.isfile(sp) else None
    except Exception as e:  # noqa: BLE001
        out["squad"] = {"error": str(e)}
    # identity: an optional curated about.yaml plus a recent tail of project memory
    identity = {}
    ap = os.fspath(storage.location("project.about", project=slug).path)
    if os.path.isfile(ap):
        try:
            import yaml
            identity["about"] = yaml.safe_load(open(ap, encoding="utf-8"))
        except Exception:  # noqa: BLE001
            pass
    mp = os.path.join(os.fspath(storage.location(
        "project.memory", project=slug).path), "memory.md")
    if os.path.isfile(mp):
        identity["memory_tail"] = open(mp, encoding="utf-8").read()[-2000:]
    out["identity"] = identity or None
    out["work"] = {
        "authority": "oc-app",
        "tools": ["workitem/list-workitems", "workitem/get-workitem", "workexecution/list-cards"],
        "note": "Team MCP 不直读 WorkItem/Backlog，避免形成第二个业务权威。",
    }
    return out


if __name__ == "__main__":
    mcp.run()
