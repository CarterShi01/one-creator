"""brain-mcp - reachability: the hard dispatch-reachability gate
(deterministic rule, no LLM involved).

The rule in one sentence: **a remote hand + a non-t2 project = dispatch
denied** (that project has no git remote, so a cross-machine hand can't
reach its working copy; using git as the cross-machine medium is a hard
rule of cc-codex collaboration). A same-machine hand is allowed at any
tier; a t2 project is allowed for any hand.

Hand locality is decided in three tiers, first match wins:
  1. Instance-level env `OC_HAND_LOCALITY=local|remote` -- an explicit
     deployment-side declaration (e.g. set `remote` on an instance
     dedicated to remote hands);
  2. Client IP heuristic (pulled from ctx's client host over HTTP
     transport): loopback / docker subnet / OC_TS_IP (this machine's
     own tailnet address) = local, everything else = remote;
     OC_LOCAL_IPS can add extra addresses to the allowlist
     (comma-separated);
  3. Unavailable (stdio / internal call / structural change) ->
     unknown: defaults to **fail-open as local** (so as not to
     accidentally hurt existing local hands), and is treated as remote
     (tightened) when `OC_REACH_GATE=strict`.
Master switch: `OC_REACH_GATE=off|0` turns the gate off (on by
default); a denied dispatch always returns a readable reason, never
fails silently.
Project substrate tier is read only from the registry declaration
(derivation belongs to the host side's ensure/doctor; the container's
filesystem cannot be trusted for this).
"""
import ipaddress
import os

import projects_registry as R

_DOCKER_NETS = ("172.16.0.0/12",)   # docker's default bridge subnet (calls between containers on the same host)


def _local_hosts():
    hosts = {"127.0.0.1", "::1", "localhost"}
    ts = os.environ.get("OC_TS_IP", "").strip()
    if ts:
        hosts.add(ts)
    extra = os.environ.get("OC_LOCAL_IPS", "")
    hosts |= {h.strip() for h in extra.split(",") if h.strip()}
    return hosts


def _client_host(ctx):
    """Best-effort extraction of the HTTP client host from the FastMCP Context; if any layer of the expected structure is missing -> None (unknown)."""
    try:
        req = ctx.request_context.request          # starlette Request(HTTP transport)
        return getattr(getattr(req, "client", None), "host", None)
    except Exception:
        return None


def locality(ctx):
    forced = os.environ.get("OC_HAND_LOCALITY", "").strip().lower()
    if forced in ("local", "remote"):
        return forced
    host = _client_host(ctx)
    if host is None:
        return "remote" if os.environ.get("OC_REACH_GATE", "").lower() == "strict" else "local"
    if host in _local_hosts():
        return "local"
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_loopback or any(ip in ipaddress.ip_network(n) for n in _DOCKER_NETS):
            return "local"
    except ValueError:
        pass
    return "remote"


def substrate(slug):
    """Project substrate tier: **trusts only the registry declaration**
    (with git_remote as a fallback). None = unknown.
    Deliberately not derived on the spot here: the server runs inside a
    container, and the container's filesystem is not the host's truth
    (confirmed live: a t2 project was misjudged as t0 from the
    container's point of view). Derivation belongs only to the host
    side (oc-init/ensure writes the declaration, doctor --drift catches
    drift)."""
    rec = R.read(slug) or {}
    sub = rec.get("substrate")
    if not sub and rec.get("git_remote"):
        sub = "t2"
    return sub


def gate(slug, ctx):
    """The reachability gate checked before picking up work: allow -> None; deny -> an error dict with a readable reason (understandable by both hands and the board)."""
    mode = os.environ.get("OC_REACH_GATE", "on").lower()
    if mode in ("off", "0", "false"):
        return None
    if locality(ctx) != "remote":
        return None
    sub = substrate(slug)
    if sub == "t2":
        return None
    if sub is None and mode != "strict":
        return None   # unknown substrate fails open (only strict mode denies)
    return {
        "error": "unreachable",
        "gate": "reachability (ADR 0061 ⑨)",
        "project": slug,
        "substrate": sub or "unknown",
        "reason": (f"拒派:远程手 × 项目 '{slug}' substrate={sub or '未知'}(非 t2)——项目无 git remote,"
                   f"跨机手够不着其工作副本(跨机介质=git)。解:①给项目配 remote 升 t2 后重跑 "
                   f"oc-init/registry 刷新;②改派本机手;③如判定有误,设 OC_HAND_LOCALITY=local 或 "
                   f"OC_LOCAL_IPS 补白名单。"),
    }
