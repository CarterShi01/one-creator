"""Team-owned machine rows; native declarations are not stored here.

Each proposal/evidence record retains its structured fields. Versioned snapshots
protect the legacy read/modify/save ports without holding SQL across await.
"""
from contextlib import contextmanager
from contextvars import ContextVar
import copy
import json
import re

from storage.relational import SQLiteRepository, SqlStorageError
from storage.migrations import Migration

KINDS = ('draft', 'run', 'routine', 'promotion', 'taskset', 'acquisition',
         'learning_task', 'learning_batch', 'recommendation', 'suggestion')
LEGACY_SQL = """
CREATE TABLE oc_team_authority (
 id INTEGER PRIMARY KEY CHECK(id=1), state TEXT NOT NULL CHECK(state IN ('verified','active')),
 source_digest TEXT NOT NULL, format_version INTEGER NOT NULL, activated_at TEXT
);
""" + '\n'.join(f"""
CREATE TABLE oc_team_{kind} (
 id TEXT PRIMARY KEY, revision INTEGER NOT NULL CHECK(revision>=1),
 position INTEGER NOT NULL, payload TEXT NOT NULL CHECK(json_valid(payload))
);""" for kind in KINDS)

RECORD_SQL = """
CREATE TABLE oc_team_record (
 kind TEXT NOT NULL CHECK(kind IN ('draft','run','routine','promotion','taskset','acquisition','learning_task','learning_batch','recommendation','suggestion')),
 id TEXT NOT NULL, revision INTEGER NOT NULL CHECK(revision>=1),
 position INTEGER NOT NULL, payload TEXT NOT NULL CHECK(json_valid(payload)),
 PRIMARY KEY(kind,id)
);
""" + '\n'.join(
    f"INSERT INTO oc_team_record(kind,id,revision,position,payload) SELECT '{kind}',id,revision,position,payload FROM oc_team_{kind};"
    for kind in KINDS
) + '\n' + '\n'.join(f"DROP TABLE oc_team_{kind};" for kind in KINDS)

TABLES = ('oc_team_record',)


def schema_contributions():
    return (
        Migration('team.v1', 'team', 1, LEGACY_SQL, ('schedule.v1',)),
        Migration('team.v2', 'team', 2, RECORD_SQL, ('team.v1',)),
    )


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)


class VersionedList(list):
    pass


class VersionedDict(dict):
    pass


class TeamSession:
    """Explicit per-runtime domain UoW shared by acquisition and its Draft writer.

    ContextVar contains only a synchronous active handle, never a global factory.
    Independent apps receive independent sessions; no transaction crosses await.
    """
    def __init__(self, factory):
        self.factory = factory
        self.active = ContextVar('team-unit', default=None)

    @contextmanager
    def transaction(self):
        with self.factory.transaction(connection=self.active.get()) as connection:
            token = self.active.set(connection)
            try:
                yield connection
            finally:
                self.active.reset(token)


class TeamState(SQLiteRepository):
    def __init__(self, *, factory, connection=None, session=None):
        super().__init__(factory=factory, connection=connection)
        self.session = session
        if session is not None and session.factory is not factory:
            raise ValueError('Team session factory mismatch')

    def _read(self):
        return self.factory.read(connection=self.connection or (self.session.active.get() if self.session else None))

    def _write(self):
        if self.connection is not None or self.session is None:
            return super()._write()
        return self.session.transaction()

    def require_active(self, c):
        marker = c.execute('SELECT state FROM oc_team_authority WHERE id=1').fetchone()
        if marker is None or marker[0] != 'active':
            raise SqlStorageError('Team authority is not explicitly activated')

    def load(self, c, kind):
        if kind not in KINDS:
            raise ValueError('unknown Team record kind')
        self.require_active(c)
        return [dict(r) for r in c.execute(
            'SELECT id,revision,position,payload FROM oc_team_record WHERE kind=? ORDER BY position,id',
            (kind,))]

    def replace(self, c, kind, values, key, baseline):
        current = self.load(c, kind)
        if current != baseline:
            raise ValueError('Team state revision conflict; read latest state and retry')
        old = {r['id']: r for r in current}
        seen = set()
        for position, value in enumerate(values):
            identity = str(value[key])
            if not identity or identity in seen:
                raise ValueError('duplicate Team record identity')
            seen.add(identity)
            payload = canonical(value)
            previous = old.get(identity)
            if previous is None:
                c.execute('INSERT INTO oc_team_record(kind,id,revision,position,payload) VALUES (?,?,?,?,?)',
                          (kind, identity, 1, position, payload))
            elif previous['payload'] != payload or previous['position'] != position:
                c.execute('UPDATE oc_team_record SET revision=revision+1,position=?,payload=? WHERE kind=? AND id=?',
                          (position, payload, kind, identity))
        for identity in old.keys() - seen:
            c.execute('DELETE FROM oc_team_record WHERE kind=? AND id=?', (kind, identity))


class SqlDraftRepository(TeamState):
    def rows(self):
        with self._read() as c:
            baseline = self.load(c, 'draft')
        rows = VersionedList(json.loads(r['payload']) for r in baseline)
        rows.baseline = baseline
        rows.factory = self.factory
        return rows

    def save(self, rows):
        if not hasattr(rows, 'baseline') or rows.factory is not self.factory:
            raise ValueError('Team draft save requires a versioned snapshot')
        with self._write() as c:
            self.replace(c, 'draft', rows, 'draft_id', rows.baseline)


class SqlTeamOpsRepository(TeamState):
    def __init__(self, *, factory, connection=None, exports=None, session=None):
        super().__init__(factory=factory, connection=connection, session=session)
        self.exports = exports

    def state(self):
        with self._read() as c:
            baseline = {k: self.load(c, k) for k in ('run', 'routine', 'promotion')}
        value = VersionedDict(schema_version=1,
            runs=[json.loads(r['payload']) for r in baseline['run']],
            routines=[json.loads(r['payload']) for r in baseline['routine']],
            promotions={r['id']: json.loads(r['payload'])['draft_id'] for r in baseline['promotion']})
        value.baseline = baseline
        value.factory = self.factory
        return value

    def save_state(self, value):
        if not hasattr(value, 'baseline') or value.factory is not self.factory:
            raise ValueError('Team ops save requires a versioned snapshot')
        with self._write() as c:
            for kind, rows, key in (
                ('run', value['runs'], 'run_id'), ('routine', value['routines'], 'routine_id'),
                ('promotion', [{'run_id': k, 'draft_id': v} for k, v in value['promotions'].items()], 'run_id')):
                self.replace(c, kind, rows, key, value.baseline[kind])

    def put_taskset(self, taskset_id, value):
        if value.get('taskset_id') != taskset_id:
            raise ValueError('taskset identity mismatch')
        with self._write() as c:
            rows = self.load(c, 'taskset')
            previous = next((r for r in rows if r['id'] == taskset_id), None)
            if previous:
                if previous['payload'] != canonical(value):
                    raise ValueError('reviewed taskset is immutable')
                return
            c.execute('INSERT INTO oc_team_record(kind,id,revision,position,payload) VALUES (\'taskset\',?,1,?,?)',
                      (taskset_id, len(rows), canonical(value)))

    def get_taskset(self, taskset_id):
        with self._read() as c:
            return next((json.loads(r['payload']) for r in self.load(c, 'taskset') if r['id'] == taskset_id), None)

    def list_tasksets(self):
        with self._read() as c:
            return [json.loads(r['payload']) for r in sorted(self.load(c, 'taskset'), key=lambda r: r['id'], reverse=True)]

    def taskset_path(self, taskset_id):
        """SQL -> provider input only; exported JSON is never read as state."""
        if not re.fullmatch(r'tset_[A-Za-z0-9_-]+', taskset_id) or self.exports is None:
            raise ValueError('explicit taskset export capability required')
        value = self.get_taskset(taskset_id)
        if value is None:
            raise KeyError(taskset_id)
        relative = 'sql-exports/tasksets/' + taskset_id + '.json'
        self.exports.write(relative, (canonical(value) + '\n').encode(), mode=0o400)
        return self.exports.root / relative


class SqlAcquisitionRepository(TeamState):
    @staticmethod
    def validate_id(task_id):
        if not re.fullmatch(r'ta_[a-f0-9]{24}', task_id):
            raise ValueError('invalid Team acquisition id')

    def get(self, task_id):
        self.validate_id(task_id)
        with self._read() as c:
            row = next((r for r in self.load(c, 'acquisition') if r['id'] == task_id), None)
            if row is None:
                raise ValueError('团队建设任务不存在')
            return json.loads(row['payload'])

    def list(self):
        with self._read() as c:
            return sorted((json.loads(r['payload']) for r in self.load(c, 'acquisition')),
                          key=lambda r: r['updated_at'], reverse=True)[:100]

    @contextmanager
    def edit(self, task_id, *, create=None):
        self.validate_id(task_id)
        with self._write() as c:
            baseline = self.load(c, 'acquisition')
            values = [json.loads(r['payload']) for r in baseline]
            value = next((r for r in values if r['task_id'] == task_id), None)
            if value is None:
                if create is None:
                    raise ValueError('团队建设任务不存在')
                value = copy.deepcopy(create)
                values.append(value)
            yield value
            if value.get('task_id') != task_id:
                raise ValueError('acquisition identity cannot change')
            self.replace(c, 'acquisition', values, 'task_id', baseline)

    def create_idempotent(self, value, request_key=''):
        self.validate_id(value['task_id'])
        with self._write() as c:
            baseline = self.load(c, 'acquisition')
            values = [json.loads(r['payload']) for r in baseline]
            if request_key:
                previous = next((r for r in values if r.get('request_key') == request_key), None)
                if previous:
                    return previous, False
            if any(r['task_id'] == value['task_id'] for r in values):
                raise ValueError('团队建设任务已存在')
            values.append(value)
            self.replace(c, 'acquisition', values, 'task_id', baseline)
            return copy.deepcopy(value), True


class SqlLearningRepository(TeamState):
    PARTS = (('tasks', 'learning_task', 'task_id'), ('batches', 'learning_batch', 'batch_id'),
             ('recommendations', 'recommendation', 'recommendation_id'))

    def _snapshot(self, c):
        baseline = {kind: self.load(c, kind) for _, kind, _ in self.PARTS}
        return {'schema_version': 1, **{name: [json.loads(r['payload']) for r in baseline[kind]]
                                       for name, kind, _ in self.PARTS}}, baseline

    def read(self):
        with self._read() as c:
            return self._snapshot(c)[0]

    snapshot = read

    @contextmanager
    def edit(self):
        with self._write() as c:
            value, baseline = self._snapshot(c)
            yield value
            for name, kind, key in self.PARTS:
                self.replace(c, kind, value[name], key, baseline[kind])


class SqlSuggestions(TeamState):
    """Latest validated recommendation set, SQL authority; exports are disposable."""
    def read(self, scope='team'):
        with self._read() as c:
            rows = self.load(c, 'suggestion')
            return next((json.loads(r['payload'])['document'] for r in rows if r['id'] == scope), [])

    def write(self, scope, document):
        if scope == 'team':
            from .suggestion_projection import validate
        elif isinstance(scope, str) and scope.startswith('project:'):
            from ..api import project_suggestion_scope, validate_project_suggestions as validate
            if scope != project_suggestion_scope(scope.removeprefix('project:')):
                raise ValueError('invalid suggestion scope')
        else:
            raise ValueError('invalid suggestion scope')
        validate(document)
        with self._write() as c:
            rows = self.load(c, 'suggestion')
            values = [json.loads(r['payload']) for r in rows if r['id'] != scope]
            values.append({'scope': scope, 'document': document})
            self.replace(c, 'suggestion', values, 'scope', rows)
        return 'sql:team-suggestions:' + scope
