"""The single public gate of the materialize engine.

Every external consumer goes through it:

    from materialize import api          # needs team/ on sys.path (a stable package boundary)
    roster = api.roster()                # the resolved roster
    v      = api.role_view(role, roster) # one role's derived view
    tools  = api.tools_view()            # resource → endpoint view
    engines = api.hands()                # the engine registry; its location is hidden here
    api.usage.record(...)                # the runtime usage ledger
    api.paths.resolve_hermes_home()      # runtime path resolution
    api.validate()                       # the consistency gate → (rc, output)
    api.compile()                        # declarations → .gen artifacts

Design contract:
- This is the only place in the repo that touches materialize's internal sys.path.
  Consumers never insert internal paths, so moving an internal module changes only
  this file.
- compile/deploy have side effects (writing .gen, landing on hands);
  model/roster/hands/role_view/tools_view are pure reads.
"""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))   # team/materialize/
_TEAM = os.path.dirname(_HERE)                        # team/
_REPO = os.path.dirname(_TEAM)                        # repo root

# ── Internal path bootstrap: the only sys.path manipulation for materialize ──
# Adds the internal subdirectories so internal modules' bare imports keep working.
# Rearranging those subdirectories changes only this list.
for _sub in ("model", "compile", "state"):
    _p = os.path.join(_HERE, _sub)
    if os.path.isdir(_p) and _p not in sys.path:
        sys.path.insert(0, _p)

# Re-exports of the internal modules; prefer the convenience functions below.
import roster_resolver as resolver   # noqa: E402
import emit                          # noqa: E402
import oc_usage as usage             # noqa: E402
import oc_paths as paths             # noqa: E402
import projector                     # noqa: E402  the render backend
import plugins                       # noqa: E402  where cc-plugin materialization commands come from

import yaml as _yaml                 # noqa: E402


# Truth-source paths; the gate hides the internal convention.
# `resolver.load_roster()` with no argument loads the example fixture, which is for
# selftests only. This gate loads the real roster by default so consumers never
# assemble a path themselves.
CORE_ROSTER = os.path.join(_TEAM, "core", "roster.yaml")


# ── Read side: model / roles / resources / engines. Pure, no side effects ───
def roster(path=None):
    """The resolved real roster (core/roster.yaml, defaults plus every role). Pass `path`
    to override, e.g. with a selftest fixture."""
    return resolver.load_roster(path or CORE_ROSTER)


def resources(path=None, normalize=True):
    """The resolved resource registry."""
    return resolver.load_resources(path, normalize)


def role_view(role, roster_data):
    """One role's derived view (name/hand/project/skills/mcp/description), selectors
    already flattened."""
    return resolver.role_view(role, roster_data)


def role_by_name(roster_data, name):
    return resolver.role_by_name(roster_data, name)


def tools_view(registry=None):
    """The resource → endpoint view, derived from the capability catalog."""
    return resolver.tools_view(registry)


def model():
    """The full team model: roster plus resources, both resolved."""
    return {"roster": resolver.load_roster(), "resources": resolver.load_resources()}


def hands():
    """The engine registry (hands.yaml). The gate prefers core/ and falls back to
    render/, so its location is transparent to consumers."""
    for cand in (os.path.join(_TEAM, "core", "hands.yaml"),
                 os.path.join(_HERE, "compile", "hands.yaml")):
        if os.path.isfile(cand):
            with open(cand, encoding="utf-8") as f:
                return _yaml.safe_load(f) or {}
    raise FileNotFoundError("hands.yaml 未找到(core/ 或 render/)")


def agents():
    """Stable RoleRef directory derived from Team roles.

    The function name is retained as a public compatibility boundary for WorkItem validators;
    it no longer projects Engine/Hand identities or local Task capabilities.
    """
    roster_data = roster()
    out = {}
    for role in roster_data.get("roles", []) or []:
        name = role.get("name")
        if not name:
            continue
        view = role_view(role, roster_data)
        out["agent://%s" % name] = view
    return out


# ── Write side: validate / compile. Side effects, isolated in a subprocess ──
def validate(regen=False):
    """The consistency gate. Returns (rc, combined_output); regen=True regenerates .gen first."""
    import subprocess
    cmd = [sys.executable, os.path.join(_HERE, "model", "validate_roster.py")]
    if regen:
        cmd.append("--regen")
    r = subprocess.run(cmd, capture_output=True, text=True)
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def render_profiles():
    """gen-profiles: declarations → .gen/profiles + roles.tsv. Returns (rc, combined_output)."""
    import subprocess
    r = subprocess.run([sys.executable, os.path.join(_HERE, "compile", "hermes", "gen-profiles.py")],
                       capture_output=True, text=True)
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def render_portal(timeout=60):
    """gen-portal-view → .gen/portal.json, the portal's data. Best effort; returns rc, or
    None on exception."""
    import subprocess
    try:
        r = subprocess.run([sys.executable, os.path.join(_HERE, "compile", "views", "gen-portal-view.py")],
                           capture_output=True, timeout=timeout)
        return r.returncode
    except Exception:
        return None


def compile(hands=None):  # noqa: A001  the verb on the gate, deliberately shadowing the builtin
    """Declarations → .gen artifacts (gen-profiles plus the views). `hands` is reserved;
    everything is compiled today. Returns [(script, rc, output), ...]."""
    import subprocess
    scripts = [
        os.path.join(_HERE, "compile", "hermes", "gen-profiles.py"),
        os.path.join(_HERE, "compile", "views", "gen-roster-view.py"),
        os.path.join(_HERE, "compile", "views", "gen-portal-view.py"),
        os.path.join(_REPO, "distribution", "bundle", "build_bundle.py"),
        # Distribution owns transport artifacts; Team still supplies the
        # declarations/compiler consumed by the bundle builder during this stage.
    ]
    outs = []
    for s in scripts:
        r = subprocess.run([sys.executable, s], capture_output=True, text=True)
        outs.append((s, r.returncode, (r.stdout or "") + (r.stderr or "")))
    return outs


def deploy(all=True, board=None):  # noqa: A002  a gate verb
    """Make declarations take effect on the hands: materialized profiles into the managed
    provider home. The coupling is in the contract, not the path.

    Must run inside the agent container (it needs the hermes CLI). It writes the live
    provider home and may restart the agent, so it needs deployment-machine
    privileges. Returns (rc, output)."""
    import subprocess
    cmd = ["bash", os.path.join(_HERE, "install", "install-team.sh")]
    if all:
        cmd.append("--all")
    if board:
        cmd += ["--board", board]
    r = subprocess.run(cmd, capture_output=True, text=True)
    return r.returncode, (r.stdout or "") + (r.stderr or "")


# Common path constants, so consumers never assemble one themselves
TEAM_DIR = _TEAM
REPO_DIR = _REPO
MATERIALIZE_DIR = _HERE
