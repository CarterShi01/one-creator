#!/usr/bin/env python3
"""Compatibility filename for the DomainSurface v2 release gate.

Managed Domains declare metadata on their Manager. Only the three not-yet-managed
read domains keep a small source ``domain.yaml``; generated Manager manifests and
the v1 capability catalog must never return.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from domain.compiler.catalog import compile_catalog  # noqa: E402
from domain.compiler.serialize import pretty_json  # noqa: E402


def run(label, *command):
    done = subprocess.run(command, cwd=REPO, text=True, capture_output=True)
    print(done.stdout.strip())
    if done.returncode:
        print(done.stderr.strip())
        raise AssertionError(label)


def main():
    expected = pretty_json(compile_catalog(REPO).to_dict())
    actual = (REPO / ".gen" / "domain-surfaces.v2.json").read_text(encoding="utf-8")
    assert actual == expected, "DomainSurface release drift"
    document = json.loads(actual)
    assert document["schema"] == "oc.domain-surface-catalog/2"
    assert len(document["domains"]) == 11

    yaml_domains = {path.parent.name for path in REPO.glob("*/domain.yaml")}
    yaml_domains |= {path.parent.name for path in (REPO / "oc_app" / "domains").glob("*/domain.yaml")}
    assert yaml_domains == {"desk", "memory", "notebook", "goal", "project", "project_intent", "workitem"}, yaml_domains
    assert not (REPO / ".gen" / "domain-capabilities.v1.json").exists()

    run("DomainSurface contract", sys.executable,
        str(REPO / "domain" / "tests" / "selftest_surface_v2.py"))
    run("Domain kernel", sys.executable,
        str(REPO / "domain" / "ops" / "selftest_domain_kernel.py"))
    print("✓ DomainSurface v2 release valid; generated Manager manifests retired")


if __name__ == "__main__":
    main()
