---
doc: evidence
title: "Tenant Access v2 W2-W3 Account AccessContext and Project Membership Evidence"
status: passed
date: "2026-10-15"
decision: ../adr/0143-tenant-access-v2-separates-authentication-authorization-and-resource-scope.md
plan: ../briefs/tenant-access-v2-implementation-plan.md
---

# W2-W3 Evidence

## W2 Account and live AccessContext

- deterministic Account public-projection import with plan digest, explicit
  approval, atomic apply, target verification, and idempotent replay;
- `AccountPrincipalDirectory` uses Account public API and never joins private
  Account tables;
- `LiveAccessResolver` combines live Account epoch with a server-selected
  Tenant and live Authorization state;
- founder, projects, permissions, and revision claims are ignored as authority;
- inactive Account, stale epoch, and unavailable Authorization fail closed;
- cross-owner invite/activate/suspend/capability journeys live in platform
  composition, not Account or Authorization;
- temporary Account permission writes are explicitly reported as a shadow and
  do not determine effective access.

## W3 Project membership

- shared-team migration gives every existing active Account an explicit
  membership in every Project, with owner/editor roles and unresolved legacy
  member reporting;
- new Accounts receive no Project membership by default;
- Project list/get/update and context use live Project scope decisions;
- Project member DTOs and member administration read/write Authorization;
- Project create binding completion provisions Project scope plus creator-owner
  membership before the Project becomes usable;
- Project viewer and removed-member negative paths are covered;
- device Project hints are routing metadata only and no longer signed by
  Account as authority.

Passed focused contracts:

```text
check_authorization_account_import
check_live_access_context
check_application_access_composition
check_tenant_access_administration
check_authorization_project_import
check_project_access_matrix
check_project_domain
check_project_repository
check_authorization_architecture
```

`authorization_enforced` remains an explicit composition cutover switch until
W9. When enabled it is fail closed; there is no runtime fallback to legacy
claims. Keeping the switch off preserves pre-cutover recovery and migration
operations without creating a second active authority.
