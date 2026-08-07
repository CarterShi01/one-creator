#!/usr/bin/env python3
"""Mutation contract lookup is the preflight source for write tools."""

import os
import sys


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
                "project/core" in project.get("writes", [])
                and project.get("approval") == "explicit-human-confirmation", project))

ledger = MUTATION.require("workitem_ledger")
ok.append(check("workitem_ledger is declared as a mutation",
                ledger.get("kind") == "append-audit"
                and "$HERMES_HOME/oc.db:workitem" in ledger.get("writes", []), ledger))

try:
    MUTATION.require("not_declared_write")
except MUTATION.MutationContractError:
    ok.append(check("unknown mutation fails closed", True))
else:
    ok.append(check("unknown mutation fails closed", False))

raise SystemExit(0 if all(ok) else 1)
