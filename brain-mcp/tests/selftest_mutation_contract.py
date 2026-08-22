#!/usr/bin/env python3
"""Mutation contract lookup is the preflight source for write tools."""

import os
import sys
import tempfile
import threading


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
                and "storage://oc.object-db#workitem" in ledger.get("writes", []), ledger))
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
                                   "approval_binding",
                                   "principal", "hand", "ok", "ms", "error"}
                        for r in rows), [sorted(r) for r in rows]))
finally:
    if saved is None:
        os.environ.pop("OC_MUTATION_AUDIT_LOG", None)
    else:
        os.environ["OC_MUTATION_AUDIT_LOG"] = saved

# A digest-bound confirmation is a real write gate, not an audit decoration.
import records_tools as RECORDS  # noqa: E402
import principal_ctx as PRINCIPAL  # noqa: E402
MUTATION.bind_explicit_approval_consumer(RECORDS.consume_approval_binding)
approval_tmp = tempfile.mkdtemp(prefix="oc-approval-binding-")
old_records = os.environ.get("OC_RECORDS_DB")
old_binding_audit = os.environ.get("OC_MUTATION_AUDIT_LOG")
os.environ["OC_RECORDS_DB"] = os.path.join(approval_tmp, "records.db")
os.environ["OC_MUTATION_AUDIT_LOG"] = os.path.join(approval_tmp, "mutations.jsonl")
command = {"slug": "approved-project", "title": "Approved"}
targets = ["project://approved-project"]
owner_token = PRINCIPAL.set_current("alice")
try:
    grant = RECORDS.approval_binding_prepare("project_upsert", command, targets,
                                             "command:/project")
    retry = RECORDS.approval_binding_prepare("project_upsert", command, targets,
                                             "command:/project")
    ok.append(check("unconsumed prepare retry reuses its live binding",
                    retry["approval_binding"] == grant["approval_binding"]
                    and retry.get("deduped") is True, retry))
    # Both requests enter before either can observe a live grant.  The prepare
    # transaction must serialize lookup + receipt + binding, yielding one live
    # one-use grant rather than two independently consumable confirmations.
    concurrent_command = {"slug": "approved-project", "title": "Concurrent approval"}
    barrier, concurrent_results, concurrent_errors = threading.Barrier(2), [], []

    def prepare_concurrently():
        token = PRINCIPAL.set_current("alice")
        try:
            barrier.wait()
            concurrent_results.append(RECORDS.approval_binding_prepare(
                "project_upsert", concurrent_command, targets, "command:/project"))
        except Exception as error:  # noqa: BLE001 -- asserted below, not silently lost in a thread
            concurrent_errors.append(error)
        finally:
            PRINCIPAL.reset(token)

    threads = [threading.Thread(target=prepare_concurrently) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    ok.append(check("concurrent first prepare produces one live binding",
                    not concurrent_errors and len(concurrent_results) == 2
                    and len({row["approval_binding"] for row in concurrent_results}) == 1
                    and sorted(bool(row["deduped"]) for row in concurrent_results) == [False, True],
                    {"results": concurrent_results, "errors": [repr(error) for error in concurrent_errors]}))
    other_token = PRINCIPAL.set_current("bruce")
    try:
        with MUTATION.approval_context(approval_binding=grant["approval_binding"]):
            MUTATION.consume_explicit_approval("project_upsert", command, targets)
    except MUTATION.MutationContractError:
        ok.append(check("another principal cannot consume an owner's binding", True))
    else:
        ok.append(check("another principal cannot consume an owner's binding", False))
    finally:
        PRINCIPAL.reset(other_token)
    with MUTATION.approval_context(approval_binding=grant["approval_binding"]):
        evidence = MUTATION.consume_explicit_approval("project_upsert", command, targets)
    ok.append(check("digest-bound approval consumes before explicit mutation",
                    evidence["binding_id"] == grant["approval_binding"], evidence))
    # Consuming is only the gate; the following write must retain the opaque
    # binding identifier in its audit evidence.  The command itself remains
    # absent from the audit log, so the receipt is traceable without becoming
    # a second copy of mutation content.
    audited = RECORDS.approval_binding_prepare("project_upsert", command, targets,
                                               "command:/project")
    ok.append(check("consumed command can receive a fresh one-use binding",
                    audited["approval_binding"] != grant["approval_binding"], audited))
    with MUTATION.approval_context(approval_binding=audited["approval_binding"]):
        MUTATION.consume_explicit_approval("project_upsert", command, targets)
        MUTATION.execute("project_upsert", success, secret)
    audit_rows = MUTATION.read()
    ok.append(check("bound write audit retains only opaque binding evidence",
                    audit_rows[-1].get("approval_binding") == audited["approval_binding"]
                    and secret not in open(os.environ["OC_MUTATION_AUDIT_LOG"], encoding="utf-8").read(),
                    audit_rows[-1]))
    try:
        MUTATION.consume_explicit_approval("project_upsert", command, targets)
    except MUTATION.MutationContractError:
        ok.append(check("missing approval binding fails closed", True))
    else:
        ok.append(check("missing approval binding fails closed", False))
    wrong = RECORDS.approval_binding_prepare("project_upsert", command, targets,
                                             "command:/project")
    try:
        with MUTATION.approval_context(approval_binding=wrong["approval_binding"]):
            MUTATION.consume_explicit_approval("project_upsert",
                                               {"slug": "approved-project", "title": "Changed"}, targets)
    except MUTATION.MutationContractError:
        ok.append(check("different command digest is rejected", True))
    else:
        ok.append(check("different command digest is rejected", False))
finally:
    PRINCIPAL.reset(owner_token)
    if old_records is None:
        os.environ.pop("OC_RECORDS_DB", None)
    else:
        os.environ["OC_RECORDS_DB"] = old_records
    if old_binding_audit is None:
        os.environ.pop("OC_MUTATION_AUDIT_LOG", None)
    else:
        os.environ["OC_MUTATION_AUDIT_LOG"] = old_binding_audit

raise SystemExit(0 if all(ok) else 1)
