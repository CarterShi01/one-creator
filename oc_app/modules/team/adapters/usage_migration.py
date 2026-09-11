"""Frozen JSONL identity = declared source + file digest + physical line position.

No hash-based merging with runtime events. A required cutover document records
the operator's overlap reconciliation and OC cursor source mapping. This does
not attest that the operator actually stopped external writers or took backups.
"""
from .sql_usage import TABLES, event_row, canonical


def decode(name, data, digest, strict_json):
    if not name.startswith('events:'):
        return strict_json(data)
    if data and not data.endswith(b'\n'):
        raise ValueError('unterminated JSONL tail; frozen source must be repaired explicitly')
    rows = []
    source = 'legacy:' + name.removeprefix('events:') + ':' + digest
    if not name.removeprefix('events:'):
        raise ValueError('explicit historical source identity required')
    for position, line in enumerate(data.splitlines(), 1):
        if not line.strip():
            raise ValueError('blank JSONL record')
        rows.append(event_row(source, str(position), strict_json(line), ingested_at=0))
    return rows


def convert(documents):
    cutover = documents.get('cutover')
    if (not isinstance(cutover, dict) or set(cutover) != {'overlap_reconciled','cursor_scopes'}
            or cutover['overlap_reconciled'] is not True or not isinstance(cutover['cursor_scopes'], list)
            or any(not isinstance(s, str) or not s for s in cutover['cursor_scopes'])
            or len(set(cutover['cursor_scopes'])) != len(cutover['cursor_scopes'])):
        raise ValueError('explicit overlap reconciliation and cursor mapping required')
    if not any(k.startswith('events:') for k in documents):
        raise ValueError('explicit frozen JSONL source required')
    result = {t: [] for t in TABLES}
    scopes = []
    for name, value in sorted(documents.items()):
        if name == 'cutover':
            continue
        if name.startswith('events:'):
            result['oc_usage_event'].extend(value)
        elif name.startswith('cursor:'):
            scope = name.removeprefix('cursor:')
            if not scope or not isinstance(value, dict) or any(type(v) is not int or v < 0 for v in value.values()):
                raise ValueError('invalid OC counter cursor')
            scopes.append(scope)
            result['oc_usage_cursor'].append(dict(source=scope,revision=1,position=canonical(value)))
        elif name == 'sweep':
            if (not isinstance(value, dict) or set(value) != {'at','results'}
                    or type(value['at']) not in {int,float} or value['at'] < 0 or not isinstance(value['results'],dict)):
                raise ValueError('invalid sweep status')
            result['oc_usage_status'].append(dict(id='sweep', at=float(value['at']), payload=canonical(value['results'])))
        else:
            raise ValueError('unknown Usage source')
    if set(scopes) != set(cutover['cursor_scopes']):
        raise ValueError('cursor source set mismatch')
    identities = [(r['source'], r['event_key']) for r in result['oc_usage_event']]
    if len(set(identities)) != len(identities):
        raise ValueError('duplicate imported event identity')
    return result


def totals(rows):
    """Internal equivalence by actual owner/source/hour, never exposed as raw IDs."""
    result = {}
    for row in rows:
        key = (row['source'], row['user'], row['ts'] // 3600)
        count, amount = result.get(key, (0,0))
        result[key] = (count+1, amount+row['count'])
    return result