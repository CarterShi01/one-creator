"""Account SQL authority and explicit, context-local legacy API binding.

Bindings carry configuration, never a process-global database. Each public
operation owns a fresh transaction; nested device issuance borrows that UoW.
JSON is used only for composite business fields, not for an authority document.
"""
from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
import json

from storage.relational import SQLiteRepository, SqlStorageError
from storage.migrations import Migration


SQL = """
CREATE TABLE oc_account_authority (
 id INTEGER PRIMARY KEY CHECK(id=1), state TEXT NOT NULL CHECK(state IN ('verified','active')),
 source_digest TEXT NOT NULL, format_version INTEGER NOT NULL, activated_at TEXT
);
CREATE TABLE oc_account_user (
 id TEXT PRIMARY KEY, display_name TEXT NOT NULL,
 role TEXT NOT NULL CHECK(role IN ('owner','member')),
 status TEXT NOT NULL CHECK(status IN ('invited','active','suspended')),
 session_epoch INTEGER NOT NULL CHECK(session_epoch>=1),
 permission_profile TEXT NOT NULL, permission_overrides TEXT NOT NULL,
 permission_revision INTEGER NOT NULL CHECK(permission_revision>=1),
 created_at TEXT NOT NULL, activated_at TEXT, last_login_at TEXT,
 password_algo TEXT, password_salt TEXT, password_hash TEXT,
 password_n INTEGER, password_r INTEGER, password_p INTEGER, password_dklen INTEGER,
 preferences TEXT, extra TEXT NOT NULL
);
CREATE TABLE oc_account_invite (
 user_id TEXT PRIMARY KEY REFERENCES oc_account_user(id), code_hash TEXT NOT NULL UNIQUE,
 issued_at TEXT NOT NULL, expires_at TEXT NOT NULL, used_at TEXT
);
CREATE TABLE oc_account_credential (
 hash TEXT PRIMARY KEY, label TEXT NOT NULL, owner TEXT NOT NULL REFERENCES oc_account_user(id),
 engine TEXT NOT NULL, kind TEXT NOT NULL, issued_at TEXT NOT NULL,
 expires_at TEXT, revoked INTEGER NOT NULL CHECK(revoked IN (0,1)),
 projects TEXT NOT NULL, last_seen TEXT, migrated INTEGER, extra TEXT NOT NULL
);
CREATE UNIQUE INDEX oc_account_live_credential ON oc_account_credential(owner,kind,label) WHERE revoked=0;
CREATE TABLE oc_account_device (
 user_code TEXT PRIMARY KEY, code_challenge TEXT NOT NULL,
 authorization_code_hash TEXT UNIQUE, agent TEXT NOT NULL,
 machine_ref TEXT NOT NULL, machine_label TEXT NOT NULL, project_hint TEXT,
 created_at TEXT NOT NULL, expires_at TEXT NOT NULL,
 approved_by TEXT REFERENCES oc_account_user(id), approved_at TEXT, consumed_at TEXT
);
"""

RECOVERY_SQL = """
CREATE TABLE oc_account_password_reset_request (
 id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES oc_account_user(id),
 requested_at TEXT NOT NULL, expires_at TEXT NOT NULL, resolved_at TEXT
);
CREATE INDEX oc_account_password_reset_request_user ON oc_account_password_reset_request(user_id, requested_at);
CREATE TABLE oc_account_password_reset_grant (
 hash TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES oc_account_user(id),
 issued_by TEXT NOT NULL REFERENCES oc_account_user(id),
 issued_at TEXT NOT NULL, expires_at TEXT NOT NULL, used_at TEXT
);
CREATE UNIQUE INDEX oc_account_live_password_reset ON oc_account_password_reset_grant(user_id) WHERE used_at IS NULL;
CREATE TABLE oc_account_bootstrap_grant (
 id INTEGER PRIMARY KEY CHECK(id=1), hash TEXT NOT NULL UNIQUE,
 issued_at TEXT NOT NULL, expires_at TEXT NOT NULL, used_at TEXT
);
"""

IDENTITY_SQL = """
CREATE TABLE oc_account_identity (
 issuer TEXT NOT NULL, subject TEXT NOT NULL,
 user_id TEXT NOT NULL REFERENCES oc_account_user(id),
 email TEXT NOT NULL, display_name TEXT NOT NULL,
 linked_at TEXT NOT NULL, last_login_at TEXT NOT NULL,
 PRIMARY KEY (issuer, subject), UNIQUE (issuer, user_id), UNIQUE (issuer, email)
);
CREATE TABLE oc_account_identity_claim (
 email TEXT PRIMARY KEY, user_id TEXT NOT NULL UNIQUE REFERENCES oc_account_user(id),
 issued_at TEXT NOT NULL, expires_at TEXT NOT NULL, used_at TEXT
);
CREATE INDEX oc_account_identity_user ON oc_account_identity(user_id);
"""

PASSWORDLESS_SQL = """
UPDATE oc_account_user SET session_epoch=session_epoch+1;
DROP TABLE oc_account_password_reset_request;
DROP TABLE oc_account_password_reset_grant;
DROP TABLE oc_account_bootstrap_grant;
DROP TABLE oc_account_invite;
ALTER TABLE oc_account_user DROP COLUMN password_algo;
ALTER TABLE oc_account_user DROP COLUMN password_salt;
ALTER TABLE oc_account_user DROP COLUMN password_hash;
ALTER TABLE oc_account_user DROP COLUMN password_n;
ALTER TABLE oc_account_user DROP COLUMN password_r;
ALTER TABLE oc_account_user DROP COLUMN password_p;
ALTER TABLE oc_account_user DROP COLUMN password_dklen;
"""

OAUTH_SQL = """
CREATE TABLE oc_account_oauth_client (
 client_id TEXT PRIMARY KEY, client_name TEXT NOT NULL,
 redirect_uris TEXT NOT NULL CHECK(json_valid(redirect_uris)),
 grant_types TEXT NOT NULL CHECK(json_valid(grant_types)),
 token_endpoint_auth_method TEXT NOT NULL CHECK(token_endpoint_auth_method='none'),
 created_at TEXT NOT NULL, revoked INTEGER NOT NULL CHECK(revoked IN (0,1)),
 extra TEXT NOT NULL CHECK(json_valid(extra))
);
CREATE TABLE oc_account_oauth_code (
 hash TEXT PRIMARY KEY,
 client_id TEXT NOT NULL REFERENCES oc_account_oauth_client(client_id),
 owner TEXT NOT NULL REFERENCES oc_account_user(id),
 redirect_uri TEXT NOT NULL, scopes TEXT NOT NULL CHECK(json_valid(scopes)),
 resource TEXT NOT NULL, code_challenge TEXT NOT NULL,
 created_at TEXT NOT NULL, expires_at TEXT NOT NULL, consumed_at TEXT,
 extra TEXT NOT NULL CHECK(json_valid(extra))
);
CREATE INDEX oc_account_oauth_code_expiry ON oc_account_oauth_code(expires_at);
CREATE TABLE oc_account_oauth_refresh (
 hash TEXT PRIMARY KEY,
 client_id TEXT NOT NULL REFERENCES oc_account_oauth_client(client_id),
 owner TEXT NOT NULL REFERENCES oc_account_user(id),
 scopes TEXT NOT NULL CHECK(json_valid(scopes)), resource TEXT NOT NULL,
 access_label TEXT NOT NULL, created_at TEXT NOT NULL, expires_at TEXT NOT NULL,
 revoked INTEGER NOT NULL CHECK(revoked IN (0,1)), rotated_at TEXT,
 extra TEXT NOT NULL CHECK(json_valid(extra))
);
CREATE INDEX oc_account_oauth_refresh_expiry ON oc_account_oauth_refresh(expires_at);
"""

# Signed-out browser/desktop session ids (``jti``). A row lives until the
# token it names would have expired anyway; verification reads it by id.
SESSION_REVOCATION_SQL = """
CREATE TABLE oc_account_session_revocation (
 jti TEXT PRIMARY KEY, user_id TEXT NOT NULL, revoked_at INTEGER NOT NULL,
 expires_at INTEGER NOT NULL
);
CREATE INDEX oc_account_session_revocation_expiry ON oc_account_session_revocation(expires_at);
"""


def schema_contributions():
    return (Migration('account.v1', 'account', 1, SQL, ('messaging.v2',)),)


def recovery_schema_contributions():
    """Append after the frozen twenty-migration prefix."""
    return (Migration('account.v2', 'account', 2, RECOVERY_SQL, ('usage.v1',)),)


def identity_schema_contributions():
    """Append after every existing owner: registry order is a production ABI."""
    return (Migration('account.v3', 'account', 3, IDENTITY_SQL, ('resident.v1',)),)


def passwordless_schema_contributions():
    """Irreversibly remove every local human-password storage surface."""
    return (Migration('account.v4', 'account', 4, PASSWORDLESS_SQL, ('account.v3',)),)


def oauth_schema_contributions():
    """Append OAuth identity-boundary storage after the complete production prefix."""
    return (Migration('account.v5', 'account', 5, OAUTH_SQL, ('reconciliation.v1',)),)


_current: ContextVar[AccountStore | None] = ContextVar('oc_account_binding', default=None)


def current():
    store = _current.get()
    if store is None:
        raise SqlStorageError('Account requires an explicit SQL instance binding')
    return store


@contextmanager
def bind(store):
    """Explicit compatibility scope. Never infer authority from environment."""
    token = _current.set(store)
    try:
        yield store
    finally:
        _current.reset(token)


def _json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


class AccountStore(SQLiteRepository):
    def __init__(self, *, factory, connection=None, project_api=None):
        super().__init__(factory=factory, connection=connection)
        if 'users' in factory.path.parent.parts:
            raise SqlStorageError('Account database must be outside user-owned homes')
        self.project_api = self.projects(project_api)

    def projects(self, api=None):
        from .project_view import project_view
        return project_view(self.factory, api if api is not None else getattr(self, 'project_api', None))

    def require_active(self, connection):
        row = connection.execute('SELECT state FROM oc_account_authority WHERE id=1').fetchone()
        if row is None or row[0] != 'active':
            raise SqlStorageError('Account authority is not explicitly activated')

    @contextmanager
    def transaction(self):
        with self._write() as connection:
            self.require_active(connection)
            with bind(AccountStore(factory=self.factory, connection=connection,
                                   project_api=self.project_api)):
                yield connection

    def adapter(self, module):
        return BoundAdapter(self, module)

    @contextmanager
    def authentication_read(self):
        if self.connection is not None:
            raise SqlStorageError('verifier cannot borrow a write transaction or stale UoW snapshot')
        # Never let a verifier create missing WAL/SHM on a writable deployment.
        # A read-only mount remains the enforced OS boundary (including races).
        # Missing sidecars require operator/lifecycle remediation, not immutable.
        import os
        import stat
        try:
            if os.name == "nt":
                from storage.providers.local.windows_files import inspect_windows_file

                identities = set()
                for suffix in ('', '-wal', '-shm'):
                    facts = inspect_windows_file(str(self.factory.path) + suffix)
                    identity = (facts.st_dev, facts.st_ino)
                    if (not stat.S_ISREG(facts.st_mode) or facts.st_nlink != 1
                            or identity in identities):
                        raise ValueError('not distinct regular database files')
                    identities.add(identity)
            else:
                from storage.adapters.filesystem import DirectoryBoundary

                # Walk ALL ancestors without following symlinks. Only metadata is
                # read; no sidecar creation/open, chmod, DDL or native-VFS guarantee.
                with DirectoryBoundary(self.factory.path.parent).open_dir() as parent:
                    identities = set()
                    for suffix in ('', '-wal', '-shm'):
                        facts = os.stat(self.factory.path.name + suffix, dir_fd=parent,
                                        follow_symlinks=False)
                        identity = (facts.st_dev, facts.st_ino)
                        if not stat.S_ISREG(facts.st_mode) or identity in identities:
                            raise ValueError('not distinct regular database files')
                        identities.add(identity)
        except (OSError, ValueError, NotImplementedError):
            raise SqlStorageError('Account authentication requires no-follow regular DB/WAL/SHM beneath its configured root; readonly rollout blocked') from None
        with bind(self):
            yield self

    def rows(self, table):
        with self._read() as connection:
            self.require_active(connection)
            return self.read_rows(connection, table)

    @staticmethod
    def read_rows(connection, table):
        if table not in TABLES:
            raise ValueError('unknown Account table')
        return [decode(table, dict(row)) for row in connection.execute(
            f'SELECT * FROM {table} ORDER BY rowid')]

    def save(self, table, rows):
        if self.connection is None:
            raise SqlStorageError('Account write requires an explicit transaction')
        self.require_active(self.connection)
        self.sync_rows(self.connection, table, rows)

    @staticmethod
    def sync_rows(connection, table, rows):
        """Change individual rows only; preserve constraints and unchanged rows."""
        key = TABLES[table]
        before = {row[key]: dict(row) for row in connection.execute(f'SELECT * FROM {table}')}
        after = [encode(table, row) for row in rows]
        keys = [row[key] for row in after]
        if len(keys) != len(set(keys)):
            raise ValueError('duplicate Account identity')
        for identity in before.keys() - set(keys):
            connection.execute(f'DELETE FROM {table} WHERE {key}=?', (identity,))
        # Revoke prior credentials before inserting their replacement (unique live label).
        after.sort(key=lambda row: 0 if row.get('revoked') else 1)
        for row in after:
            old = before.get(row[key])
            if old == row:
                continue
            if old is None:
                columns = tuple(row)
                connection.execute(f'INSERT INTO {table} ({",".join(columns)}) VALUES '
                                   f'({",".join("?" for _ in columns)})', tuple(row.values()))
            else:
                columns = tuple(k for k in row if k != key)
                connection.execute(f'UPDATE {table} SET '+','.join(f'{k}=?' for k in columns)
                                   + f' WHERE {key}=?', (*[row[k] for k in columns], row[key]))


TABLES = {'oc_account_user': 'id', 'oc_account_credential': 'hash',
          'oc_account_device': 'user_code',
          'oc_account_oauth_client': 'client_id',
          'oc_account_oauth_code': 'hash',
          'oc_account_oauth_refresh': 'hash'}
USER_FIELDS = ('id','display_name','role','status','session_epoch','permission_profile',
               'permission_overrides','permission_revision','created_at','activated_at',
               'last_login_at','preferences')
CREDENTIAL_FIELDS = ('hash','label','owner','engine','kind','issued_at','expires_at',
                     'revoked','projects','last_seen','migrated')
_RETAINED_PERMISSION_COLUMNS = {'permission_profile': 'full-collaborator',
                                'permission_overrides': {}, 'permission_revision': 1}
OAUTH_CLIENT_FIELDS = ('client_id','client_name','redirect_uris','grant_types',
                       'token_endpoint_auth_method','created_at','revoked')
OAUTH_CODE_FIELDS = ('hash','client_id','owner','redirect_uri','scopes','resource',
                     'code_challenge','created_at','expires_at','consumed_at')
OAUTH_REFRESH_FIELDS = ('hash','client_id','owner','scopes','resource','access_label',
                        'created_at','expires_at','revoked','rotated_at')


def encode(table, original):
    row = dict(original)
    if table == 'oc_account_user':
        if any(row.get(key) is not None for key in row
               if key == 'password' or key.startswith('password_')):
            raise ValueError('local_password_storage_retired')
        result = {k: row.get(k) for k in USER_FIELDS}
        # Capabilities live in Authorization (oc_capability_assignment). These
        # NOT NULL columns are retained but neither read nor changed (06-F17).
        for k, default in _RETAINED_PERMISSION_COLUMNS.items():
            if result[k] is None:
                result[k] = default
        for k in ('permission_overrides', 'preferences'):
            result[k] = _json(result[k]) if result[k] is not None else None
        result['extra'] = _json({k:v for k,v in row.items() if k not in USER_FIELDS})
        return result
    if table == 'oc_account_credential':
        result = {k: row.get(k) for k in CREDENTIAL_FIELDS}
        result['revoked'] = int(row['revoked'])
        result['projects'] = _json(row.get('projects', []))
        result['extra'] = _json({k:v for k,v in row.items() if k not in CREDENTIAL_FIELDS})
        return result
    if table == 'oc_account_oauth_client':
        result = {k: row.get(k) for k in OAUTH_CLIENT_FIELDS}
        result['redirect_uris'] = _json(row.get('redirect_uris', []))
        result['grant_types'] = _json(row.get('grant_types', []))
        result['revoked'] = int(bool(row.get('revoked')))
        result['extra'] = _json({k:v for k,v in row.items() if k not in OAUTH_CLIENT_FIELDS})
        return result
    if table == 'oc_account_oauth_code':
        result = {k: row.get(k) for k in OAUTH_CODE_FIELDS}
        result['scopes'] = _json(row.get('scopes', []))
        result['extra'] = _json({k:v for k,v in row.items() if k not in OAUTH_CODE_FIELDS})
        return result
    if table == 'oc_account_oauth_refresh':
        result = {k: row.get(k) for k in OAUTH_REFRESH_FIELDS}
        result['scopes'] = _json(row.get('scopes', []))
        result['revoked'] = int(bool(row.get('revoked')))
        result['extra'] = _json({k:v for k,v in row.items() if k not in OAUTH_REFRESH_FIELDS})
        return result
    return row


def decode(table, row):
    if table == 'oc_account_user':
        for k in ('permission_overrides','preferences'):
            if row[k] is not None:
                row[k] = json.loads(row[k])
        if row.get('preferences') is None:
            row.pop('preferences', None)
    elif table == 'oc_account_credential':
        row['projects'] = json.loads(row['projects'])
        row['revoked'] = bool(row['revoked'])
        if row['migrated'] is not None:
            row['migrated'] = bool(row['migrated'])
    elif table == 'oc_account_oauth_client':
        row['redirect_uris'] = json.loads(row['redirect_uris'])
        row['grant_types'] = json.loads(row['grant_types'])
        row['revoked'] = bool(row['revoked'])
    elif table == 'oc_account_oauth_code':
        row['scopes'] = json.loads(row['scopes'])
    elif table == 'oc_account_oauth_refresh':
        row['scopes'] = json.loads(row['scopes'])
        row['revoked'] = bool(row['revoked'])
    if 'extra' in row:
        row.update(json.loads(row.pop('extra')))
    return row


WRITES = frozenset({'set_permissions', 'set_status','revoke_sessions','ensure_owner',
                   'issue','revoke','revoke_oauth_client','start','approve','exchange',
                   'register_client','authorize','exchange_code','exchange_refresh',
                   'revoke_token', 'revoke_session', 'revoke_client', 'rename_client',
                   'invite_identity',
                   'bootstrap_identity_owner',
                   'authorize_identity','authenticate_identity','unlink_identity'})


class BoundAdapter:
    def __init__(self, store, module):
        self.store, self.module = store, module

    def __getattr__(self, name):
        function = getattr(self.module, name)
        if not callable(function) or name.startswith('_'):
            return function

        def invoke(*args, **kwargs):
            if kwargs.get('selected') is not None:
                raise ValueError('legacy JSON target is not a SQL authority')
            parent = _current.get()
            store = self.store
            if parent is not None and parent.connection is not None:
                if parent.factory is not store.factory:
                    raise SqlStorageError('nested Account operation crosses factory boundary')
                store = parent
            with bind(store):
                if name in WRITES:
                    with store.transaction():
                        return function(*args, **kwargs)
                return function(*args, **kwargs)
        return invoke
