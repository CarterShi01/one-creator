#!/usr/bin/env bash
# 从 team/profiles/*/agent-card.json + routing.md 重新生成 team/TEAM.md。无副作用,随时跑。
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
python3 - <<'PY'
import json, glob, os
rows=[]
for cardf in sorted(glob.glob('profiles/*/agent-card.json')):
    c=json.load(open(cardf,encoding='utf-8')); x=c.get('x-oc',{})
    rows.append((x.get('role',''), x.get('does',c.get('description','')), x.get('model',''),
                 ', '.join(s['name'] for s in c.get('skills',[])),
                 ', '.join((x.get('toolsets') or []) + [f"mcp:{m}" for m in (x.get('mcp') or [])]),
                 x.get('hand') or '—', x.get('spawn','')))
out=['# TEAM — monge-ai 核心团队(★生成★,勿手编;改 profiles/<role>/ 后跑 scripts/gen-team.sh)','']
out+=['| 角色 | 什么事交给它 | model | skills | tools/MCP | 手(workmode) | can-spawn |',
      '|---|---|---|---|---|---|---|']
for r in rows: out.append('| %s | %s | %s | %s | %s | %s | %s |'%r)
out+=['', '> 能力真相源 = `profiles/<role>/`(SOUL+config.overrides.yaml+skills+agent-card.json)。',
      '> 路由(什么事→谁 + 交接顺序)= `routing.md`。安装到运行时:`scripts/install-team.sh`(team/→hermes-home,单向)。']
open('TEAM.md','w',encoding='utf-8').write('\n'.join(out)+'\n')
print("TEAM.md 已生成,%d 个角色"%len(rows))
PY
