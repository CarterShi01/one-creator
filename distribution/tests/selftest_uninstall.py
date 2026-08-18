#!/usr/bin/env python3
"""Removal contract: what apply wrote, leave reclaims — and nothing else.

The gate this file guards is symmetry. A heuristic remover rots away from the
installer it mirrors; a ledger-driven one cannot, so every test here asserts the
ledger (plus the declared runtime paths) is the only inventory consulted.
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

DIST = Path(__file__).resolve().parents[1]
REPO = DIST.parent
for path in (DIST, DIST / "apply", DIST / "render", DIST / "targets"):
    sys.path.insert(0, str(path))

import uninstall  # noqa:E402
import project_context as rules_render  # noqa:E402
import loader as target_loader  # noqa:E402

REMOVER = DIST / "apply" / "uninstall.py"


def chk(label, cond, detail=None):
    print(("  ✓ " if cond else "  ✗ ") + label + ("" if cond else f" | {detail!r}"))
    assert cond, detail


def run(*args, ok=True):
    done = subprocess.run([sys.executable, str(REMOVER), *map(str, args)],
                          capture_output=True, text=True)
    if ok and done.returncode:
        raise AssertionError((done.stdout + done.stderr)[-1500:])
    return done


def ledger(home: Path, target: str, owned, runtime_paths) -> Path:
    state = home / ".oc" / "installations" / target / "user.json"
    state.parent.mkdir(parents=True, exist_ok=True)
    state.write_text(json.dumps({
        "schema": "oc.installed-state/1", "target": target, "scope": "user",
        "release_digest": "sha256:test", "adapter_version": 2, "profiles": [],
        "owned_files": [{"path": p, "digest": "sha256:x", "owner": "release"} for p in owned],
        "mcp_servers": [], "runtime_paths": runtime_paths,
        "applied_at": "2026-01-01T00:00:00+00:00"}, ensure_ascii=False, indent=2))
    return state


def touch(path: Path, body: str = "x") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body)
    return path


def main():
    print("== Distribution uninstall selftest ==")

    # ── 1. the managed-block markers are a byte contract shared with render ──
    chk("rules markers match distribution/render/project_context.py",
        (uninstall.MARK_BEGIN, uninstall.MARK_END)
        == (rules_render.MARK_BEGIN, rules_render.MARK_END))

    # ── 2. every shipped descriptor declares its runtime paths ──
    for name, document in target_loader.all_targets().items():
        chk(f"{name}: descriptor declares runtime paths",
            bool((document.get("uninstall") or {}).get("runtime_paths")))

    with tempfile.TemporaryDirectory() as td:
        home = Path(td)
        hand_home, runner_home = home / ".claude", home / ".oc"
        install_root = hand_home / "skills" / "one-creator"
        project = home / "work" / "demo"

        owned = ["agents/dev.md", ".claude-plugin/plugin.json"]
        for rel in owned:
            touch(install_root / rel)
        squad = touch(hand_home / ".oc-squad" / "one-creator.json")
        pycache = touch(hand_home / "hooks" / "lib" / "__pycache__" / "oc_mcp.pyc")
        mine = touch(hand_home / "hooks" / "my-own.sh")           # a user's own hook
        credentials = touch(hand_home / ".credentials.json", "secret")
        runner = touch(runner_home / "runner" / "oc_runner.py")
        anchor = touch(project / ".oc" / "project", "demo")
        target_dir = touch(home / "elsewhere" / "real.txt", "keep me").parent
        (runner_home / "work").symlink_to(target_dir)

        rules = touch(project / "CLAUDE.md",
                      "人手写的开头\n\n" + rules_render.MARK_BEGIN
                      + "\n受管块\n" + rules_render.MARK_END + "\n\n人手写的结尾\n")

        runtime = [{"root": "hand_home", "path": ".oc-squad", "why": "squad cache"},
                   {"root": "hand_home", "path": "hooks/lib", "why": "hook helper library"},
                   {"root": "hand_home", "path": ".credentials.json", "why": "trap: credential"},
                   {"root": "hand_home", "path": "../escape", "why": "trap: escapes"},
                   {"root": "runner_home", "path": "runner", "why": "runner", "shared": True},
                   {"root": "runner_home", "path": "work", "why": "symlink", "shared": True},
                   {"root": "project", "path": ".oc", "why": "anchor"}]
        state = ledger(home, "claude-code", owned, runtime)

        common = ["--state", state, "--install-root", install_root,
                  "--hand-home", hand_home, "--runner-home", runner_home,
                  "--project", project, "--rules-file", rules]

        # ── 3. dry run is the default and writes nothing ──
        before = sorted(str(p) for p in home.rglob("*"))
        out = run(*common)
        chk("dry run is the default", "--yes" in out.stdout)
        chk("dry run touches nothing", sorted(str(p) for p in home.rglob("*")) == before)

        # ── 4. a second installed target holds shared paths back ──
        codex_state = ledger(home, "codex", [], [])
        proposal = json.loads(run(*common, "--json").stdout)
        kept = {Path(item["path"]).name for item in proposal["kept_shared"]}
        chk("shared paths are kept while another target is installed",
            kept == {"runner", "work"}, proposal["kept_shared"])
        chk("the surviving target is named in the plan",
            proposal["kept_shared"][0]["kept_for"] == ["codex"])
        # A ledger read from an unconventional location must not count itself.
        stray = home / "stray" / "claude-code-copy"
        stray.mkdir(parents=True)
        (stray / "user.json").write_text(state.read_text())
        alone = json.loads(run("--state", stray / "user.json", "--install-root", install_root,
                               "--hand-home", hand_home, "--runner-home", runner_home,
                               "--json").stdout)
        chk("a ledger is never its own survivor", alone["survivors"] == [], alone["survivors"])

        # ── 5. red lines are refused by the plan, not by luck ──
        refused = {Path(item["path"]).name: item["why"] for item in proposal["refused"]}
        chk("credential files are refused", refused.get(".credentials.json") == "credential file")
        chk("paths escaping every root are refused",
            any("escapes" in why for name, why in refused.items() if name == "escape"), refused)

        # ── 6. removal reclaims exactly the ledger's claim ──
        os.replace(codex_state.parent, codex_state.parent.with_name("codex.uninstalled-x"))
        backup = home / "backup"
        result = json.loads(run(*common, "--yes", "--json", "--backup-dir", backup).stdout)

        chk("owned files are gone", not (install_root / "agents" / "dev.md").exists())
        chk("declared runtime state is gone", not squad.exists() and not pycache.exists())
        chk("the empty install root is reclaimed", not install_root.exists())
        chk("shared paths go once nothing else is installed",
            not runner.exists() and not (runner_home / "work").exists())
        chk("a symlink loses the link and never its target",
            (target_dir / "real.txt").read_text() == "keep me")
        chk("the project anchor is gone", not anchor.exists())
        chk("credentials are untouched", credentials.read_text() == "secret")
        chk("a user's own hook survives", mine.exists())
        chk("a directory holding user files is not reclaimed", mine.parent.is_dir())

        body = rules.read_text()
        chk("the managed rules block is stripped", uninstall.MARK_BEGIN not in body)
        chk("prose around the block survives",
            "人手写的开头" in body and "人手写的结尾" in body, body)

        # ── 7. removal stays reversible: backup kept, ledger archived not deleted ──
        chk("removed files are in the backup",
            (backup / "install_root" / "agents" / "dev.md").is_file())
        archived = Path(result["archived_ledger"])
        chk("the ledger is archived rather than deleted", archived.exists())
        chk("the archive names the target", archived.name.startswith("claude-code.uninstalled-"))
        chk("the live ledger is gone", not state.exists())

        # ── 8. removal is idempotent and refuses without a ledger ──
        again = run("--state", state, "--install-root", install_root, ok=False)
        chk("a second leave refuses instead of guessing", again.returncode != 0)

    print("Distribution uninstall selftest: all green")


if __name__ == "__main__":
    main()
