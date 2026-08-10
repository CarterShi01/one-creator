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
        # ⚠️ 这里要的是一个**不走反射**的 binding —— 反射式 binding 的写审计集中在
        #    `reflect.call_write`,`_reflect_executes_contract` 认它,负例就不成立。
        #    原来写的是 `team_resources_api.py`,B4 G5 把它改成反射注册之后这条就假绿了
        #    (2026-08-10 修)。改用 `context_resources_api.py`:ADR 0105 已裁定
        #    context 本轮不迁,它在可见的将来都不会变成反射式。
        #    **下一个迁移的人若动了它,请一并把这里换成另一个未迁的 binding。**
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
    """跑一个住在 `domain/ops/` 下的闸(runner 只扫 `brain-mcp/tests/`,扫不到那边)。"""
    done = subprocess.run([sys.executable, *argv], cwd=REPO, text=True,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    print(done.stdout.strip())
    if done.returncode:
        print("✗ %s" % label)
        raise SystemExit(done.returncode)


# ── 已迁公民:manifest 是**派生物**,catalog 那道闸看不见它漂 ────────────────
#
# 根因:`gen-domain-capabilities.py --check` 拿 `<citizen>/domain.yaml` 当输入。
# 改了 `goal/manager.py` 却没跑生成器时,`goal/domain.yaml` 保持陈旧、与 catalog
# **仍然自洽** → 上面那道闸绿灯,漂移照过。必须直接对着类反射一次才抓得到。
#
# 迁第二个公民时在这里加一行(别抄成第二份清单 —— 等三个以上再考虑遍历 registry)。
_gate("goal manifest 与 GoalManager 漂了",
      os.path.join(REPO, "domain", "ops", "gen-citizen-manifest.py"), "goal", "--check")
_gate("project-intent manifest 与 ProjectIntentManager 漂了",
      os.path.join(REPO, "domain", "ops", "gen-citizen-manifest.py"),
      "project-intent", "--check")

# ── domain/ 元规范内核自检 ───────────────────────────────────────────────────
#
# 它住 `domain/ops/`(是 domain 的治理工具,不是 brain-mcp 的测试),而 runner 只
# `ls brain-mcp/tests/selftest_*.py` —— 不从这里带一把,它在任何 CI 上都不跑。
_gate("domain 内核自检失败",
      os.path.join(REPO, "domain", "ops", "selftest_domain_kernel.py"))
