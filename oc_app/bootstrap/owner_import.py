"""Explicit per-owner plan/apply/verify/activate; never called on service startup.

The operator supplies frozen source files and an initialized target factory.
No file is deleted/renamed or made writable. Receipts contain no row identities,
credential digests or payloads. The source digest is an opaque whole-input hash.
"""
from __future__ import annotations
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
import hashlib
import hmac
import json
import os
from pathlib import Path
import stat

from storage.relational import SqlStorageError

VERSION = 1


@contextmanager
def _opened_regular(selected: Path, *, require_owner: bool = False):
    """Open one reviewed file without following a platform path indirection."""
    if os.name == "nt":
        from storage.providers.local.windows_files import inspect_windows_file

        before = inspect_windows_file(selected)
        descriptor = os.open(selected, os.O_RDONLY | getattr(os, "O_BINARY", 0))
        try:
            opened = os.fstat(descriptor)
            identity = (before.st_dev, before.st_ino)
            if (
                not stat.S_ISREG(opened.st_mode)
                or opened.st_nlink != 1
                or (opened.st_dev, opened.st_ino) != identity
            ):
                raise ValueError("source is not a stable regular file")
            yield descriptor, opened
            current = inspect_windows_file(selected)
            if (current.st_dev, current.st_ino) != identity:
                raise ValueError("source path changed while open")
        finally:
            os.close(descriptor)
        return

    from storage.adapters.filesystem import DirectoryBoundary

    with DirectoryBoundary(selected.parent).open_dir() as parent:
        descriptor = os.open(
            selected.name,
            os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
            dir_fd=parent,
        )
        try:
            opened = os.fstat(descriptor)
            if not stat.S_ISREG(opened.st_mode):
                raise ValueError("source is not a regular file")
            if require_owner and opened.st_uid != os.geteuid():
                raise ValueError("Account import requires owned regular database files")
            yield descriptor, opened
        finally:
            os.close(descriptor)


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',',':'),allow_nan=False)


def fingerprint(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def strict_json(data):
    def pairs(items):
        result={}
        for k,v in items:
            if k in result: raise ValueError('duplicate JSON key')
            result[k]=v
        return result
    def bad_constant(_value):
        raise ValueError('invalid JSON constant')
    try:
        return json.loads(data, object_pairs_hook=pairs,parse_constant=bad_constant)
    except (ValueError,UnicodeError):
        raise ValueError('invalid source JSON (content suppressed)') from None


def owner_contract(dataset):
    if dataset == 'account':
        from oc_app.modules.account.adapters.migration import convert
        tables=('oc_account_user','oc_account_credential','oc_account_device')
    elif dataset == 'schedule':
        from oc_app.modules.schedule.adapters.migration import convert
        tables=('oc_schedule_ownership',)
    elif dataset == 'team':
        from oc_app.modules.team.adapters.migration import convert
        from oc_app.modules.team.adapters.sql_state import TABLES as tables
    elif dataset == 'usage':
        from oc_app.modules.team.adapters.usage_migration import convert
        from oc_app.modules.team.adapters.sql_usage import TABLES as tables
    else:
        raise ValueError('unknown owner dataset')
    return convert,tables,'oc_'+dataset+'_authority'


@dataclass(frozen=True)
class ImportPlan:
    dataset: str
    sources: dict = field(repr=False)
    source_digest: str
    target_digest: str = field(repr=False)
    database: str = field(repr=False)
    schema_digest: str
    counts: dict
    empty: bool = False

    @property
    def digest(self):
        return fingerprint([self.dataset,self.source_digest,self.target_digest,self.database,
                            self.schema_digest,self.empty,VERSION])

    def receipt(self):
        return {'dataset':self.dataset,'format_version':VERSION,'source_digest':self.source_digest,
                'plan_digest':self.digest,'counts':self.counts,'empty_initialization':self.empty}


def source_data(dataset, sources, *, empty=False):
    convert,tables,_ = owner_contract(dataset)
    if empty:
        if sources: raise ValueError('empty init cannot also supply sources')
        return {t:[] for t in tables}, fingerprint([dataset,'explicit-empty',VERSION])
    if not sources: raise ValueError('explicit source paths required; missing is not empty')
    documents, hashes = {}, {}
    usage_files = set()
    for name,path in sorted(sources.items()):
        selected=Path(path)
        if not selected.is_absolute() or selected.is_symlink():
            raise ValueError('source must be explicit absolute regular file, not a symlink')
        # No lock-file creation: frozen sources must remain usable on ro media.
        with _opened_regular(selected) as (fd, before):
            if dataset == 'usage' and name.startswith('events:'):
                identity = (before.st_dev, before.st_ino)
                if identity in usage_files:
                    raise ValueError('same frozen event file declared more than once')
                usage_files.add(identity)
            if before.st_size>64*1024*1024:raise ValueError('source exceeds reviewed import size budget')
            with os.fdopen(fd,'rb',closefd=False) as stream:data=stream.read(64*1024*1024+1)
            after=os.fstat(fd)
            if (before.st_ino,before.st_size,before.st_mtime_ns)!=(after.st_ino,after.st_size,after.st_mtime_ns):
                raise ValueError('source changed while reading')
        hashes[name]=hashlib.sha256(data).hexdigest()
        if dataset == 'usage':
            from oc_app.modules.team.adapters.usage_migration import decode
            documents[name]=decode(name,data,hashes[name],strict_json)
        else:
            documents[name]=strict_json(data)
    try:
        rows=convert(documents)
    except (KeyError,TypeError,ValueError,RuntimeError):
        raise ValueError('source validation failed (sensitive data suppressed)') from None
    return rows,fingerprint([dataset,VERSION,hashes])


def snapshot(connection,tables):
    return {t:[dict(row) for row in connection.execute(f'SELECT * FROM {t} ORDER BY rowid')] for t in tables}


def normalized(rows):
    return {t: sorted(values,key=canonical) for t,values in rows.items()}


def equal(a,b):
    return hmac.compare_digest(fingerprint(normalized(a)),fingerprint(normalized(b)))


def schema_digest(factory):
    return fingerprint([m.identity() for m in factory.registry.migrations])


def plan(*, dataset, sources, factory, empty=False):
    rows,digest=source_data(dataset,sources,empty=empty)
    _,tables,authority=owner_contract(dataset)
    with factory.read() as connection:
        existing=snapshot(connection,tables)
        marker=connection.execute(f'SELECT * FROM {authority} WHERE id=1').fetchone()
        if marker is not None and marker['source_digest'] != digest:
            raise ValueError('authority already belongs to another import')
        # Nonempty targets must match every field, no automatic append or overwrite.
        if any(existing.values()) and not equal(rows,existing):
            raise ValueError('nonempty target does not exactly match source')
    return ImportPlan(dataset,dict(sources),digest,fingerprint(normalized(existing)),
                      str(factory.path),schema_digest(factory),{t:len(v) for t,v in rows.items()},empty)


def checked_source(plan,factory):
    if str(factory.path)!=plan.database or schema_digest(factory)!=plan.schema_digest:
        raise ValueError('target factory/schema changed')
    rows,digest=source_data(plan.dataset,plan.sources,empty=plan.empty)
    if not hmac.compare_digest(digest,plan.source_digest): raise ValueError('source drift')
    return rows


from storage.recovery_locks import database_maintenance


@database_maintenance
def apply(plan, *, factory, approved_plan_digest):
    if not hmac.compare_digest(plan.digest,approved_plan_digest): raise ValueError('unapproved plan')
    rows=checked_source(plan,factory)
    if plan.dataset == 'account':
        # Explicit owner import is the permission cutover, never a verifier write.
        # SQLite creates future sidecars with the database's permissions.
        for selected in (factory.path,Path(str(factory.path)+'-wal'),Path(str(factory.path)+'-shm')):
            try:
                with _opened_regular(selected, require_owner=True) as (descriptor, _facts):
                    if os.name != "nt":
                        os.fchmod(descriptor,0o600)
            except FileNotFoundError:
                if selected==factory.path:raise
                continue
    _,tables,authority=owner_contract(plan.dataset)
    with factory.uow() as unit:
        c=unit.connection
        existing=snapshot(c,tables)
        marker=c.execute(f'SELECT * FROM {authority} WHERE id=1').fetchone()
        if marker:
            if marker['source_digest']!=plan.source_digest or not equal(existing,rows):
                raise ValueError('import identity/target conflict')
        else:
            if fingerprint(normalized(existing)) != plan.target_digest:
                raise ValueError('target drift; re-plan required')
            if not equal(existing,rows):
                if any(existing.values()): raise ValueError('nonempty target conflict')
                for table in tables:
                    for row in rows[table]:
                        cols=tuple(row)
                        c.execute(f'INSERT INTO {table} ({",".join(cols)}) VALUES '
                                  f'({",".join("?" for _ in cols)})',tuple(row.values()))
            if not equal(snapshot(c,tables),rows): raise ValueError('import equivalence failure')
            c.execute(f'INSERT INTO {authority} VALUES (1,?,?,?,NULL)',('verified',plan.source_digest,VERSION))
        unit.commit()
    return {**plan.receipt(),'status':'verified-not-activated'}


def verify(plan, *, factory):
    rows=checked_source(plan,factory)
    _,tables,authority=owner_contract(plan.dataset)
    with factory.read() as c:
        marker=c.execute(f'SELECT * FROM {authority} WHERE id=1').fetchone()
        if marker is None or marker['source_digest']!=plan.source_digest or not equal(snapshot(c,tables),rows):
            raise ValueError('owner equivalence verification failed')
        if plan.dataset == 'usage':
            from oc_app.modules.team.adapters.usage_migration import totals
            if totals(snapshot(c,tables)['oc_usage_event']) != totals(rows['oc_usage_event']):
                raise ValueError('usage source/owner/hour totals mismatch')
    return {**plan.receipt(),'status':'equivalent'}


@database_maintenance
def activate(plan, *, factory, approved_plan_digest, writers_frozen=False):
    if not writers_frozen or not hmac.compare_digest(plan.digest,approved_plan_digest):
        raise ValueError('activation requires approved plan and frozen old writers')
    rows=checked_source(plan,factory)
    _,tables,authority=owner_contract(plan.dataset)
    with factory.uow() as unit:
        c=unit.connection
        marker=c.execute(f'SELECT * FROM {authority} WHERE id=1').fetchone()
        if marker is None or marker['source_digest']!=plan.source_digest or not equal(snapshot(c,tables),rows):
            raise ValueError('activation requires verified unchanged data')
        c.execute(f'UPDATE {authority} SET state=\'active\', activated_at=COALESCE(activated_at,?) WHERE id=1',
                  (datetime.now(timezone.utc).isoformat(),))
        unit.commit()
    return {**plan.receipt(),'status':'active','legacy_source':'retain-readonly-quarantine'}


def initialize_empty(*, dataset, factory):
    """Explicit fresh-deployment/test action; never part of runtime construction."""
    p=plan(dataset=dataset,sources={},factory=factory,empty=True)
    apply(p,factory=factory,approved_plan_digest=p.digest)
    activate(p,factory=factory,approved_plan_digest=p.digest,writers_frozen=True)
    return p
