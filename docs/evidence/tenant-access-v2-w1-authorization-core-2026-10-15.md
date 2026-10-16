---
doc: evidence
title: "Tenant Access v2 W1 Authorization Core Evidence"
status: passed
date: "2026-10-15"
decision: ../adr/0143-tenant-access-v2-separates-authentication-authorization-and-resource-scope.md
plan: ../briefs/tenant-access-v2-implementation-plan.md
---

# W1 Authorization Core Evidence

Implemented the single new owner module `oc_app/modules/authorization` with:

- immutable Tenant, ResourceScope, Membership, CapabilityAssignment, AccessContext,
  AccessRequest, AccessDecision, and ScopeConstraint models;
- closed role/action and versioned capability catalogs;
- pure default-deny policy evaluation;
- Account-facing `PrincipalDirectory` port without private Account table access;
- normalized SQLite authority, explicit activation, foreign keys, indexes,
  optimistic revisions, atomic provisioning, and access-revision invalidation;
- public API protocol and application orchestration.

Validation commands passed with the repository virtual environment and prepared
Contexture source on `PYTHONPATH`:

```text
python -m oc_app.tests.check_authorization_domain
python -m oc_app.tests.check_authorization_repository
python -m oc_app.tests.check_authorization_application
python -m oc_app.tests.check_authorization_architecture
python tools/verification/check_domain_layout.py
git diff --check
```

Repository coverage includes inactive-authority failure, repeat activation,
authority digest conflict, tenant/scope foreign keys, stale CAS rejection, a
two-writer membership race, access-revision bumps, repeat migration check, and
fresh database schema verification.

W1 does not change Account, Project, or other owner-module runtime behavior.
