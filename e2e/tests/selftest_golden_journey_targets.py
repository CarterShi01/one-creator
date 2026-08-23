#!/usr/bin/env python3
"""Cross-target binding gate for the five P4 user journeys."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DIST = ROOT / "distribution"
sys.path[:0] = [str(DIST), str(DIST / "model"), str(DIST / "resolve"),
                str(DIST / "plan"), str(DIST / "render")]
from release_resolver import resolve  # noqa: E402
from planner import plan  # noqa: E402


JOURNEY_REFS = {
    "first-use": "entrypoint://oc/project",
    "ask": "entrypoint://oc/ask",
    "do": "entrypoint://oc/do",
    "next": "entrypoint://oc/next",
    "worker-claim": "entrypoint://oc/work",
}
TARGETS = ("claude-code", "codex", "hermes")


def main():
    release = ROOT / "distribution" / ".gen" / "profiles"
    manifest = ROOT / ".gen" / "oc-app-capability-manifest.v2.json"
    views = {}
    for target in TARGETS:
        profiles, entrypoints, digest, _, _ = resolve(release, manifest, target)
        compiled = plan(target, profiles, entrypoints, digest)
        by_ref = {item["ref"]: item for item in compiled.disclosure["views"]}
        views[target] = by_ref
        for case, ref in JOURNEY_REFS.items():
            assert ref in by_ref, f"{target}/{case}: missing logical view"
            view = by_ref[ref]
            assert view["kind"] == "entrypoint" and view["contents"]
            assert view["discovery_description"]
            print(f"{target}/{case}: {len(view['operations'])} ops, {len(view['resources'])} resources")
    for case, ref in JOURNEY_REFS.items():
        baseline = {key: views[TARGETS[0]][ref][key] for key in
                    ("kind", "profiles", "contents", "operations", "resources")}
        for target in TARGETS[1:]:
            candidate = {key: views[target][ref][key] for key in baseline}
            assert candidate == baseline, f"{case}: logical view drift on {target}"
    print("golden journey target binding selftest: all green")


if __name__ == "__main__":
    main()
