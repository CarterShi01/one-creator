"""Strict Schedule ownership conversion, independent of provider jobs."""


def convert(documents):
    if set(documents) != {'ownership'}:
        raise ValueError('Schedule requires exactly one explicit ownership source')
    doc = documents['ownership']
    if (not isinstance(doc,dict) or set(doc) != {'schema_version','own'}
            or doc['schema_version'] != 1 or not isinstance(doc['own'],dict)):
        raise ValueError('invalid Schedule source format')
    rows=[]
    for key,owner in doc['own'].items():
        if (not isinstance(key,str) or not key.startswith('cron:') or not key[5:]
                or key.strip()!=key or not isinstance(owner,str) or not owner or owner.strip()!=owner):
            raise ValueError('invalid Schedule ownership row')
        rows.append({'resource_id':key,'owner':owner})
    return {'oc_schedule_ownership': rows}