#!/usr/bin/env python3
"""Reject stale pre-restructure entrypoint paths in current operational surfaces."""
from __future__ import annotations

import re
from pathlib import Path


BRAIN = Path(__file__).resolve().parents[1]
REPO = BRAIN.parent
SELF = Path(__file__).resolve()

TEXT_GLOBS = (
    ".github/workflows/*.yml",
    ".github/workflows/*.yaml",
    "docker-compose.yml",
    "infra/core/*.yaml",
    "infra/README.md",
    "infra/infra-ops/*.py",
    "docs/handbook/**/*.md",
    "brain-mcp/server.py",
    "brain-mcp/app/**/*.py",
    "brain-mcp/domains/**/*.py",
    "brain-mcp/kernel/**/*.py",
    "brain-mcp/offline/**/*.py",
    "brain-mcp/tests/selftest_*.py",
    "distribution/**/*.md",
    "distribution/**/*.py",
    "distribution/**/*.sh",
    "team/core/**/*.md",
    "team/core/**/*.yaml",
    "team/materialize/**/*.md",
    "team/materialize/**/*.py",
    "team/materialize/**/*.sh",
    "team/materialize/**/*.yaml",
    "team/team-ops/**/*.md",
    "team/team-ops/**/*.py",
    "team/team-ops/**/*.sh",
    "cockpit/DEPLOY.md",
    "cockpit/contract/**/*.ts",
    "cockpit/gateway/**/*.md",
    "cockpit/gateway/**/*.ts",
    "cockpit/panel/README.md",
    "cockpit/panel/src/**/*.ts",
    "cockpit/web/e2e/**/*.ts",
    "cockpit/web/src/**/*.ts",
)
PRODUCTION_ENV_GLOBS = (
    ".github/workflows/*.yml",
    ".github/workflows/*.yaml",
    "docker-compose.yml",
    "cockpit/docker-compose.yml",
    "cockpit/DEPLOY.md",
    "cockpit/panel/README.md",
    "infra/**/*.yaml",
    "infra/**/*.yml",
    "infra/**/*.md",
)

# These directories were only kept as ignored __pycache__ shells after the 2026-08
# brain-mcp restructure. Current docs, CI triggers, doctor commands, source refs,
# and sys.path injections must point at app/, domains/, kernel/, usecases/, or
# offline/ instead.
FORBIDDEN_TEXT = (
    "brain-mcp/gate/",
    "brain-mcp/projection/",
    "brain-mcp/native/",
    "brain-mcp/intent/",
    "brain-mcp/serve/",
    "brain-mcp/registry/",
    "gate/persona.py",
    "gate/admission.py",
    "gate/egress.py",
    "gate/audit.py",
    "projection/snapshot.py",
    "projection/semantic",
    "intent/control",
    "intent/serve",
    "serve/cockpit_routes.py",
    "serve/admission_routes.py",
    "team/core/resources.yaml",
    "team/materialize/client/oc",
    "team/materialize/serve/build_bundle.py",
    "team/materialize/serve/bundle_server.py",
    "team/materialize/tests/selftest_bundle.py",
)
FORBIDDEN_CODE = re.compile(
    r"""(?:os\.path\.join|Path)\([^\n]*(["'])(gate|native|projection|serve|registry)\1"""
)

ALLOW = {
    Path("brain-mcp/_paths.py"),  # explicitly documents the pre-restructure hardcoded list
    Path("brain-mcp/tests/selftest_restructured_paths.py"),
    Path("team/materialize/model/roster_resolver.py"),  # legacy fallback path for old checkouts
    Path("team/materialize/install/install-team.sh"),  # legacy fallback path for old checkouts
    Path("team/team-ops/mcp/server.py"),  # legacy fallback path for old checkouts
    Path("team/team-ops/selftest_lifecycle.sh"),  # legacy fallback path for old checkouts
}


def iter_files():
    seen = set()
    for glob in TEXT_GLOBS:
        for path in REPO.glob(glob):
            if not path.is_file():
                continue
            rel = path.relative_to(REPO)
            if rel in ALLOW or path.resolve() == SELF:
                continue
            if any(part in {"node_modules", "dist", "__pycache__"} for part in rel.parts):
                continue
            if path in seen:
                continue
            seen.add(path)
            yield path


def main():
    failures = []
    for path in iter_files():
        rel = path.relative_to(REPO).as_posix()
        text = path.read_text(encoding="utf-8", errors="replace")
        for lineno, line in enumerate(text.splitlines(), 1):
            hit = next((token for token in FORBIDDEN_TEXT if token in line), None)
            code_hit = rel.startswith("brain-mcp/") and FORBIDDEN_CODE.search(line)
            if hit or code_hit:
                failures.append(f"{rel}:{lineno}: {line.strip()}")
    for glob in PRODUCTION_ENV_GLOBS:
        for path in REPO.glob(glob):
            if not path.is_file():
                continue
            rel = path.relative_to(REPO)
            text = path.read_text(encoding="utf-8", errors="replace")
            for lineno, line in enumerate(text.splitlines(), 1):
                if "OC_PROJECT_CORE" in line:
                    failures.append(f"{rel}:{lineno}: production surface must not set OC_PROJECT_CORE")
    if failures:
        print("FAIL stale restructured paths remain:")
        for item in failures[:80]:
            print("  " + item)
        if len(failures) > 80:
            print(f"  ... {len(failures) - 80} more")
        return 1
    print("PASS restructured path references checked")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
