"""Normalized SQLite authority for tenant membership and scoped access."""

from __future__ import annotations

from datetime import datetime, timezone
import json

from storage.migrations import Migration
from storage.relational import SQLiteRepository, SqlStorageError

from ..domain.errors import AuthorizationConflict, AuthorizationNotFound
from ..domain.model import CapabilityAssignment, ResourceScope, ScopeMembership, Tenant


SQL = """
CREATE TABLE oc_authorization_authority (
 id INTEGER PRIMARY KEY CHECK(id=1),
 state TEXT NOT NULL CHECK(state IN ('verified','active')),
 source_digest TEXT NOT NULL CHECK(length(source_digest)>0),
 format_version INTEGER NOT NULL CHECK(format_version=1),
 activated_at TEXT
);
CREATE TABLE oc_tenant (
 tenant_id TEXT PRIMARY KEY,
 status TEXT NOT NULL CHECK(status IN ('active','suspended')),
 revision INTEGER NOT NULL CHECK(revision>=1),
 created_at TEXT NOT NULL,
 updated_at TEXT NOT NULL
);
CREATE TABLE oc_resource_scope (
 tenant_id TEXT NOT NULL,
 scope_kind TEXT NOT NULL CHECK(scope_kind IN ('tenant','principal','project')),
 scope_ref TEXT NOT NULL,
 status TEXT NOT NULL CHECK(status IN ('active','archived')),
 revision INTEGER NOT NULL CHECK(revision>=1),
 created_at TEXT NOT NULL,
 updated_at TEXT NOT NULL,
 CHECK(
   (scope_kind='tenant' AND scope_ref='tenant://' || tenant_id) OR
   (scope_kind='principal' AND scope_ref GLOB 'principal://?*') OR
   (scope_kind='project' AND scope_ref GLOB 'project://?*')
 ),
 PRIMARY KEY(tenant_id,scope_ref),
 UNIQUE(tenant_id,scope_kind,scope_ref),
 FOREIGN KEY(tenant_id) REFERENCES oc_tenant(tenant_id)
);
CREATE TABLE oc_scope_membership (
 membership_id TEXT PRIMARY KEY,
 tenant_id TEXT NOT NULL,
 scope_kind TEXT NOT NULL CHECK(scope_kind IN ('tenant','principal','project')),
 scope_ref TEXT NOT NULL,
 principal_id TEXT NOT NULL,
 role TEXT NOT NULL,
 status TEXT NOT NULL CHECK(status IN ('pending','active','suspended','removed')),
 revision INTEGER NOT NULL CHECK(revision>=1),
 created_at TEXT NOT NULL,
 updated_at TEXT NOT NULL,
 CHECK(
   (scope_kind='tenant' AND role IN ('owner','admin','member','auditor')) OR
   (scope_kind='principal' AND role='owner') OR
   (scope_kind='project' AND role IN ('owner','editor','contributor','viewer'))
 ),
 UNIQUE(tenant_id,scope_ref,principal_id),
 FOREIGN KEY(tenant_id,scope_kind,scope_ref)
   REFERENCES oc_resource_scope(tenant_id,scope_kind,scope_ref)
);
CREATE INDEX oc_scope_membership_principal
 ON oc_scope_membership(tenant_id,principal_id,status,scope_kind,scope_ref);
CREATE TABLE oc_capability_assignment (
 tenant_id TEXT NOT NULL,
 principal_id TEXT NOT NULL,
 profile_id TEXT NOT NULL,
 overrides TEXT NOT NULL CHECK(json_valid(overrides) AND json_type(overrides)='object'),
 revision INTEGER NOT NULL CHECK(revision>=1),
 created_at TEXT NOT NULL,
 updated_at TEXT NOT NULL,
 PRIMARY KEY(tenant_id,principal_id),
 FOREIGN KEY(tenant_id) REFERENCES oc_tenant(tenant_id)
);
CREATE TABLE oc_access_revision (
 tenant_id TEXT PRIMARY KEY,
 revision INTEGER NOT NULL CHECK(revision>=1),
 updated_at TEXT NOT NULL,
 FOREIGN KEY(tenant_id) REFERENCES oc_tenant(tenant_id)
);
CREATE TABLE oc_authorization_import (
 import_id TEXT PRIMARY KEY,
 source_digest TEXT NOT NULL,
 counts TEXT NOT NULL CHECK(json_valid(counts) AND json_type(counts)='object'),
 applied_at TEXT NOT NULL
);
"""


def schema_contributions():
    return (Migration("authorization.v1", "authorization", 1, SQL, ("account.v1",)),)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _overrides(value: tuple[tuple[str, bool], ...]) -> str:
    return json.dumps(dict(value), sort_keys=True, separators=(",", ":"), allow_nan=False)


class SqlAuthorizationRepository(SQLiteRepository):
    """Fail-closed repository with optimistic revisions on every mutable row."""

    def authority_state(self) -> str | None:
        with self._read() as connection:
            row = connection.execute(
                "SELECT state FROM oc_authorization_authority WHERE id=1"
            ).fetchone()
            return None if row is None else row[0]

    def cutover_status(self) -> dict:
        """Return non-secret migration evidence for operator preflight."""
        with self._read() as connection:
            authority = connection.execute(
                "SELECT state,source_digest,format_version,activated_at "
                "FROM oc_authorization_authority WHERE id=1"
            ).fetchone()
            imports = connection.execute(
                "SELECT import_id,source_digest,counts,applied_at "
                "FROM oc_authorization_import ORDER BY import_id"
            ).fetchall()
            counts = {
                "tenants": connection.execute("SELECT count(*) FROM oc_tenant").fetchone()[0],
                "scopes": connection.execute("SELECT count(*) FROM oc_resource_scope").fetchone()[0],
                "memberships": connection.execute("SELECT count(*) FROM oc_scope_membership").fetchone()[0],
                "assignments": connection.execute("SELECT count(*) FROM oc_capability_assignment").fetchone()[0],
            }
        return {
            "status": "not_started" if authority is None else authority[0],
            "source_digest": None if authority is None else authority[1],
            "format_version": None if authority is None else authority[2],
            "activated_at": None if authority is None else authority[3],
            "counts": counts,
            "imports": [{
                "import_id": row[0], "source_digest": row[1],
                "counts": json.loads(row[2]), "applied_at": row[3],
            } for row in imports],
        }

    def activate_empty(self, *, source_digest: str, activated_at: str | None = None) -> dict:
        digest = str(source_digest or "").strip()
        if not digest or len(digest) > 256:
            raise ValueError("authorization source digest is required")
        when = activated_at or _now()
        with self._write() as connection:
            row = connection.execute(
                "SELECT state,source_digest FROM oc_authorization_authority WHERE id=1"
            ).fetchone()
            if row is not None:
                if row[1] != digest:
                    raise AuthorizationConflict("authorization_authority_digest_conflict")
                if row[0] == "active":
                    return {"status": "active", "source_digest": digest}
            else:
                occupied = sum(connection.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
                               for table in ("oc_tenant", "oc_resource_scope", "oc_scope_membership",
                                             "oc_capability_assignment"))
                if occupied:
                    raise AuthorizationConflict("nonempty_authorization_requires_verified_import")
                connection.execute(
                    "INSERT INTO oc_authorization_authority VALUES (1,'verified',?,1,NULL)",
                    (digest,),
                )
            connection.execute(
                "UPDATE oc_authorization_authority SET state='active',activated_at=COALESCE(activated_at,?) WHERE id=1",
                (when,),
            )
        return {"status": "active", "source_digest": digest}

    def import_snapshot(
        self,
        *,
        source_digest: str,
        tenant: Tenant,
        scopes: tuple[ResourceScope, ...],
        memberships: tuple[ScopeMembership, ...],
        assignments: tuple[CapabilityAssignment, ...],
        activated_at: str,
    ) -> dict:
        """Atomically install a verified legacy snapshot or prove idempotence."""
        digest = str(source_digest or "").strip()
        if not digest or len(digest) > 256:
            raise ValueError("authorization source digest is required")
        if any(item.tenant_id != tenant.tenant_id for item in (*scopes, *memberships, *assignments)):
            raise ValueError("authorization import crosses tenants")
        with self._write() as connection:
            marker = connection.execute(
                "SELECT state,source_digest FROM oc_authorization_authority WHERE id=1"
            ).fetchone()
            if marker is not None:
                if marker[0] != "active" or marker[1] != digest:
                    raise AuthorizationConflict("authorization_import_identity_conflict")
                if not self._snapshot_matches(
                    connection, tenant, scopes, memberships, assignments,
                ):
                    raise AuthorizationConflict("authorization_import_target_drift")
                return self._import_receipt(digest, tenant, scopes, memberships, assignments)
            occupied = sum(connection.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
                           for table in ("oc_tenant", "oc_resource_scope", "oc_scope_membership",
                                         "oc_capability_assignment", "oc_access_revision"))
            if occupied:
                raise AuthorizationConflict("authorization_import_requires_empty_target")
            connection.execute(
                "INSERT INTO oc_authorization_authority VALUES (1,'verified',?,1,NULL)",
                (digest,),
            )
            self._insert_tenant(connection, tenant)
            for scope in scopes:
                self._insert_scope(connection, scope)
            for membership in memberships:
                self._insert_membership(connection, membership)
            for assignment in assignments:
                self._insert_assignment(connection, assignment)
            if not self._snapshot_matches(connection, tenant, scopes, memberships, assignments):
                raise AuthorizationConflict("authorization_import_verification_failed")
            connection.execute(
                "UPDATE oc_authorization_authority SET state='active',activated_at=? WHERE id=1",
                (activated_at,),
            )
        return self._import_receipt(digest, tenant, scopes, memberships, assignments)

    def _snapshot_matches(self, connection, tenant, scopes, memberships, assignments) -> bool:
        tenants = tuple(self._tenant(row) for row in connection.execute(
            "SELECT * FROM oc_tenant ORDER BY tenant_id"
        ).fetchall())
        actual_scopes = tuple(self._scope(row) for row in connection.execute(
            "SELECT * FROM oc_resource_scope ORDER BY tenant_id,scope_ref"
        ).fetchall())
        actual_memberships = tuple(self._membership(row) for row in connection.execute(
            "SELECT * FROM oc_scope_membership ORDER BY membership_id"
        ).fetchall())
        actual_assignments = tuple(self._assignment(row) for row in connection.execute(
            "SELECT * FROM oc_capability_assignment ORDER BY tenant_id,principal_id"
        ).fetchall())
        revisions = connection.execute(
            "SELECT tenant_id,revision FROM oc_access_revision ORDER BY tenant_id"
        ).fetchall()
        return (
            tenants == (tenant,)
            and actual_scopes == tuple(sorted(scopes, key=lambda item: (item.tenant_id or "", item.scope_ref)))
            and actual_memberships == tuple(sorted(memberships, key=lambda item: item.membership_id))
            and actual_assignments == tuple(sorted(assignments, key=lambda item: (item.tenant_id, item.principal_id)))
            and [(row[0], row[1]) for row in revisions] == [(tenant.tenant_id, 1)]
        )

    @staticmethod
    def _import_receipt(source_digest, tenant, scopes, memberships, assignments) -> dict:
        return {
            "status": "active",
            "source_digest": source_digest,
            "tenant_id": tenant.tenant_id,
            "counts": {
                "tenants": 1,
                "scopes": len(scopes),
                "memberships": len(memberships),
                "assignments": len(assignments),
            },
        }

    @staticmethod
    def _require_active(connection) -> None:
        row = connection.execute(
            "SELECT state FROM oc_authorization_authority WHERE id=1"
        ).fetchone()
        if row is None or row[0] != "active":
            raise SqlStorageError("Authorization authority is not explicitly activated")

    @staticmethod
    def _bump(connection, tenant_id: str, updated_at: str) -> int:
        connection.execute(
            "UPDATE oc_access_revision SET revision=revision+1,updated_at=? WHERE tenant_id=?",
            (updated_at, tenant_id),
        )
        row = connection.execute(
            "SELECT revision FROM oc_access_revision WHERE tenant_id=?", (tenant_id,)
        ).fetchone()
        if row is None:
            raise AuthorizationNotFound("tenant_access_revision_not_found")
        return row[0]

    @staticmethod
    def _tenant(row) -> Tenant | None:
        return None if row is None else Tenant(
            row["tenant_id"], row["status"], row["revision"], row["created_at"], row["updated_at"]
        )

    @staticmethod
    def _scope(row) -> ResourceScope | None:
        return None if row is None else ResourceScope(
            row["scope_kind"], row["scope_ref"], row["tenant_id"], row["status"],
            row["revision"], row["created_at"], row["updated_at"],
        )

    @staticmethod
    def _membership(row) -> ScopeMembership | None:
        return None if row is None else ScopeMembership(
            row["membership_id"], row["tenant_id"], row["scope_kind"], row["scope_ref"],
            row["principal_id"], row["role"], row["status"], row["revision"],
            row["created_at"], row["updated_at"],
        )

    @staticmethod
    def _assignment(row) -> CapabilityAssignment | None:
        return None if row is None else CapabilityAssignment(
            row["tenant_id"], row["principal_id"], row["profile_id"],
            tuple(json.loads(row["overrides"]).items()), row["revision"],
            row["created_at"], row["updated_at"],
        )

    def create_tenant(self, tenant: Tenant) -> Tenant:
        with self._write() as connection:
            self._require_active(connection)
            row = connection.execute(
                "SELECT * FROM oc_tenant WHERE tenant_id=?", (tenant.tenant_id,)
            ).fetchone()
            if row is not None:
                existing = self._tenant(row)
                if existing == tenant:
                    return existing
                raise AuthorizationConflict("tenant_already_exists")
            connection.execute(
                "INSERT INTO oc_tenant VALUES (?,?,?,?,?)",
                (tenant.tenant_id, tenant.status, tenant.revision, tenant.created_at, tenant.updated_at),
            )
            connection.execute(
                "INSERT INTO oc_access_revision VALUES (?,1,?)",
                (tenant.tenant_id, tenant.updated_at),
            )
        return tenant

    def provision_tenant(self, tenant: Tenant, scope: ResourceScope,
                         owner_scope: ResourceScope,
                         membership: ScopeMembership,
                         assignment: CapabilityAssignment) -> dict:
        if not (scope.tenant_id == membership.tenant_id == assignment.tenant_id == tenant.tenant_id
                and scope.kind == "tenant" and membership.scope_ref == scope.scope_ref
                and membership.principal_id == assignment.principal_id
                and owner_scope.kind == "principal"
                and owner_scope.tenant_id == tenant.tenant_id
                and owner_scope.scope_ref == f"principal://{membership.principal_id}"):
            raise ValueError("tenant provisioning facts disagree")
        with self._write() as connection:
            self._require_active(connection)
            existing_tenant = self._tenant(connection.execute(
                "SELECT * FROM oc_tenant WHERE tenant_id=?", (tenant.tenant_id,)
            ).fetchone())
            existing_scope = self._scope(connection.execute(
                "SELECT * FROM oc_resource_scope WHERE tenant_id=? AND scope_ref=?",
                (tenant.tenant_id, scope.scope_ref),
            ).fetchone())
            existing_owner_scope = self._scope(connection.execute(
                "SELECT * FROM oc_resource_scope WHERE tenant_id=? AND scope_ref=?",
                (tenant.tenant_id, owner_scope.scope_ref),
            ).fetchone())
            existing_membership = self._membership(connection.execute(
                "SELECT * FROM oc_scope_membership WHERE tenant_id=? AND scope_ref=? AND principal_id=?",
                (tenant.tenant_id, scope.scope_ref, membership.principal_id),
            ).fetchone())
            existing_assignment = self._assignment(connection.execute(
                "SELECT * FROM oc_capability_assignment WHERE tenant_id=? AND principal_id=?",
                (tenant.tenant_id, assignment.principal_id),
            ).fetchone())
            existing = (
                existing_tenant, existing_scope, existing_owner_scope,
                existing_membership, existing_assignment,
            )
            if any(item is not None for item in existing):
                if existing == (tenant, scope, owner_scope, membership, assignment):
                    return {
                        "tenant": tenant, "scope": scope, "owner_scope": owner_scope,
                        "membership": membership, "assignment": assignment,
                    }
                raise AuthorizationConflict("tenant_provisioning_conflict")
            self._insert_tenant(connection, tenant)
            self._insert_scope(connection, scope)
            self._insert_scope(connection, owner_scope)
            self._insert_membership(connection, membership)
            self._insert_assignment(connection, assignment)
            self._bump(connection, tenant.tenant_id, membership.updated_at)
        return {
            "tenant": tenant, "scope": scope, "owner_scope": owner_scope,
            "membership": membership, "assignment": assignment,
        }

    def provision_principal(self, scope: ResourceScope, membership: ScopeMembership,
                            assignment: CapabilityAssignment) -> dict:
        if not (scope.kind == "principal" and scope.tenant_id == membership.tenant_id == assignment.tenant_id
                and membership.scope_kind == "tenant"
                and membership.principal_id == assignment.principal_id):
            raise ValueError("principal provisioning facts disagree")
        with self._write() as connection:
            self._require_active(connection)
            existing_scope = self._scope(connection.execute(
                "SELECT * FROM oc_resource_scope WHERE tenant_id=? AND scope_ref=?",
                (scope.tenant_id, scope.scope_ref),
            ).fetchone())
            existing_membership = self._membership(connection.execute(
                "SELECT * FROM oc_scope_membership WHERE tenant_id=? AND scope_ref=? AND principal_id=?",
                (membership.tenant_id, membership.scope_ref, membership.principal_id),
            ).fetchone())
            existing_assignment = self._assignment(connection.execute(
                "SELECT * FROM oc_capability_assignment WHERE tenant_id=? AND principal_id=?",
                (assignment.tenant_id, assignment.principal_id),
            ).fetchone())
            existing = (existing_scope, existing_membership, existing_assignment)
            if any(item is not None for item in existing):
                if existing == (scope, membership, assignment):
                    return {"principal_scope": scope, "tenant_membership": membership,
                            "assignment": assignment}
                raise AuthorizationConflict("principal_provisioning_conflict")
            self._insert_scope(connection, scope)
            self._insert_membership(connection, membership)
            self._insert_assignment(connection, assignment)
            self._bump(connection, assignment.tenant_id, membership.updated_at)
        return {"principal_scope": scope, "tenant_membership": membership, "assignment": assignment}

    def provision_project(self, scope: ResourceScope,
                          owner_membership: ScopeMembership) -> dict:
        if (scope.kind != "project" or owner_membership.scope_kind != "project"
                or scope.tenant_id != owner_membership.tenant_id
                or scope.scope_ref != owner_membership.scope_ref
                or owner_membership.role != "owner"):
            raise ValueError("project provisioning facts disagree")
        with self._write() as connection:
            self._require_active(connection)
            existing_scope = self._scope(connection.execute(
                "SELECT * FROM oc_resource_scope WHERE tenant_id=? AND scope_ref=?",
                (scope.tenant_id, scope.scope_ref),
            ).fetchone())
            existing_membership = self._membership(connection.execute(
                "SELECT * FROM oc_scope_membership WHERE membership_id=?",
                (owner_membership.membership_id,),
            ).fetchone())
            if existing_scope is not None or existing_membership is not None:
                if (existing_scope, existing_membership) == (scope, owner_membership):
                    return {"scope": scope, "owner_membership": owner_membership}
                raise AuthorizationConflict("project_provisioning_conflict")
            self._insert_scope(connection, scope)
            self._insert_membership(connection, owner_membership)
            self._bump(connection, str(scope.tenant_id), owner_membership.updated_at)
        return {"scope": scope, "owner_membership": owner_membership}

    @staticmethod
    def _insert_tenant(connection, tenant: Tenant) -> None:
        connection.execute(
            "INSERT INTO oc_tenant VALUES (?,?,?,?,?)",
            (tenant.tenant_id, tenant.status, tenant.revision, tenant.created_at, tenant.updated_at),
        )
        connection.execute(
            "INSERT INTO oc_access_revision VALUES (?,1,?)", (tenant.tenant_id, tenant.updated_at)
        )

    @staticmethod
    def _insert_scope(connection, scope: ResourceScope) -> None:
        if scope.kind == "system":
            raise ValueError("platform system scopes are policy-owned and not tenant-persisted")
        connection.execute(
            "INSERT INTO oc_resource_scope VALUES (?,?,?,?,?,?,?)",
            (scope.tenant_id, scope.kind, scope.scope_ref, scope.status, scope.revision,
             scope.created_at, scope.updated_at),
        )

    @staticmethod
    def _insert_membership(connection, membership: ScopeMembership) -> None:
        connection.execute(
            "INSERT INTO oc_scope_membership VALUES (?,?,?,?,?,?,?,?,?,?)",
            (membership.membership_id, membership.tenant_id, membership.scope_kind,
             membership.scope_ref, membership.principal_id, membership.role,
             membership.status, membership.revision, membership.created_at,
             membership.updated_at),
        )

    @staticmethod
    def _insert_assignment(connection, assignment: CapabilityAssignment) -> None:
        connection.execute(
            "INSERT INTO oc_capability_assignment VALUES (?,?,?,?,?,?,?)",
            (assignment.tenant_id, assignment.principal_id, assignment.profile_id,
             _overrides(assignment.overrides), assignment.revision,
             assignment.created_at, assignment.updated_at),
        )

    def get_tenant(self, tenant_id: str) -> Tenant | None:
        with self._read() as connection:
            self._require_active(connection)
            return self._tenant(connection.execute(
                "SELECT * FROM oc_tenant WHERE tenant_id=?", (tenant_id,)
            ).fetchone())

    def save_scope(self, scope: ResourceScope, *, expected_revision: int | None = None) -> ResourceScope:
        if scope.kind == "system":
            raise ValueError("platform system scopes are policy-owned and not tenant-persisted")
        with self._write() as connection:
            self._require_active(connection)
            row = connection.execute(
                "SELECT * FROM oc_resource_scope WHERE tenant_id=? AND scope_ref=?",
                (scope.tenant_id, scope.scope_ref),
            ).fetchone()
            if row is None:
                if expected_revision not in (None, 0) or scope.revision != 1:
                    raise AuthorizationConflict("scope_revision_conflict")
                self._insert_scope(connection, scope)
            else:
                current = self._scope(row)
                if expected_revision != current.revision or scope.revision != current.revision + 1:
                    raise AuthorizationConflict("scope_revision_conflict")
                connection.execute(
                    "UPDATE oc_resource_scope SET status=?,revision=?,updated_at=? WHERE tenant_id=? AND scope_ref=?",
                    (scope.status, scope.revision, scope.updated_at, scope.tenant_id, scope.scope_ref),
                )
            self._bump(connection, scope.tenant_id, scope.updated_at)
        return scope

    def get_scope(self, tenant_id: str, scope_ref: str) -> ResourceScope | None:
        with self._read() as connection:
            self._require_active(connection)
            return self._scope(connection.execute(
                "SELECT * FROM oc_resource_scope WHERE tenant_id=? AND scope_ref=?",
                (tenant_id, scope_ref),
            ).fetchone())

    def save_membership(self, membership: ScopeMembership,
                        *, expected_revision: int | None = None) -> ScopeMembership:
        with self._write() as connection:
            self._require_active(connection)
            row = connection.execute(
                "SELECT * FROM oc_scope_membership WHERE tenant_id=? AND scope_ref=? AND principal_id=?",
                (membership.tenant_id, membership.scope_ref, membership.principal_id),
            ).fetchone()
            if row is None:
                if expected_revision not in (None, 0) or membership.revision != 1:
                    raise AuthorizationConflict("membership_revision_conflict")
                self._insert_membership(connection, membership)
            else:
                current = self._membership(row)
                if (membership.membership_id != current.membership_id
                        or expected_revision != current.revision
                        or membership.revision != current.revision + 1):
                    raise AuthorizationConflict("membership_revision_conflict")
                connection.execute(
                    "UPDATE oc_scope_membership SET role=?,status=?,revision=?,updated_at=? WHERE membership_id=?",
                    (membership.role, membership.status, membership.revision,
                     membership.updated_at, membership.membership_id),
                )
            self._bump(connection, membership.tenant_id, membership.updated_at)
        return membership

    def membership(self, tenant_id: str, scope_ref: str,
                   principal_id: str) -> ScopeMembership | None:
        with self._read() as connection:
            self._require_active(connection)
            return self._membership(connection.execute(
                "SELECT * FROM oc_scope_membership WHERE tenant_id=? AND scope_ref=? AND principal_id=?",
                (tenant_id, scope_ref, principal_id),
            ).fetchone())

    def memberships_for_principal(self, tenant_id: str,
                                  principal_id: str) -> tuple[ScopeMembership, ...]:
        with self._read() as connection:
            self._require_active(connection)
            rows = connection.execute(
                "SELECT * FROM oc_scope_membership WHERE tenant_id=? AND principal_id=? ORDER BY scope_kind,scope_ref",
                (tenant_id, principal_id),
            ).fetchall()
            return tuple(self._membership(row) for row in rows)

    def memberships_for_scope(self, tenant_id: str,
                              scope_ref: str) -> tuple[ScopeMembership, ...]:
        with self._read() as connection:
            self._require_active(connection)
            rows = connection.execute(
                "SELECT * FROM oc_scope_membership WHERE tenant_id=? AND scope_ref=? ORDER BY principal_id",
                (tenant_id, scope_ref),
            ).fetchall()
            return tuple(self._membership(row) for row in rows)

    def import_project_memberships(
        self,
        *,
        import_id: str,
        tenant_id: str,
        source_digest: str,
        scopes: tuple[ResourceScope, ...],
        memberships: tuple[ScopeMembership, ...],
        applied_at: str,
    ) -> dict:
        digest = str(source_digest or "").strip()
        tenant_id = str(tenant_id or "").strip()
        if not import_id or not tenant_id or not digest:
            raise ValueError("project membership import identity, tenant, and digest are required")
        tenant_ids = {scope.tenant_id for scope in scopes} | {
            membership.tenant_id for membership in memberships
        }
        if tenant_ids and tenant_ids != {tenant_id}:
            raise ValueError("project membership import must target one tenant")
        counts = {"scopes": len(scopes), "memberships": len(memberships)}
        encoded_counts = json.dumps(counts, sort_keys=True, separators=(",", ":"))
        with self._write() as connection:
            self._require_active(connection)
            receipt = connection.execute(
                "SELECT source_digest,counts FROM oc_authorization_import WHERE import_id=?",
                (import_id,),
            ).fetchone()
            if receipt is not None:
                if receipt[0] != digest or receipt[1] != encoded_counts:
                    raise AuthorizationConflict("project_membership_import_identity_conflict")
                if not self._project_import_matches(connection, scopes, memberships):
                    raise AuthorizationConflict("project_membership_import_target_drift")
                return {"status": "active", "import_id": import_id,
                        "source_digest": digest, "counts": counts}
            if any(connection.execute(
                "SELECT 1 FROM oc_resource_scope WHERE tenant_id=? AND scope_ref=?",
                (scope.tenant_id, scope.scope_ref),
            ).fetchone() for scope in scopes):
                raise AuthorizationConflict("project_scope_already_exists")
            for scope in scopes:
                if scope.kind != "project":
                    raise ValueError("project membership import contains a non-project scope")
                self._insert_scope(connection, scope)
            for membership in memberships:
                if membership.scope_kind != "project":
                    raise ValueError("project membership import contains a non-project membership")
                self._insert_membership(connection, membership)
            if not self._project_import_matches(connection, scopes, memberships):
                raise AuthorizationConflict("project_membership_import_verification_failed")
            connection.execute(
                "INSERT INTO oc_authorization_import VALUES (?,?,?,?)",
                (import_id, digest, encoded_counts, applied_at),
            )
            self._bump(connection, tenant_id, applied_at)
        return {"status": "active", "import_id": import_id,
                "source_digest": digest, "counts": counts}

    def _project_import_matches(self, connection, scopes, memberships) -> bool:
        for scope in scopes:
            actual = self._scope(connection.execute(
                "SELECT * FROM oc_resource_scope WHERE tenant_id=? AND scope_ref=?",
                (scope.tenant_id, scope.scope_ref),
            ).fetchone())
            if actual != scope:
                return False
        for membership in memberships:
            actual = self._membership(connection.execute(
                "SELECT * FROM oc_scope_membership WHERE membership_id=?",
                (membership.membership_id,),
            ).fetchone())
            if actual != membership:
                return False
        return True

    def save_assignment(self, assignment: CapabilityAssignment,
                        *, expected_revision: int | None = None) -> CapabilityAssignment:
        with self._write() as connection:
            self._require_active(connection)
            row = connection.execute(
                "SELECT * FROM oc_capability_assignment WHERE tenant_id=? AND principal_id=?",
                (assignment.tenant_id, assignment.principal_id),
            ).fetchone()
            if row is None:
                if expected_revision not in (None, 0) or assignment.revision != 1:
                    raise AuthorizationConflict("assignment_revision_conflict")
                self._insert_assignment(connection, assignment)
            else:
                current = self._assignment(row)
                if expected_revision != current.revision or assignment.revision != current.revision + 1:
                    raise AuthorizationConflict("assignment_revision_conflict")
                connection.execute(
                    "UPDATE oc_capability_assignment SET profile_id=?,overrides=?,revision=?,updated_at=? WHERE tenant_id=? AND principal_id=?",
                    (assignment.profile_id, _overrides(assignment.overrides), assignment.revision,
                     assignment.updated_at, assignment.tenant_id, assignment.principal_id),
                )
            self._bump(connection, assignment.tenant_id, assignment.updated_at)
        return assignment

    def assignment(self, tenant_id: str, principal_id: str) -> CapabilityAssignment | None:
        with self._read() as connection:
            self._require_active(connection)
            return self._assignment(connection.execute(
                "SELECT * FROM oc_capability_assignment WHERE tenant_id=? AND principal_id=?",
                (tenant_id, principal_id),
            ).fetchone())

    def access_revision(self, tenant_id: str) -> int:
        with self._read() as connection:
            self._require_active(connection)
            row = connection.execute(
                "SELECT revision FROM oc_access_revision WHERE tenant_id=?", (tenant_id,)
            ).fetchone()
            if row is None:
                raise AuthorizationNotFound("tenant_access_revision_not_found")
            return row[0]


__all__ = ["SqlAuthorizationRepository", "schema_contributions"]
