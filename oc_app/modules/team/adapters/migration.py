"""Strict offline Team conversion. Explicit files only; never scan a live root.

Required source name: drafts; optional suggestions:team,
suggestions:project:<slug>. Empty categories must still be supplied as valid
empty documents (or explicit empty deployment). The retired sources ops,
learning, taskset:<id> and acquisition:<id> (SkillOpt runs, routines, tasksets,
the old learning records and capability-construction records, removed in
2026-11) are accepted and not imported.
"""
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
    if 'drafts' not in documents:
        raise ValueError('explicit drafts source required')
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
    for name, document in sorted(documents.items()):
        if name in {'drafts','ops','learning'} or name.startswith(('taskset:', 'acquisition:')):
            continue
        if name.startswith('suggestions:'):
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
    return result
