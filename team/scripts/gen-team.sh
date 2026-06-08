#!/usr/bin/env bash
# 从 profiles/*/agent-card.json 生成 TEAM.md(按 division 分组的全景;勿手编)。无副作用。
set -euo pipefail; cd "$(dirname "${BASH_SOURCE[0]}")/.."
python3 - <<'PY'
import json, glob, os
from collections import defaultdict
DIV_ORDER=['leadership','engineering','product','design','data','domain','gtm-marketing','gtm-sales','ops-finance','ops-support','strategy']
rows=defaultdict(list)
for f in sorted(glob.glob('profiles/*/agent-card.json')):
    c=json.load(open(f,encoding='utf-8')); x=c.get('x-oc',{})
    rows[x.get('division','?')].append((x.get('role',''),x.get('tier',''),x.get('autonomy',''),x.get('does',''),
        ', '.join(s['name'] for s in c.get('skills',[])),
        ', '.join((x.get('toolsets') or [])+[f"mcp:{m}" for m in (x.get('mcp') or [])]),
        x.get('hand') or '—', x.get('spawn','')))
n=sum(len(v) for v in rows.values())
o=[f'# TEAM — 一人公司创业团队全景(★生成★,勿手编;改 profiles/<role>/ 后跑 scripts/gen-team.sh)','',
   f'**{n} 个 agent 角色 · {len(rows)} 个 division**。能力真相源=`profiles/<role>/`;路由=`routing.md`;安装=`scripts/install-team.sh`(team→hermes-home,单向)。','',
   '> tier: core=默认安装 · optional=--all 才装。autonomy: autonomous=可自跑 · hitl-assistant=产草稿/创始人拍板,对外/不可逆动作必须人工门。','']
for d in DIV_ORDER+[k for k in rows if k not in DIV_ORDER]:
    if d not in rows: continue
    o+=[f'## {d}','','| 角色 | tier | autonomy | 干什么 | skills | tools/MCP | 手 | spawn |','|---|---|---|---|---|---|---|---|']
    for r in sorted(rows[d], key=lambda r:(r[1]!='core', r[0])): o.append('| %s | %s | %s | %s | %s | %s | %s | %s |'%r)
    o.append('')
hm='profiles/_HUMAN.md'
if os.path.exists(hm): o+=['## 👤 Human-only(不建 agent,补全 org chart)','', open(hm,encoding='utf-8').read().split('\n\n',1)[-1].strip(),'']
open('TEAM.md','w',encoding='utf-8').write('\n'.join(o)+'\n'); print(f"TEAM.md 生成:{n} agent / {len(rows)} division")
PY
