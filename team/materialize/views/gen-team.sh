#!/usr/bin/env bash
# 从 roster.yaml(角色元数据单一真相源)生成 TEAM.md(按 division 分组的全景;勿手编)。无副作用。
set -euo pipefail; cd "$(dirname "${BASH_SOURCE[0]}")/../.."   # materialize/views/ → team/
python3 - <<'PY'
import os, sys
from collections import defaultdict
sys.path.insert(0, 'materialize/resolve')    # ADR 0034:经 roster_resolver.role_view 派生(v2 结构)
import roster_resolver as rres
DIV_ORDER=['leadership','engineering','product','design','data','domain','gtm-marketing','gtm-sales','ops-finance','ops-support','strategy','meta','knowledge']
d=rres.load_roster('core/roster.yaml')
rows=defaultdict(list)
for r in d.get('roles',[]):
    v=rres.role_view(r,d)
    hand=v['hand']; hand='—' if (not hand or hand=='none') else hand
    rows[v.get('division','?')].append((
        v['name'], v.get('tier',''), v.get('autonomy',''), v['description'],
        ', '.join(v['skills']),
        ', '.join((v['toolsets'])+[f"mcp:{m}" for m in v['mcp']]),
        hand, '◇编排' if v['is_orchestrator'] else ''))
n=sum(len(v) for v in rows.values())
o=[f'# TEAM — 一人公司创业团队全景(★生成★,勿手编;改 roster.yaml 后跑 materialize/views/gen-team.sh)','',
   f'**{n} 个 agent 角色 · {len(rows)} 个 division**。元数据真相源=`core/roster.yaml`;身份=`core/roles/<role>.md`;'
   f'路由=`docs/routing.md`;手层=`docs/HANDS.md`+`core/resources.yaml`;安装=`materialize/install/install-team.sh`(team→hermes-home,单向)。','',
   '> tier: core=默认安装 · optional=--all 才装。autonomy: autonomous=可自跑 · hitl-assistant=产草稿/创始人拍板,对外/不可逆动作必须人工门。','']
for div in DIV_ORDER+[k for k in rows if k not in DIV_ORDER]:
    if div not in rows: continue
    o+=[f'## {div}','','| 角色 | tier | autonomy | 干什么 | skills | tools/MCP | 手 | 编排 |','|---|---|---|---|---|---|---|---|']
    for r in sorted(rows[div], key=lambda r:(r[1]!='core', r[0])): o.append('| %s | %s | %s | %s | %s | %s | %s | %s |'%r)
    o.append('')
hm='roles/_HUMAN.md'
if os.path.exists(hm): o+=['## 👤 Human-only(不建 agent,补全 org chart)','', open(hm,encoding='utf-8').read().split('\n\n',1)[-1].strip(),'']
os.makedirs('.gen',exist_ok=True)
open('.gen/TEAM.md','w',encoding='utf-8').write('\n'.join(o)+'\n'); print(f".gen/TEAM.md 生成:{n} agent / {len(rows)} division")
PY
# webui 视图派生物(前端零绑定逻辑;同源 role_view/resolve_resources)
python3 materialize/views/gen-roster-view.py    # .gen/roster.v1.json(org tree 镜头)
python3 materialize/views/gen-portal-view.py    # .gen/portal.json(资源门户,design/team-portal-ui.md)
