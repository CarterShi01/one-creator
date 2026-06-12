#!/usr/bin/env bash
# 从 roster.yaml(角色元数据单一真相源)生成 TEAM.md(按 division 分组的全景;勿手编)。无副作用。
set -euo pipefail; cd "$(dirname "${BASH_SOURCE[0]}")/.."
python3 - <<'PY'
import yaml, os
from collections import defaultdict
DIV_ORDER=['leadership','engineering','product','design','data','domain','gtm-marketing','gtm-sales','ops-finance','ops-support','strategy']
d=yaml.safe_load(open('roster.yaml',encoding='utf-8')) or {}
defaults=d.get('defaults',{}) or {}
def g(r,k): return r.get(k, defaults.get(k))
rows=defaultdict(list)
for r in d.get('roles',[]):
    hand=g(r,'hand'); hand='—' if (not hand or hand=='none') else hand
    rows[r.get('division','?')].append((
        r['name'], r.get('tier',''), r.get('autonomy',''), r.get('description',''),
        ', '.join(r.get('skills',[]) or []),
        ', '.join((r.get('toolsets') or [])+[f"mcp:{m}" for m in (r.get('mcp') or [])]),
        hand, g(r,'spawn') or ''))
n=sum(len(v) for v in rows.values())
o=[f'# TEAM — 一人公司创业团队全景(★生成★,勿手编;改 roster.yaml 后跑 scripts/gen-team.sh)','',
   f'**{n} 个 agent 角色 · {len(rows)} 个 division**。元数据真相源=`roster.yaml`;身份=`roles/<role>.md`;'
   f'路由=`docs/routing.md`;手层=`docs/HANDS.md`+`bridge/plugins.yaml`;安装=`scripts/install-team.sh`(team→hermes-home,单向)。','',
   '> tier: core=默认安装 · optional=--all 才装。autonomy: autonomous=可自跑 · hitl-assistant=产草稿/创始人拍板,对外/不可逆动作必须人工门。','']
for div in DIV_ORDER+[k for k in rows if k not in DIV_ORDER]:
    if div not in rows: continue
    o+=[f'## {div}','','| 角色 | tier | autonomy | 干什么 | skills | tools/MCP | 手 | spawn |','|---|---|---|---|---|---|---|---|']
    for r in sorted(rows[div], key=lambda r:(r[1]!='core', r[0])): o.append('| %s | %s | %s | %s | %s | %s | %s | %s |'%r)
    o.append('')
hm='roles/_HUMAN.md'
if os.path.exists(hm): o+=['## 👤 Human-only(不建 agent,补全 org chart)','', open(hm,encoding='utf-8').read().split('\n\n',1)[-1].strip(),'']
os.makedirs('.gen',exist_ok=True)
open('.gen/TEAM.md','w',encoding='utf-8').write('\n'.join(o)+'\n'); print(f".gen/TEAM.md 生成:{n} agent / {len(rows)} division")
PY
