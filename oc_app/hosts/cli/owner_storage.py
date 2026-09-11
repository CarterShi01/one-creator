"""Offline owner import CLI. Default is read-only plan; no implicit schema init."""
import argparse
from dataclasses import asdict
import json
from pathlib import Path

from oc_app.bootstrap import owner_import as migration
from oc_app.bootstrap.storage import storage_runtime


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('operation',nargs='?',default='plan',choices=('plan','apply','verify','activate'))
    parser.add_argument('--dataset',required=True,choices=('account','schedule','team','usage'))
    parser.add_argument('--database',required=True,type=Path)
    parser.add_argument('--source',action='append',default=[],metavar='NAME=ABSOLUTE_PATH')
    parser.add_argument('--empty',action='store_true',help='Explicit new deployment; no source files')
    parser.add_argument('--plan-file',type=Path,help='Protected plan artifact: create exclusively on plan, read otherwise')
    parser.add_argument('--approved-plan-digest')
    parser.add_argument('--writers-frozen',action='store_true')
    args=parser.parse_args(argv)
    factory=storage_runtime(args.database).relational
    try:
        if args.operation=='plan':
            sources={}
            for entry in args.source:
                name,sep,path=entry.partition('=')
                if not sep or name in sources: raise ValueError('invalid/duplicate source name')
                sources[name]=path
            p=migration.plan(dataset=args.dataset,sources=sources,factory=factory,empty=args.empty)
            if args.plan_file:
                import os
                fd=os.open(args.plan_file,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
                with os.fdopen(fd,'w',encoding='utf-8') as f:
                    json.dump(asdict(p),f,sort_keys=True); f.flush(); os.fsync(f.fileno())
            result={**p.receipt(),'status':'plan-only','requires':'backup, freeze writers, apply, verify, activate'}
        else:
            if not args.plan_file or args.source or args.empty:
                raise ValueError('use the reviewed plan artifact, not replacement source flags')
            p=migration.ImportPlan(**migration.strict_json(args.plan_file.read_bytes()))
            if p.dataset!=args.dataset: raise ValueError('dataset mismatch')
            if args.operation=='verify':
                result=migration.verify(p,factory=factory)
            else:
                if not args.approved_plan_digest: raise ValueError('approved plan digest required')
                facts=dict(factory=factory,approved_plan_digest=args.approved_plan_digest)
                if args.operation=='activate': facts['writers_frozen']=args.writers_frozen
                result=getattr(migration,args.operation)(p,**facts)
        print(json.dumps(result,ensure_ascii=False,sort_keys=True))
        return 0
    except Exception:
        # Driver/parse errors can include sensitive row values; do not print causes.
        print(json.dumps({'ok':False,'error':'owner migration refused; source/target/approval validation failed'}))
        return 1


if __name__=='__main__':
    raise SystemExit(main())