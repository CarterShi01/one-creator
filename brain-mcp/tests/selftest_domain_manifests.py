#!/usr/bin/env python3
"""Vendor-free gate for OC Domain Manifests."""

import os
import subprocess
import sys


HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "domain", "ops"))

import validate_domains  # noqa: E402


probe_path = os.path.join(REPO, "team", "domain.yaml")
probe_errors = validate_domains._validate_write_authorities(
    validate_domains.Path(probe_path),
    {"name": "probe", "writes": ["team/core/catalog.yaml"]},
    ["team/core/roster.yaml"],
)
if not any("writes outside domain truth" in error for error in probe_errors):
    print("✗ cross-authority mutation write without write_authorities should fail")
    raise SystemExit(1)

probe_errors = validate_domains._validate_write_authorities(
    validate_domains.Path(probe_path),
    {
        "name": "probe",
        "writes": ["team/core/catalog.yaml"],
        "write_authorities": {"team/core/catalog.yaml": "capability-catalog"},
    },
    ["team/core/roster.yaml"],
)
if probe_errors:
    print("✗ canonical capability-catalog write authority should pass:", probe_errors)
    raise SystemExit(1)

probe_errors = validate_domains._validate_mutation_validate_after(
    validate_domains.Path(probe_path),
    {"name": "probe", "validate_after": ["python3 team/materialize/model/validate_roster.py"]},
    {"python3 team/materialize/model/validate_roster.py"},
)
if probe_errors:
    print("✗ mutation validate_after declared in ops.validate should pass:", probe_errors)
    raise SystemExit(1)

probe_errors = validate_domains._validate_mutation_validate_after(
    validate_domains.Path(probe_path),
    {"name": "probe", "validate_after": ["python3 other/check.py"]},
    {"python3 team/materialize/model/validate_roster.py"},
)
if not any("must be declared in ops.validate" in error for error in probe_errors):
    print("✗ mutation validate_after outside ops.validate should fail")
    raise SystemExit(1)

probe_errors = validate_domains._validate_resource_read_surface(
    validate_domains.Path(probe_path),
    {
        "read": [
            {"uriTemplate": "team://surface/{project}", "status": "implemented"},
            {"uriTemplate": "team://planned/{id}", "status": "planned"},
        ],
    },
    {"team://surface/{project}"},
    {"team://surface/{project}"},
)
if probe_errors:
    print("✗ implemented provider/binding read surface should pass:", probe_errors)
    raise SystemExit(1)

probe_errors = validate_domains._validate_resource_read_surface(
    validate_domains.Path(probe_path),
    {"read": [{"uriTemplate": "team://surface/{project}", "status": "implemented"}]},
    {"team://surface/{project}", "team://extra/{id}"},
    {"team://surface/{project}"},
)
if not any("not declared implemented" in error for error in probe_errors):
    print("✗ provider template outside resources.read should fail")
    raise SystemExit(1)

probe_errors = validate_domains._validate_resource_read_surface(
    validate_domains.Path(probe_path),
    {"read": [{"uriTemplate": "team://surface/{project}", "status": "implemented"}]},
    {"team://surface/{project}"},
    set(),
)
if not any("not registered by api binding" in error for error in probe_errors):
    print("✗ provider template missing from api binding should fail")
    raise SystemExit(1)

probe_errors = validate_domains._validate_mutation_entrypoint(
    validate_domains.Path(probe_path),
    {
        "name": "team_upsert",
        "tool": "team_upsert",
        "api_binding": "brain-mcp/app/declare_api.py",
        "status": "implemented",
    },
)
if probe_errors:
    print("✗ declared mutation tool entrypoint should pass:", probe_errors)
    raise SystemExit(1)

probe_errors = validate_domains._validate_mutation_entrypoint(
    validate_domains.Path(probe_path),
    {
        "name": "team_upsert",
        "tool": "capability_upsert",
        "api_binding": "brain-mcp/app/declare_api.py",
        "status": "implemented",
    },
)
if not any("tool must match mutation name" in error for error in probe_errors):
    print("✗ mutation tool alias should fail")
    raise SystemExit(1)

probe_errors = validate_domains._validate_mutation_entrypoint(
    validate_domains.Path(probe_path),
    {
        "name": "team_upsert",
        "tool": "team_upsert",
        # This test needs a binding that does **not** go through reflection --
        #    reflection-based bindings route their write audit through
        #    `reflect.call_write`, which `_reflect_executes_contract` accepts, so
        #    the negative case wouldn't hold. This used to point at
        #    `team_resources_api.py`, but once that module was migrated to
        #    reflection-based registration this negative case started passing for
        #    the wrong reason (a false green). It now uses
        #    `context_resources_api.py` instead: context resources are
        #    deliberately not being migrated in this round and aren't expected to
        #    become reflection-based for the foreseeable future.
        #    **If the next migration touches this module, swap this reference to
        #    another still-unmigrated binding.**
        "api_binding": "brain-mcp/app/context_resources_api.py",
        "status": "implemented",
    },
)
if not any("not executed through mutation_contract" in error for error in probe_errors):
    print("✗ mutation api binding without mutation_contract execution should fail")
    raise SystemExit(1)

probe_errors = validate_domains._validate_disclosure_tools(
    validate_domains.Path(probe_path),
    {
        "domain": "workitem",
        "resources": {"api_bindings": []},
        "mutations": [
            {
                "tool": "workitem_create",
                "status": "implemented",
                "command_exposure": "l3",
                "api_binding": "brain-mcp/domains/work/workitem_api.py",
            },
            {
                "tool": "workitem_cancel",
                "status": "implemented",
                "command_exposure": "hidden",
                "api_binding": "brain-mcp/domains/work/workitem_api.py",
            },
        ],
        "disclosure": {"l3": {"tools": ["workitem_create", "workitem_get"]}},
    },
    {"workitem_create": "workitem", "workitem_cancel": "workitem"},
)
if probe_errors:
    print("✗ disclosure l3 tools aligned with mutation exposure should pass:", probe_errors)
    raise SystemExit(1)

probe_errors = validate_domains._validate_disclosure_tools(
    validate_domains.Path(probe_path),
    {
        "domain": "workitem",
        "resources": {"api_bindings": []},
        "mutations": [
            {
                "tool": "workitem_create",
                "status": "implemented",
                "command_exposure": "l3",
                "api_binding": "brain-mcp/domains/work/workitem_api.py",
            },
        ],
        "disclosure": {"l3": {"tools": ["workitem_get"]}},
    },
    {"workitem_create": "workitem"},
)
if not any("missing from disclosure.l3.tools" in error for error in probe_errors):
    print("✗ command_exposure l3 mutation missing from disclosure should fail")
    raise SystemExit(1)

probe_errors = validate_domains._validate_disclosure_tools(
    validate_domains.Path(probe_path),
    {
        "domain": "workitem",
        "resources": {"api_bindings": []},
        "mutations": [
            {
                "tool": "workitem_cancel",
                "status": "implemented",
                "command_exposure": "hidden",
                "api_binding": "brain-mcp/domains/work/workitem_api.py",
            },
        ],
        "disclosure": {"l3": {"tools": ["workitem_cancel"]}},
    },
    {"workitem_cancel": "workitem"},
)
if not any("command_exposure=hidden" in error for error in probe_errors):
    print("✗ hidden mutation listed in disclosure should fail")
    raise SystemExit(1)

probe_errors = validate_domains._validate_disclosure_tools(
    validate_domains.Path(probe_path),
    {
        "domain": "workitem",
        "resources": {"api_bindings": []},
        "mutations": [],
        "disclosure": {"l3": {"tools": ["workitem_typo"]}},
    },
    {},
)
if not any("not exposed by domain api bindings" in error for error in probe_errors):
    print("✗ disclosure non-mutation tool missing from api binding should fail")
    raise SystemExit(1)

probe_errors = validate_domains._validate_manager(
    validate_domains.Path(probe_path),
    {"status": "implemented", "profile": "project-manager", "skills": ["project-governance"]},
    {"project-manager"},
    {"project-governance"},
    {"project-manager": {"project-governance"}},
)
if probe_errors:
    print("✗ manager skill resolved by profile should pass:", probe_errors)
    raise SystemExit(1)

probe_errors = validate_domains._validate_manager(
    validate_domains.Path(probe_path),
    {"status": "implemented", "profile": "project-manager", "skills": ["project-governance"]},
    {"project-manager"},
    {"project-governance"},
    {"project-manager": set()},
)
if not any("not bound to profile" in error for error in probe_errors):
    print("✗ manager skill missing from resolved profile should fail")
    raise SystemExit(1)

errors = validate_domains.validate()
if errors:
    for error in errors:
        print("✗", error)
    raise SystemExit(1)

print("✓ domain manifests valid")

catalog = subprocess.run(
    [sys.executable, os.path.join(REPO, "domain", "ops",
                                  "gen-domain-capabilities.py"), "--check"],
    cwd=REPO, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
)
print(catalog.stdout.strip())
if catalog.returncode:
    raise SystemExit(catalog.returncode)


def _gate(label, *argv):
    """Run a gate that lives under `domain/ops/` (the test runner only scans `brain-mcp/tests/` and would never discover it there)."""
    done = subprocess.run([sys.executable, *argv], cwd=REPO, text=True,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    print(done.stdout.strip())
    if done.returncode:
        print("✗ %s" % label)
        raise SystemExit(done.returncode)


# -- Already-migrated citizens: the manifest is a derived artifact, and the
# catalog gate above can't see it drift --
#
# Root cause: `gen-domain-capabilities.py --check` takes `<citizen>/domain.yaml`
# as its input. If `goal/manager.py` changes without re-running the generator,
# `goal/domain.yaml` stays stale but remains **internally consistent** with the
# catalog -- so the gate above stays green and the drift sails through. The
# only way to catch it is to reflect directly against the class.
#
# When migrating a second citizen, add a line here (don't fork this into a
# second list -- once there are three or more, consider iterating the
# registry instead).
_gate("goal manifest 与 GoalManager 漂了",
      os.path.join(REPO, "domain", "ops", "gen-citizen-manifest.py"), "goal", "--check")
_gate("project-intent manifest 与 ProjectIntentManager 漂了",
      os.path.join(REPO, "domain", "ops", "gen-citizen-manifest.py"),
      "project-intent", "--check")

# -- domain/ meta-schema kernel selftest --
#
# It lives under `domain/ops/` (a domain governance tool, not a brain-mcp
# test), and the test runner only does `ls brain-mcp/tests/selftest_*.py` --
# without being pulled in from here, it never runs in any CI.
_gate("domain 内核自检失败",
      os.path.join(REPO, "domain", "ops", "selftest_domain_kernel.py"))
