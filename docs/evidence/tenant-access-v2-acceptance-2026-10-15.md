---
doc: evidence
title: "Tenant Access v2 Acceptance Evidence"
status: passed
date: "2026-10-15"
decision: ../adr/0143-tenant-access-v2-separates-authentication-authorization-and-resource-scope.md
plan: ../briefs/tenant-access-v2-implementation-plan.md
runbook: ../runbooks/tenant-access-v2-cutover.md
---

# Tenant Access v2 Acceptance Evidence

## Release envelope

The release supports many Accounts inside one server-selected Tenant. Personal
resources are principal-isolated; Project resources require explicit Project
membership; Tenant operations require live role and capability decisions.
Authorization is Tenant-keyed and rejects cross-Tenant requests, but co-locating
two Tenants' legacy business rows in one runtime remains deliberately disabled
until every Owner schema has a Tenant composite key.

## Delivered boundaries

- exactly one new top-level owner module: `oc_app/modules/authorization`;
- Account-issued sessions contain AuthN facts only; roles, capabilities and
  Projects are resolved live on every request;
- Project `members` is read-only migration evidence and the runtime projection
  comes from Authorization Membership;
- personal Desk, Assistant sessions, Schedule, Message and Notification paths
  are bound to the exact principal;
- Goal, Intent, Work, Memory, Notebook, Information, Team, Audit, Hands,
  Workspace and Automation receive scoped actors or explicit service delegation;
- Assistant streams re-authorize while iterating and Panel revalidates each
  request; browser query caches clear on identity/access revision changes;
- backup schema 2 seals Authorization scope metadata and verifies it before
  restore;
- Cockpit keeps its existing navigation and adds authorization management only
  inside System.

## Migration and recovery

The cutover CLI produces a deterministic reviewed digest, accepts multiple
active owners, handles an installation with zero Projects, blocks inactive
Project owners, applies Account and Project receipts idempotently, and exposes
authority status. The runbook requires freeze, backup, dry-run, exact digest,
verification and whole-backup rollback before new authority writes are accepted.

## Verification status

Repository acceptance passed on 2026-10-15:

- complete OC App `check_*.py` matrix: **118/118 passed**, executed in isolated
  processes with the repository Contexture build sources and a 60-second cold
  startup allowance;
- Authorization-focused domain, SQL repository, lifecycle composition,
  Account/Project import, cutover CLI, cross-principal/cross-Tenant decision,
  scoped Project matrix, backup scope and HTTP error/JSON transport checks all
  passed inside that matrix;
- target architecture: **30 migrated modules, 8 allowed dependency edges,
  0 ledger-owned legacy paths**;
- contract ledger: **368 Tools, 149 human REST routes, 21 facts, 19 module
  edges**;
- owner-module contracts: **34/34 passed**; domain layout: **20 owner modules ×
  4 layers**; vertical ownership, agent dependency, repository hygiene, final
  architecture readiness and comment hygiene passed;
- Panel TypeScript build and **29/29 tests** passed; generated MCP Role Map is
  current; Web Next TypeScript/Vite production build and **18 Handbook pages**
  passed;
- SQL/storage custody, transaction, relational, backup/restore and provider
  adapter suites passed (`Storage custody selftests: all green`);
- Python compilation, `git diff --check`, and ADR validation passed; all **121
  ADRs** are valid. The validator reports two pre-existing non-blocking TODO
  suggestions in archived research documents unrelated to this change.

## Deployment boundary

This evidence closes repository implementation and release-candidate acceptance.
It does not claim that an arbitrary production database was mutated: production
cutover requires the operator to select the exact database and Tenant, freeze
writes, create and restore-test a backup, approve the generated digest, run
`apply`, and execute the Browser/Hand smoke described in the linked runbook.
No live third-party Provider credentials or production target were supplied in
this workspace, so external live smoke was not attempted; offline provider and
worker boundaries are covered by the passing contract suites. These are
deployment actions and environment evidence, not runtime authorization
fallbacks or unfinished repository code.
