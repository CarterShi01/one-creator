#!/usr/bin/env python3
"""Vendor-free gate for OC Domain Manifests."""

import os
import subprocess
import sys


HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "context", "context-ops"))

import validate_domains  # noqa: E402


errors = validate_domains.validate()
if errors:
    for error in errors:
        print("✗", error)
    raise SystemExit(1)

print("✓ domain manifests valid")

catalog = subprocess.run(
    [sys.executable, os.path.join(REPO, "context", "context-ops",
                                  "gen-domain-capabilities.py"), "--check"],
    cwd=REPO, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
)
print(catalog.stdout.strip())
if catalog.returncode:
    raise SystemExit(catalog.returncode)
