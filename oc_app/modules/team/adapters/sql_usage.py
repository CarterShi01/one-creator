"""OC event/cursor authority. Source scope is assigned by the composition owner.

Pull counters use a CAS generation read BEFORE fetching; concurrent/stale fetches
cannot look like counter resets. Stable event keys are scoped to their source.
Pushes without producer IDs receive receipt UUIDs: retries may duplicate, and
failed pushes are explicitly lost (no durable upstream spool is promised).
"""
import json
import logging
import time
import uuid

from storage.migrations import Migration
from storage.relational import SQLiteRepository, SqlStorageError
from ..domain.usage import aggregate_usage, usage_event

LOG = logging.getLogger(__name__)
SQL = """
CREATE TABLE oc_usage_authority (
 id INTEGER PRIMARY KEY CHECK(id=1), state TEXT NOT NULL CHECK(state IN ('verified','active')),
 source_digest TEXT NOT NULL, format_version INTEGER NOT NULL, activated_at TEXT
);
CREATE TABLE oc_usage_event (
 source TEXT NOT NULL, event_key TEXT NOT NULL, ts INTEGER NOT NULL,
 ingested_at INTEGER NOT NULL, name TEXT NOT NULL CHECK(length(name)>0),
 kind TEXT, hand TEXT, user TEXT, outcome TEXT,
 count INTEGER NOT NULL CHECK(count>0), envelope TEXT NOT NULL CHECK(json_valid(envelope)),
 PRIMARY KEY(source,event_key)
);
CREATE INDEX oc_usage_event_time ON oc_usage_event(ts,source,event_key);
CREATE TABLE oc_usage_cursor (
 source TEXT PRIMARY KEY, revision INTEGER NOT NULL CHECK(revision>=1),
 position TEXT NOT NULL CHECK(json_valid(position))
);
CREATE TABLE oc_usage_status (
 id TEXT PRIMARY KEY, at REAL NOT NULL, payload TEXT NOT NULL CHECK(json_valid(payload))
);
"""
TABLES = ('oc_usage_event', 'oc_usage_cursor', 'oc_usage_status')


def schema_contributions():
    return (Migration('usage.v1', 'usage', 1, SQL, ('team.v1',)),)


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)


def event_row(source, event_key, event, *, ingested_at=None):
    if not isinstance(source, str) or not source or not isinstance(event_key, str) or not event_key:
        raise ValueError('explicit source scope and event identity required')
    if (not isinstance(event, dict) or set(event) - {'ts','name','kind','hand','user','outcome','count'}
            or not isinstance(event.get('name'), str) or not event['name'].strip()
            or type(event.get('ts')) is not int or event['ts'] < 0
            or type(event.get('count', 1)) is not int or event.get('count', 1) <= 0
            or any(not isinstance(event[k], str) for k in ('kind','hand','user','outcome') if k in event)):
        raise ValueError('invalid usage metadata envelope')
    return dict(source=source, event_key=event_key, ts=event['ts'],
        ingested_at=int(time.time()) if ingested_at is None else ingested_at,
        name=event['name'], kind=event.get('kind'), hand=event.get('hand'),
        user=event.get('user'), outcome=event.get('outcome'), count=event.get('count', 1),
        envelope=canonical(event))


class UsageStore(SQLiteRepository):
    def __init__(self, *, factory, connection=None, role_counts=None):
        super().__init__(factory=factory, connection=connection)
        self.role_counts = role_counts

    def require_active(self, c):
        row = c.execute('SELECT state FROM oc_usage_authority WHERE id=1').fetchone()
        if row is None or row[0] != 'active':
            raise SqlStorageError('Usage authority is not explicitly activated')

    @staticmethod
    def warning(*, replayable=False):
        LOG.error('usage persistence gap: %s; payload suppressed',
                  'cursor retained; retry source' if replayable else 'push lost; no exactly-once guarantee')

    def _insert(self, c, source, key, event):
        row = event_row(source, key, event)
        old = c.execute('SELECT envelope FROM oc_usage_event WHERE source=? AND event_key=?',
                        (source, key)).fetchone()
        if old:
            if old[0] != row['envelope']:
                raise ValueError('usage event identity conflict')
            return False
        c.execute('INSERT INTO oc_usage_event VALUES (?,?,?,?,?,?,?,?,?,?,?)', tuple(row.values()))
        return True

    def append(self, event, *, source, event_key):
        with self._write() as c:
            self.require_active(c)
            return self._insert(c, source, event_key, event)

    def record(self, name, kind=None, hand=None, outcome=None, ts=None, count=1,
               user=None, *, source='oc-push', event_key=None):
        try:
            event = usage_event(name=name, now=int(time.time() if ts is None else ts),
                                kind=kind, hand=hand, outcome=outcome, count=count, user=user)
            if event is None:
                return False
            self.append(event, source=source, event_key=event_key or 'receipt:' + uuid.uuid4().hex)
            return True
        except Exception:
            self.warning()
            return False

    def read_events(self, since_ts=None, kinds=None, *, after=None, limit=None):
        clauses, args = [], []
        if since_ts is not None:
            clauses.append('ts>=?'); args.append(int(since_ts))
        if kinds is not None:
            kinds = sorted(kinds)
            if not kinds:
                return []
            clauses.append('kind IN (' + ','.join('?' for _ in kinds) + ')'); args.extend(kinds)
        if after is not None:
            clauses.append('(ts,source,event_key)>(?,?,?)'); args.extend(after)
        sql = 'SELECT envelope FROM oc_usage_event'
        if clauses:
            sql += ' WHERE ' + ' AND '.join(clauses)
        sql += ' ORDER BY ts,source,event_key'
        if limit is not None:
            if type(limit) is not int or limit < 1:
                raise ValueError('positive page size required')
            sql += ' LIMIT ?'; args.append(limit)
        with self._read() as c:
            self.require_active(c)
            return [json.loads(row[0]) for row in c.execute(sql, args)]

    def page(self, *, after=None, limit=100):
        if type(limit) is not int or not 1 <= limit <= 10000:
            raise ValueError('invalid page size')
        with self._read() as c:
            self.require_active(c)
            query = 'SELECT ts,source,event_key,envelope FROM oc_usage_event'
            args = []
            if after is not None:
                query += ' WHERE (ts,source,event_key)>(?,?,?)'; args.extend(after)
            rows = c.execute(query + ' ORDER BY ts,source,event_key LIMIT ?', [*args, limit]).fetchall()
            return {'events': [json.loads(r['envelope']) for r in rows],
                    'next': tuple(rows[-1][:3]) if rows else None}

    def usage_counts(self, kinds=None):
        return aggregate_usage(self.read_events(kinds=kinds), kinds=kinds)

    def of(self, kind, name=None):
        if kind == 'role':
            try:
                counts = self.role_counts() if self.role_counts else None
            except Exception:
                counts = None
            return counts if name is None else (None if counts is None else counts.get(name, 0))
        counts = self.usage_counts(kinds={kind})
        return counts if name is None else counts.get(name, 0)

    def cursor(self, source):
        with self._read() as c:
            self.require_active(c)
            row = c.execute('SELECT revision,position FROM oc_usage_cursor WHERE source=?', (source,)).fetchone()
            return (row[0], json.loads(row[1])) if row else (0, {})

    def _advance(self, c, source, expected_revision, position):
        if expected_revision == 0:
            c.execute('INSERT INTO oc_usage_cursor VALUES (?,1,?)', (source, canonical(position)))
        else:
            result = c.execute('UPDATE oc_usage_cursor SET revision=revision+1,position=? WHERE source=? AND revision=?',
                               (canonical(position), source, expected_revision))
            if result.rowcount != 1:
                raise ValueError('collector cursor revision conflict')

    def commit_page(self, *, source, expected_revision, position, events):
        """Explicit replayable page: [(source_event_id, metadata)] + OC cursor."""
        with self._write() as c:
            self.require_active(c)
            row = c.execute('SELECT revision FROM oc_usage_cursor WHERE source=?', (source,)).fetchone()
            if (row[0] if row else 0) != expected_revision:
                raise ValueError('collector cursor revision conflict')
            inserted = sum(self._insert(c, source, key, event) for key, event in events)
            self._advance(c, source, expected_revision, position)
            return inserted

    def counters(self, *, source, observed, current, kind, hand, name_for_key=lambda key: key):
        revision, last = observed
        if any(not isinstance(k, str) or type(v) is not int or v < 0 for k, v in current.items()):
            raise ValueError('invalid source counters')
        deltas, events = {}, []
        now = int(time.time())
        for key, total in current.items():
            previous = last.get(key, 0)
            delta = total - previous if total >= previous else total
            if delta > 0:
                deltas[key] = delta
                events.append((canonical(['counter', revision + 1, key]),
                    usage_event(name=name_for_key(key), now=now, kind=kind, hand=hand, count=delta)))
        # Preserve absent series, so a partial successful scrape cannot reset them.
        self.commit_page(source=source, expected_revision=revision, position={**last, **current}, events=events)
        return deltas

    def write_state(self, results):
        with self._write() as c:
            self.require_active(c)
            c.execute("INSERT INTO oc_usage_status VALUES ('sweep',?,?) ON CONFLICT(id) DO UPDATE SET at=excluded.at,payload=excluded.payload",
                      (time.time(), canonical(results)))
        return 'sql:usage:sweep'

    def read_state(self):
        with self._read() as c:
            self.require_active(c)
            row = c.execute("SELECT at,payload FROM oc_usage_status WHERE id='sweep'").fetchone()
            return (json.loads(row[1]), row[0]) if row else (None, 0.0)

    def main(self, argv=None):
        import argparse
        import sys
        argv = list(sys.argv[1:] if argv is None else argv)
        if argv == ['--selftest']:
            from .usage import _selftest
            return _selftest()
        parser = argparse.ArgumentParser(description='SQL Usage; queries never collect')
        parser.add_argument('operation', choices=('counts', 'events', 'state', 'record'))
        parser.add_argument('--name'); parser.add_argument('--kind'); parser.add_argument('--hand')
        parser.add_argument('--outcome'); parser.add_argument('--source', default='oc-cli')
        parser.add_argument('--event-key')
        args = parser.parse_args(argv)
        if args.operation == 'record':
            return 0 if self.record(args.name, kind=args.kind, hand=args.hand, outcome=args.outcome,
                                    source=args.source, event_key=args.event_key) else 1
        result = {'counts': self.usage_counts, 'events': self.read_events, 'state': self.read_state}[args.operation]()
        print(json.dumps(result, ensure_ascii=False))
        return 0