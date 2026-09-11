"""OC ownership only; no provider jobs or legacy file fallback."""
from storage.relational import SQLiteRepository, SqlStorageError
from storage.migrations import Migration

SQL = """
CREATE TABLE oc_schedule_authority (
 id INTEGER PRIMARY KEY CHECK(id=1), state TEXT NOT NULL CHECK(state IN ('verified','active')),
 source_digest TEXT NOT NULL, format_version INTEGER NOT NULL, activated_at TEXT
);
CREATE TABLE oc_schedule_ownership (
 resource_id TEXT PRIMARY KEY, owner TEXT NOT NULL CHECK(length(owner)>0)
);
"""


def schema_contributions():
    return (Migration('schedule.v1', 'schedule', 1, SQL, ('account.v1',)),)


def _key(job_id):
    value = str(job_id or '').strip()
    if not value:
        raise ValueError('schedule job id is required')
    return 'cron:' + value


class SqlScheduleOwnership(SQLiteRepository):
    def require_active(self, connection):
        row = connection.execute('SELECT state FROM oc_schedule_authority WHERE id=1').fetchone()
        if row is None or row[0] != 'active':
            raise SqlStorageError('Schedule authority is not explicitly activated')

    def owner_of(self, job_id):
        with self._read() as connection:
            self.require_active(connection)
            row = connection.execute('SELECT owner FROM oc_schedule_ownership WHERE resource_id=?',
                                     (_key(job_id),)).fetchone()
            return row[0] if row else None

    def owned_by(self, job_id, principal_id):
        return self.owner_of(job_id) == str(principal_id or '')

    def claim(self, job_id, principal_id):
        owner = str(principal_id or '').strip()
        if not owner:
            raise ValueError('schedule job owner is required')
        key = _key(job_id)
        with self._write() as connection:
            self.require_active(connection)
            old = connection.execute('SELECT owner FROM oc_schedule_ownership WHERE resource_id=?',
                                     (key,)).fetchone()
            if old:
                if old[0] != owner:
                    raise PermissionError('schedule owner conflict')
                return
            connection.execute('INSERT INTO oc_schedule_ownership VALUES (?,?)', (key, owner))

    def release(self, job_id, *, expected_owner=None):
        with self._write() as connection:
            self.require_active(connection)
            if expected_owner is None:
                connection.execute('DELETE FROM oc_schedule_ownership WHERE resource_id=?', (_key(job_id),))
            else:
                connection.execute('DELETE FROM oc_schedule_ownership WHERE resource_id=? AND owner=?',
                                   (_key(job_id), expected_owner))
