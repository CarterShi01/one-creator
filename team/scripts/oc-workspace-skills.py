#!/usr/bin/env python3
"""OC workspace-scoped skills activation — ADR 0024 phase-1 slice (glue-only).

Point a profile's ``skills.external_dirs`` at the active project's skill bundle
(``<hermes-home>/projects/<slug>/skills``) so project-exclusive skills resolve
ONLY when that project is active, and vanish otherwise. No engine patch — this
is the small idempotent config rewrite the eventual build-time
workspace-activation hook will perform; runnable by hand on workspace switch.

Resolution contract (vendor ``agent/skill_utils.py``): effective skill dirs =
``[<HERMES_HOME>/skills] + skills.external_dirs`` (config order; local wins on
name collision). A profile session sets HERMES_HOME to the *profile* home, and
relative ``external_dirs`` resolve against it — so to reach the top-level
``projects/`` dir we write ABSOLUTE paths.

Usage:
    oc-workspace-skills.py --root <hermes-home> --profile <name> --slug <slug>
    oc-workspace-skills.py --root <hermes-home> --profile <name> --clear
    oc-workspace-skills.py ... --dry-run        # print resulting external_dirs, don't write

``--profile`` omitted ⇒ act on the top-level ``<root>/config.yaml`` (the default
profile / hermes-home root sessions).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import List, Optional

# Prefer ruamel.yaml (round-trip: preserves comments/order in real profile
# configs); fall back to PyYAML if unavailable.
try:  # pragma: no cover - import shim
    from ruamel.yaml import YAML  # type: ignore

    _yaml = YAML()
    _yaml.preserve_quotes = True

    # Keep round-trip minimal: emit None as the literal ``null`` (ruamel's default
    # is an empty scalar, which would rewrite unrelated ``key: null`` lines).
    def _none_repr(representer, _data):
        return representer.represent_scalar("tag:yaml.org,2002:null", "null")

    _yaml.representer.add_representer(type(None), _none_repr)

    def _load(path: Path):
        return _yaml.load(path.read_text(encoding="utf-8")) or {}

    def _dump(obj, path: Path) -> None:
        import io

        buf = io.StringIO()
        _yaml.dump(obj, buf)
        path.write_text(buf.getvalue(), encoding="utf-8")

    _RUAMEL = True
except Exception:  # pragma: no cover
    import yaml  # type: ignore

    def _load(path: Path):
        return yaml.safe_load(path.read_text(encoding="utf-8")) or {}

    def _dump(obj, path: Path) -> None:
        path.write_text(yaml.safe_dump(obj, allow_unicode=True, sort_keys=False), encoding="utf-8")

    _RUAMEL = False


# Auto mode: the gateway sets os.environ["TERMINAL_CWD"] on every workspace
# switch (server.py) and rewrites config.yaml (which busts the external_dirs
# mtime cache). ``external_dirs`` is run through os.path.expandvars, so a single
# static sentinel auto-follows the active workspace with NO per-switch rewrite
# and NO engine patch. Each project's <workspace>/.oc-skills is a symlink to its
# canonical bundle under hermes-home/projects/<slug>/skills (content stays in
# the brain home, notebook-backed; the symlink is a machine-local pointer).
WORKSPACE_SKILLS_DIRNAME = ".oc-skills"
AUTO_SENTINEL = "${TERMINAL_CWD}/" + WORKSPACE_SKILLS_DIRNAME


def project_skills_dir(root: Path, slug: str) -> Path:
    """Absolute path to a project's skill bundle under hermes-home."""
    return (root / "projects" / slug / "skills").resolve()


def profile_config(root: Path, profile: Optional[str]) -> Path:
    return (root / "profiles" / profile / "config.yaml") if profile else (root / "config.yaml")


def compute_external_dirs(root: Path, slug: Optional[str]) -> List[str]:
    """Portable, container-correct external_dirs entry for STATIC activation.

    Emits ``${HERMES_HOME}/projects/<slug>/skills`` (expanded via os.environ at
    resolve time) rather than a host-absolute path: the gateway runs in a
    container where HERMES_HOME=/home/hermes/.hermes, so a host path would be
    invalid there and silently skipped. ``os.environ["HERMES_HOME"]`` stays the
    top-level home even in a profile session (the active profile is bound via a
    context override, not the env var), so this resolves to the right place.
    """
    if not slug:
        return []
    return ["${HERMES_HOME}/projects/%s/skills" % slug]


def set_external_dirs(config_path: Path, dirs: List[str]) -> None:
    """Idempotently set ``skills.external_dirs`` in a profile config, preserving
    everything else (comments/order when ruamel is present)."""
    cfg = _load(config_path) if config_path.exists() else {}
    if not isinstance(cfg, dict):
        raise SystemExit(f"{config_path}: top-level YAML is not a mapping")
    skills = cfg.get("skills")
    if not isinstance(skills, dict):
        skills = {}
        cfg["skills"] = skills
    skills["external_dirs"] = list(dirs)
    config_path.parent.mkdir(parents=True, exist_ok=True)
    _dump(cfg, config_path)


def activate(root: Path, profile: Optional[str], slug: str, dry_run: bool = False) -> List[str]:
    dirs = compute_external_dirs(root, slug)
    if not dry_run:
        set_external_dirs(profile_config(root, profile), dirs)
    return dirs


def clear(root: Path, profile: Optional[str], dry_run: bool = False) -> List[str]:
    if not dry_run:
        set_external_dirs(profile_config(root, profile), [])
    return []


def set_auto(root: Path, profile: Optional[str], dry_run: bool = False) -> List[str]:
    """One-time per profile: make external_dirs auto-follow the active workspace."""
    if not dry_run:
        set_external_dirs(profile_config(root, profile), [AUTO_SENTINEL])
    return [AUTO_SENTINEL]


def link_workspace(workspace: Path, root: Path, slug: str, dry_run: bool = False) -> Path:
    """Create <workspace>/.oc-skills -> hermes-home/projects/<slug>/skills.

    The canonical skill content lives under hermes-home (notebook-backed); this
    symlink is the machine-local pointer that the AUTO_SENTINEL resolves through.
    Idempotent: replaces an existing matching symlink.
    """
    target = project_skills_dir(root, slug)
    link = (workspace / WORKSPACE_SKILLS_DIRNAME)
    if dry_run:
        return link
    target.mkdir(parents=True, exist_ok=True)
    if link.is_symlink() or link.exists():
        if link.is_symlink() and link.resolve() == target:
            return link
        if link.is_symlink():
            link.unlink()
        else:
            raise SystemExit(f"{link} exists and is not a symlink — refusing to clobber")
    link.symlink_to(target, target_is_directory=True)
    return link


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="OC workspace-scoped skills activation (ADR 0024 slice)")
    ap.add_argument("--root", required=True, type=Path, help="hermes-home root (top-level)")
    ap.add_argument("--profile", default=None, help="profile name (omit = top-level config.yaml)")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--auto", action="store_true",
                   help="set external_dirs to the auto sentinel (auto-follows active workspace; one-time per profile)")
    g.add_argument("--link", metavar="WORKSPACE", type=Path,
                   help="create <WORKSPACE>/.oc-skills -> projects/<slug>/skills (needs --slug)")
    g.add_argument("--slug", help="STATIC activate: write absolute projects/<slug>/skills into external_dirs")
    g.add_argument("--clear", action="store_true", help="clear external_dirs (no project active)")
    ap.add_argument("--dry-run", action="store_true", help="print result, don't write")
    a = ap.parse_args(argv)

    root = a.root.resolve()
    if a.link is not None:
        if not a.slug:
            ap.error("--link requires --slug")
        link = link_workspace(a.link.resolve(), root, a.slug, a.dry_run)
        verb = "would link" if a.dry_run else "linked"
        print(f"[link] {verb} {link} -> {project_skills_dir(root, a.slug)}")
        return 0
    if a.auto:
        dirs = set_auto(root, a.profile, a.dry_run)
        action = "auto"
    elif a.clear:
        dirs = clear(root, a.profile, a.dry_run)
        action = "clear"
    else:
        dirs = activate(root, a.profile, a.slug, a.dry_run)
        action = f"activate slug={a.slug}"
        if not (root / "projects" / a.slug / "skills").is_dir():
            print(f"warn: projects/{a.slug}/skills not found under {root} "
                  f"(entry written anyway; engine skips it until the dir exists)", file=sys.stderr)
    tgt = profile_config(root, a.profile)
    verb = "would set" if a.dry_run else "set"
    print(f"[{action}] {verb} {tgt} skills.external_dirs = {dirs} (yaml={'ruamel' if _RUAMEL else 'pyyaml'})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
