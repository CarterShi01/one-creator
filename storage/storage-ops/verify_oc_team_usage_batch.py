#!/usr/bin/env python3
"""P3b local regression, no real home/provider data; waits for every child."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

REPO=Path(__file__).resolve().parents[2]


def main():
    cases=[('p3b-contracts',[str(REPO/'storage/storage-ops/selftest_team_usage.py')]),
           ('suggestions',[str(REPO/'storage/storage-ops/selftest_suggestion_writers.py')])]
    cases.extend((name,['-m','oc_app.tests.'+name]) for name in (
        'check_team_drafts','check_team_ops','check_team_acquisition','check_team_learning',
        'check_team_domain','check_team_assignment','check_team_selectors','check_operational_hosts',
        'check_hermes_provider_boundary','check_resident_hermes_topology'))
    cases.extend((name,['-m','oc_app.modules.team.adapters.'+name,'--selftest'])
                 for name in ('usage','gateway_usage','hermes_usage','otel_usage','usage_sweep'))
    failed=[]
    with tempfile.TemporaryDirectory(prefix='oc-team-usage-batch-',dir='/tmp') as tmp:
        env={k:v for k,v in os.environ.items() if not k.startswith(('OC_','HERMES_','PREFECT_'))}
        env.update(HOME=tmp,OC_STORAGE_ROOT=tmp,OC_PLATFORM_ROOT=tmp+'/platform',
                   PYTHONPATH=str(REPO),PYTHONDONTWRITEBYTECODE='1',TMPDIR='/tmp',
                   PREFECT_SERVER_ANALYTICS_ENABLED='false',OC_TEST_STARTUP_TIMEOUT='90')
        for name,args in cases:
            result=subprocess.run([sys.executable,'-B',*args],cwd=REPO,env=env,
                text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
            print(('FAIL ' if result.returncode else 'PASS ')+name,flush=True)
            if result.returncode or name=='p3b-contracts':print(result.stdout,flush=True)
            if result.returncode:failed.append(name)
    print(f'TEAM_USAGE TOTAL {len(cases)} PASSED {len(cases)-len(failed)} FAILED {len(failed)}',flush=True)
    return int(bool(failed))


if __name__=='__main__':raise SystemExit(main())