"""Strict offline Team conversion. Explicit files only; never scan a live root.

Required source name: drafts. Empty categories must still be supplied as valid
empty documents (or explicit empty deployment). The retired sources ops,
learning, taskset:<id>, acquisition:<id> and suggestions:<scope> (SkillOpt runs,
routines, tasksets, the old learning records, capability-construction records
and suggestion sets, removed in 2026-11) are accepted and not imported.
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
    for name in sorted(documents):
        if (name in {'drafts','ops','learning'}
                or name.startswith(('taskset:', 'acquisition:', 'suggestions:'))):
            continue
        raise ValueError('unknown Team source')
    return result
