"""Strict offline Team conversion. Explicit files only; never scan a live root.

Required source names: drafts, ops, learning; optional acquisition:<id>,
taskset:<id>, suggestions:team, suggestions:project:<slug>. Empty categories
must still be supplied as valid empty documents (or explicit empty deployment).
"""
import re
from .sql_state import TABLES, canonical


def _rows(value, key):
    if not isinstance(value, list):
        raise ValueError('expected record list')
    identities = set()
    for row in value:
        if not isinstance(row, dict) or not isinstance(row.get(key), str) or not row[key]:
            raise ValueError('missing record identity')
        if row[key] in identities:
            raise ValueError('duplicate record identity')
        identities.add(row[key])
    return value


def convert(documents):
    if not {'drafts','ops','learning'} <= documents.keys():
        raise ValueError('explicit drafts/ops/learning sources required')
    result = {t: [] for t in TABLES}
    def add(kind, values, key):
        rows = _rows(values, key)
        table = 'oc_team_record'
        for row in rows:
            if any(old['kind'] == kind and old['id'] == row[key] for old in result[table]):
                raise ValueError('duplicate identity across sources')
            position = sum(1 for old in result[table] if old['kind'] == kind)
            result[table].append(dict(kind=kind, id=row[key], revision=1,
                                     position=position, payload=canonical(row)))
    drafts = _rows(documents['drafts'], 'draft_id')
    for row in drafts:
        if (row.get('status') not in {'pending','approved','dismissed','revision_requested'}
                or not isinstance(row.get('body'), str) or not isinstance(row.get('created_at'), str)):
            raise ValueError('invalid draft state')
    add('draft', drafts, 'draft_id')
    ops = documents['ops']
    if not isinstance(ops, dict) or set(ops) != {'schema_version','runs','routines','promotions'} or ops['schema_version'] != 1:
        raise ValueError('unsupported Team ops schema')
    add('run', ops['runs'], 'run_id')
    add('routine', ops['routines'], 'routine_id')
    if not isinstance(ops['promotions'], dict):
        raise ValueError('invalid promotion map')
    add('promotion', [{'run_id': k, 'draft_id': v} for k,v in ops['promotions'].items()], 'run_id')
    learning = documents['learning']
    if (not isinstance(learning, dict) or set(learning) != {'schema_version','tasks','batches','recommendations'}
            or learning['schema_version'] != 1):
        raise ValueError('unsupported learning schema')
    for name, kind, key in (('tasks','learning_task','task_id'),('batches','learning_batch','batch_id'),
                            ('recommendations','recommendation','recommendation_id')):
        add(kind, learning[name], key)
    task_ids = {r['task_id'] for r in learning['tasks']}
    if any(r.get('task_id') not in task_ids for r in learning['batches'] + learning['recommendations']):
        raise ValueError('orphan learning record')
    for name, document in sorted(documents.items()):
        if name in {'drafts','ops','learning'}:
            continue
        if name.startswith('acquisition:'):
            identity = name.removeprefix('acquisition:')
            if (not re.fullmatch(r'ta_[a-f0-9]{24}', identity) or not isinstance(document, dict)
                    or document.get('task_id') != identity or document.get('schema_version') not in {1,2,3}
                    or type(document.get('revision',1)) is not int or document.get('revision',1) < 1
                    or not isinstance(document.get('updated_at'), str)):
                raise ValueError('invalid acquisition')
            add('acquisition', [document], 'task_id')
        elif name.startswith('taskset:'):
            identity = name.removeprefix('taskset:')
            if (not re.fullmatch(r'tset_[A-Za-z0-9_-]+', identity) or not isinstance(document, dict)
                    or document.get('taskset_id') != identity or document.get('format') != 'skillopt_sleep.tasks.v1'
                    or document.get('reviewed') is not True):
                raise ValueError('invalid reviewed taskset')
            from ..domain import reviewed_taskset
            reviewed_taskset(skill=document.get('skill'), tasks=document.get('tasks'), reviewed=True)
            add('taskset', [document], 'taskset_id')
        elif name.startswith('suggestions:'):
            scope = name.removeprefix('suggestions:')
            if scope == 'team':
                from .suggestion_projection import validate
            elif scope.startswith('project:'):
                from ..api import project_suggestion_scope, validate_project_suggestions as validate
                if scope != project_suggestion_scope(scope.removeprefix('project:')):
                    raise ValueError('invalid suggestion scope')
            else:
                raise ValueError('invalid suggestion scope')
            add('suggestion', [{'scope':scope, 'document':validate(document)}], 'scope')
        else:
            raise ValueError('unknown Team source')
    tasksets = {r['id'] for r in result['oc_team_record'] if r['kind'] == 'taskset'}
    if any(r.get('taskset_id') and r['taskset_id'] not in tasksets for r in ops['runs'] + ops['routines']):
        raise ValueError('missing taskset reference')
    draft_ids = {r['draft_id'] for r in drafts}
    if any(not isinstance(v, str) or v not in draft_ids for v in ops['promotions'].values()):
        raise ValueError('missing promotion draft reference')
    request_keys = set()
    for row in (r for r in result['oc_team_record'] if r['kind'] == 'acquisition'):
        import json
        value = json.loads(row['payload'])
        key = value.get('request_key')
        if key and key in request_keys:
            raise ValueError('duplicate acquisition request key')
        if key:
            request_keys.add(key)
        if any(identity not in draft_ids for identity in value.get('draft_ids', [])):
            raise ValueError('missing acquisition draft reference')
    return result
