#!/usr/bin/env python3
"""Mutation contract lookup is the preflight source for write tools."""

import os
import sys
import tempfile


HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import _paths  # noqa: F401,E402

import mutation_contract as MUTATION  # noqa: E402


def check(name, cond, detail=""):
    print(("✅" if cond else "❌") + " " + name + (("  — " + str(detail)) if detail else ""))
    return bool(cond)


ok = []
project = MUTATION.require("project_upsert")
ok.append(check("project_upsert contract carries writes/approval",
                "storage://oc.object-db#project" in project.get("writes", [])
                and project.get("approval") == "explicit-human-confirmation", project))

ledger = MUTATION.require("workitem_ledger")
ok.append(check("workitem_ledger is declared as a mutation",
                ledger.get("kind") == "append-audit"
                and "storage://work.runtime-db#workitem" in ledger.get("writes", []), ledger))
desk = MUTATION.require("desk_write")
ok.append(check("desk_write is principal-authenticated and writes only Desk",
                desk.get("approval") == "authenticated-principal"
                and desk.get("writes") == ["storage://desk.files"], desk))
ok.append(check("known approval policies are closed",
                {project.get("approval"), ledger.get("approval"), desk.get("approval")}
                <= MUTATION.APPROVAL_POLICIES,
                MUTATION.APPROVAL_POLICIES))

try:
    MUTATION.require("not_declared_write")
except MUTATION.MutationContractError:
    ok.append(check("unknown mutation fails closed", True))
else:
    ok.append(check("unknown mutation fails closed", False))

bad_catalog = {"domains": [{
    "domain": "x",
    "mutations": [{
        "name": "x_write",
        "kind": "upsert",
        "writes": ["x/core"],
        "approval": "invented-policy",
        "implemented_by": "x.py",
        "validate_after": ["x-check"],
        "status": "implemented",
    }],
}], "indexes": {"mutations_by_name": {"x_write": {"domain": "x"}}}}
try:
    MUTATION.require("x_write", bad_catalog)
except MUTATION.MutationContractError:
    ok.append(check("unknown approval policy fails closed", True))
else:
    ok.append(check("unknown approval policy fails closed", False))

tmp = tempfile.mkdtemp(prefix="oc-mutation-audit-")
saved = os.environ.get("OC_MUTATION_AUDIT_LOG")
os.environ["OC_MUTATION_AUDIT_LOG"] = os.path.join(tmp, "mutations.jsonl")
try:
    secret = "DO-NOT-LOG-THIS"

    def success(value):
        return {"ok": True, "value": value}

    def soft_fail(value):
        return {"ok": False, "error": {"code": value}}

    def boom(value):
        raise RuntimeError(value)

    out = MUTATION.execute("project_upsert", success, secret)
    ok.append(check("execute returns underlying success result", out.get("value") == secret, out))
    # This covers runtime Gateway approval context, not domain-mutation draft confirmation; native
    # run/approval refs must still be carriable by audit.
    with MUTATION.approval_context(approval_ref="run_1/ap_1", approval_choice="once",
                                   approval_source="agent-run"):
        out = MUTATION.execute("project_upsert", soft_fail, secret)
    ok.append(check("execute preserves ok:false result", out.get("ok") is False, out))
    try:
        MUTATION.execute("project_upsert", boom, secret)
    except RuntimeError:
        ok.append(check("execute re-raises underlying exception", True))
    else:
        ok.append(check("execute re-raises underlying exception", False))

    rows = MUTATION.read()
    ok.append(check("mutation audit records success/soft-fail/exception",
                    [r["ok"] for r in rows] == [True, False, False], rows))
    ok.append(check("mutation audit carries manifest approval/domain",
                    all(r.get("domain") == "project"
                        and r.get("approval") == "explicit-human-confirmation"
                        for r in rows), rows))
    ok.append(check("mutation audit can carry concrete approval context",
                    rows[1].get("approval_ref") == "run_1/ap_1"
                    and rows[1].get("approval_choice") == "once"
                    and rows[1].get("approval_source") == "agent-run"
                    and "approval_ref" not in rows[2]
                    and MUTATION.current_approval() == {}, rows))
    ok.append(check("mutation audit does not record arguments",
                    secret not in open(os.environ["OC_MUTATION_AUDIT_LOG"],
                                       encoding="utf-8").read(), rows))
    ok.append(check("mutation audit field set is closed",
                    all(set(r) <= {"ts", "mutation", "domain", "kind", "approval",
                                   "approval_ref", "approval_choice", "approval_source",
                                   "principal", "hand", "ok", "ms", "error"}
                        for r in rows), [sorted(r) for r in rows]))
finally:
    if saved is None:
        os.environ.pop("OC_MUTATION_AUDIT_LOG", None)
    else:
        os.environ["OC_MUTATION_AUDIT_LOG"] = saved

raise SystemExit(0 if all(ok) else 1)
