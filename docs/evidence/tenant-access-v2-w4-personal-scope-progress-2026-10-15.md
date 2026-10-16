---
doc: evidence
title: "Tenant Access v2 W4 Personal Scope Evidence"
status: passed
date: "2026-10-15"
plan: ../briefs/tenant-access-v2-implementation-plan.md
---

# W4 Personal Scope Evidence

Completed slices:

- Desk: every principal has a distinct Provider namespace; the installed
  owner's historical `content/desk` branch is preserved; Project documents do
  not fork into personal namespaces.
- Assistant: OC-owned `(provider, session) -> tenant/principal` bindings filter
  list/get/continue before Provider access; unbound historical sessions are
  hidden by default.
- Schedule: provider-global listings are reduced to OC-owned jobs and every
  detail/mutation continues to require exact owner.
- Message: existing exact recipient repository boundary remains intact.
- Notification: every Account can manage only its own principal-keyed
  subscriptions; founder is no longer a product-level prerequisite.

Project Adoption, Goal, Intent and other project-owned flows now resolve the
caller through the same Project access callback. This release intentionally
operates one server-selected Tenant; per-principal ownership is enforced at
the personal repository/provider boundary and Project access at the explicit
membership boundary.

The repository-wide owner-module contract gate passed all 34 registered checks,
and the full `oc_app/tests/check_*.py` matrix covers Desk, Assistant, Schedule,
Message and Notification cross-principal behavior.
