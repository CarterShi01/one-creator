#!/usr/bin/env python3
"""brain-mcp · projects_sync -- Storage Project registry -> Hermes WebUI handles.

Materializes Storage's `project.registry` into workspace handles the
WebUI can select from:
  - Local projects (remote=false): handle = local_workdir = the real
    clone. If it exists, register it; if missing, warn loudly (never
    auto-clone).
  - Remote projects (remote=true): handle = local_workdir = a **thin
    shell**. Creates an empty directory plus a `.oc/project.yaml`
    pointer (the slug), so it's selectable in the webui workspace
    dropdown and usable as a chat project scope; real execution happens
    remotely (the board path).
The handle view is Hermes Provider-native UI state, written into the
Storage-managed `provider.hermes.home/webui`; Project records and squad
data always stay in their own business stores.

Why a shell is needed: webui chat's project context comes from the
selected workspace; a remote project has no local repo, so giving it a
shell (pointing at the central record) lets it be selected in chat too
and have its scope resolved through Brain. The shell is a handle, not a
repo and not a source of truth.

This adapter must run inside a Brain/admin process that can see both
the OC Storage root and the Provider Home; the Hermes Agent container
only receives the Provider subtree and doesn't perform cross-store
materialization.
  python3 brain-mcp/domains/project/projects_sync.py [--dry-run]

Dependencies: projects_registry (same directory, stdlib-only). No
pyyaml dependency.
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
_BRAIN = os.path.dirname(os.path.abspath(__file__))
while _BRAIN != os.path.dirname(_BRAIN) and not os.path.isfile(os.path.join(_BRAIN, "_paths.py")):
    _BRAIN = os.path.dirname(_BRAIN)
if _BRAIN not in sys.path:
    sys.path.insert(0, _BRAIN)
import _paths  # noqa: F401,E402
import projects_registry as reg  # noqa: E402
import storage_port  # noqa: E402


def _provider_home():
    """Managed provider root; explicit HERMES_HOME is an isolated-test/admin pin only."""
    if storage_port.configured():
        return storage_port.provider_home("hermes")
    pinned = os.environ.get("HERMES_HOME")
    if pinned:
        return os.path.abspath(os.path.expanduser(pinned))
    raise RuntimeError("Storage port is not configured; HERMES_HOME is only an explicit test/admin pin")


def _global_workspaces_file():
    """Hermes-native WebUI state under the managed Provider Home."""
    sd = os.environ.get("HERMES_WEBUI_STATE_DIR") or os.path.join(_provider_home(), "webui")
    return os.path.join(os.path.abspath(os.path.expanduser(sd)), "workspaces.json")


def _workspace_root():
    return os.path.abspath(os.path.expanduser(os.environ.get("OC_WORKSPACE_ROOT") or "/workspace"))


def _load_json(p, default):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f) or default
    except (OSError, ValueError):
        return default


# -- sync: registry -> handles (creating shells) + the global workspaces.json --

def _ensure_stub(handle, slug, dry=False):
    """A thin shell for a remote project: creates the directory plus the .oc/project slug anchor (the unified anchor format). Returns (action)."""
    if dry:
        return "would-stub" if not os.path.isdir(handle) else "stub-exists"
    os.makedirs(os.path.join(handle, ".oc"), exist_ok=True)
    # the unified slug anchor is .oc/project (one line, just the slug; project.py:_marker_slug reads this); no git needed, identical for local and remote.
    ptr = os.path.join(handle, ".oc", "project")
    if not os.path.isfile(ptr):
        with open(ptr, "w", encoding="utf-8") as f:
            f.write(f"# OC remote-project stub → Brain project.registry:{slug}\n{slug}\n")
    # a visible placeholder note, so nobody mistakes this for an empty repo
    rm = os.path.join(handle, "REMOTE-PROJECT.md")
    if not os.path.isfile(rm):
        with open(rm, "w", encoding="utf-8") as f:
            f.write(f"# {slug}(远程项目壳)\n\n"
                    f"这是远程项目 **{slug}** 的本地壳(handle),不是工作副本。\n"
                    f"真执行在远端；项目记录由 Brain 从 Storage `project.registry` 解析，"
                    f"ProjectRef 为 `{slug}`。\n")
    return "stub-ready"


def sync(dry=False):
    ws_root = _workspace_root()
    gw = _global_workspaces_file()
    report = {"local_ok": [], "local_missing": [], "remote_stub": [], "handles": []}

    for rec in reg.list_all():
        slug = rec.get("slug")
        if not slug:
            continue
        is_remote = bool(rec.get("remote"))
        handle = rec.get("local_workdir") or os.path.join(ws_root, slug)
        handle = os.path.abspath(os.path.expanduser(handle))
        # write the derived handle back into the registry (if it wasn't already set)
        if not rec.get("local_workdir") and not dry:
            reg.ensure(slug, local_workdir=handle)

        if is_remote:
            action = _ensure_stub(handle, slug, dry=dry)
            report["remote_stub"].append((slug, action, handle))
        else:
            if os.path.isdir(handle):
                report["local_ok"].append((slug, handle))
            else:
                report["local_missing"].append((slug, handle))
                continue  # local project missing its real clone: no shell, no registration (loud, but non-blocking)
        report["handles"].append({"path": handle, "name": slug})

    # merges into the global workspaces.json: keeps non-project entries (like Home), project handles come from the registry (deduped by path)
    existing = _load_json(gw, [])
    handle_paths = {h["path"] for h in report["handles"]}
    merged = [w for w in existing
              if (w.get("path") or "").rstrip("/") not in
              {p.rstrip("/") for p in handle_paths}]
    # keeps the Home/workspace root entry first (if it already existed)
    merged_paths = {(w.get("path") or "").rstrip("/") for w in merged}
    for h in report["handles"]:
        if h["path"].rstrip("/") not in merged_paths:
            merged.append(h)
    if not dry:
        os.makedirs(os.path.dirname(gw), exist_ok=True)
        with open(gw, "w", encoding="utf-8") as f:
            json.dump(merged, f, ensure_ascii=False, indent=2)
    report["workspaces_file"] = gw
    report["workspaces_count"] = len(merged)
    return report


# -- the unified materializer: registry x squad -> a global view plus
# per-profile scoped views --
# Replaces the old sync (global only) plus the old all-members-symlink
# scheme (no scoping, and absolute symlinks break across containers).
# Writes real files native to the Provider, shared through the managed
# Provider Home bind mount; the `/workspace/*` entries are resolved by
# the WebUI container itself, so where this runs doesn't matter (host or
# brain-mcp container both work). Rebuilt from the registry each time
# (never merged) -> anything no longer in the registry is automatically
# cleaned up.

_NONPROJECT_NAMES = {"home"}   # preserved non-project entry (Home = the /workspace root), included in every view


def _enabled_profiles(slug):
    """Reads squad.yaml's enabled.profiles (a minimal stdlib-only parser; missing file or missing section -> [])."""
    try:
        lines = open(reg.squad_path(slug), encoding="utf-8").read().splitlines()
    except OSError:
        return []
    out, in_profiles = [], False
    for ln in lines:
        s = ln.strip()
        if not s or s.startswith("#"):
            continue
        if s.endswith(":"):                 # a bare key (e.g. enabled: / profiles:)
            in_profiles = (s[:-1].strip() == "profiles")
            continue
        if in_profiles and s.startswith("- "):
            out.append(s[2:].strip())
        else:                               # anything that isn't a list item -> exits the profiles section
            in_profiles = False
    return out


def _project_entries(dry=False):
    """All registry projects -> [{path,name,slug}] (remote projects get their thin shell created along the way; no existence filtering here -- the webui container filters that itself)."""
    out = []
    for rec in reg.list_all():
        slug = rec.get("slug")
        if not slug:
            continue
        handle = os.path.abspath(os.path.expanduser(
            rec.get("local_workdir") or os.path.join(_workspace_root(), slug))).rstrip("/")
        if bool(rec.get("remote")):
            _ensure_stub(handle, slug, dry=dry)
        out.append({"path": handle, "name": slug, "slug": slug})
    return out


def _home_entries(projects):
    """Pulls the non-project entries (Home) worth keeping out of the existing global file, filtering out any path that overlaps a project."""
    pset = {p["path"].rstrip("/") for p in projects}
    existing = _load_json(_global_workspaces_file(), [])
    return [w for w in existing
            if (w.get("path") or "").rstrip("/") not in pset
            and (w.get("name") or "").strip().lower() in _NONPROJECT_NAMES]


def _write_views(path, entries, dry):
    if dry:
        return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.islink(path):                # an old absolute symlink -> replaced with a real file (fixes dangling links across containers for good)
        os.unlink(path)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(entries, f, ensure_ascii=False, indent=2)


def materialize_views(dry=False):
    """Unified materialization: a global view (default, all projects) plus
    a scoped view for each named profile (= the projects it appears in
    via squad). Which projects a profile sees falls out naturally from
    which project squads it's enabled in (project-granularity scoping
    for free); Home is included as a fallback in every view."""
    projects = _project_entries(dry=dry)
    home = _home_entries(projects)
    report = {"global": len(home) + len(projects), "profiles": []}

    # 1) global view (read by the default profile) = Home + every project (rebuilt from the registry)
    _write_views(_global_workspaces_file(),
                 home + [{"path": p["path"], "name": p["name"]} for p in projects], dry)

    # 2) invert project->enabled profiles into profile->[projects]
    prof2projs = {}
    for p in projects:
        for prof in _enabled_profiles(p["slug"]):
            prof2projs.setdefault(prof, []).append(p)

    # 3) each named profile writes its own scoped view (real files, replacing the old symlinks)
    profiles_dir = os.path.join(_provider_home(), "profiles")
    try:
        names = sorted(d for d in os.listdir(profiles_dir)
                       if os.path.isdir(os.path.join(profiles_dir, d)))
    except OSError:
        names = []
    for prof in names:
        scoped = prof2projs.get(prof, [])
        _write_views(os.path.join(profiles_dir, prof, "webui_state", "workspaces.json"),
                     home + [{"path": p["path"], "name": p["name"]} for p in scoped], dry)
        report["profiles"].append((prof, [p["slug"] for p in scoped]))
    return report


def main():
    ap = argparse.ArgumentParser(description="注册表 → webui workspace 句柄(建壳)")
    ap.add_argument("--dry-run", action="store_true", help="只打印,不落盘")
    args = ap.parse_args()

    # Standalone execution is an admin composition root. Runtime imports arrive
    # through app.wiring and therefore already have this port bound.
    if not storage_port.configured():
        repo = os.path.dirname(_BRAIN)
        if repo not in sys.path:
            sys.path.insert(0, repo)
        import storage
        storage.root(required=True)
        storage.require_activation(storage.OC_CORE_SCOPE)
        storage_port.configure(storage)

    print(f"  projects 根: {reg.root()}")
    print(f"  全局 workspaces.json: {_global_workspaces_file()}")

    r = materialize_views(dry=args.dry_run)
    print(f"  全局(default profile):{r['global']} 条" + ("(dry)" if args.dry_run else ""))
    print(f"  per-profile scoped 视图:{len(r['profiles'])} 个 profile(= 它被 enable 进的项目 squad)")
    for prof, slugs in r["profiles"]:
        if slugs:
            print(f"     · {prof:18} → {', '.join(slugs)}")
    print("  统一物化器:registry × squad → 全局 + per-profile(实文件;取代旧全员软链)。")


if __name__ == "__main__":
    main()
