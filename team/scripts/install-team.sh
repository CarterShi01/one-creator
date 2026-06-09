#!/usr/bin/env bash
# install-team.sh — 把 team/profiles/<role>/(声明真相源)安装/同步到 hermes-home/profiles/<role>/(运行实例)。
# 单向 git→机器;能力(SOUL/config/skills)从 team 刷进去,运行态(memories/sessions/creds/state)永不动。
# 取代旧 build.sh:不再 --clone homogenize,而是按各 distribution 声明差异化(config.overrides + 裁剪 skills)。
#
# 在容器内跑(hermes + pyyaml 都在容器里):
#   docker compose exec -u hermes hermes-agent bash /one-creator/team/install-team.sh        # 默认建 default tier
#   ... install-team.sh --all       # 含 optional 角色
#   ... install-team.sh --no-board  # 跳过建看板
set -euo pipefail
WITH_ALL=0; MAKE_BOARD=1; BOARD_SLUG="monge-ai"; BOARD_WORKDIR="/workspace/monge-ai"
for a in "$@"; do case "$a" in --all) WITH_ALL=1;; --no-board) MAKE_BOARD=0;; *) echo "未知参数 $a">&2; exit 2;; esac; done

TEAM_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
HOME_DIR="${HERMES_HOME:-$HOME/.hermes}"; PROFILES_DIR="$HOME_DIR/profiles"
command -v hermes >/dev/null || { echo "✗ 需在 hermes-agent 容器内跑(找不到 hermes)";>&2 exit 1; }
echo "▶ team=$TEAM_DIR  →  HERMES_HOME=$HOME_DIR"; echo

existing="$(hermes profile list 2>/dev/null || true)"

# 读 roster.yaml 取角色 + tier(用 python,容器内有 pyyaml)
mapfile -t LINES < <(python3 -c "
import yaml; d=yaml.safe_load(open('$TEAM_DIR/roster.yaml'))
for r in d.get('roles',[]): print(r['name'], r.get('tier','default'))
")

for line in "${LINES[@]}"; do
  role="${line%% *}"; tier="${line##* }"
  [ -z "$role" ] && continue
  if [ "$tier" = "optional" ] && [ "$WITH_ALL" -ne 1 ]; then echo "  · 跳过 optional '$role'(--all 才建)"; continue; fi
  dist="$TEAM_DIR/profiles/$role"
  [ -d "$dist" ] || { echo "  ⚠ 缺 distribution $dist,跳过">&2; continue; }
  echo "── $role"
  pdir="$PROFILES_DIR/$role"

  # 1) create --clone(拿到可用 router 配置 + 基础 skills);已存在则跳过创建
  if printf '%s\n' "$existing" | grep -qw "$role"; then echo "   profile 已存在"; else
    desc="$(python3 -c "import json;print(json.load(open('$dist/agent-card.json'))['description'])")"
    hermes profile create "$role" --clone --description "$desc" && echo "   ✓ 创建(--clone 继承 router 配置)"
  fi
  mkdir -p "$pdir"

  # 2) SOUL.md(声明覆盖运行;备份既有)
  [ -f "$pdir/SOUL.md" ] && cp "$pdir/SOUL.md" "$pdir/SOUL.md.bak-install" 2>/dev/null || true
  cp "$dist/SOUL.md" "$pdir/SOUL.md"; echo "   ✓ SOUL.md"

  # 3) 合并 config.overrides.yaml 的差异化键进 profile config.yaml(备份;只动 model/toolsets/disabled/mcp)
  if [ -f "$pdir/config.yaml" ] && [ -f "$dist/config.overrides.yaml" ]; then
    cp "$pdir/config.yaml" "$pdir/config.yaml.bak-install"
    python3 - "$pdir/config.yaml" "$dist/config.overrides.yaml" <<'PY'
import sys, yaml
cfg_p, ov_p = sys.argv[1], sys.argv[2]
cfg = yaml.safe_load(open(cfg_p)) or {}; ov = yaml.safe_load(open(ov_p)) or {}
if 'model' in ov: cfg.setdefault('model',{}).update(ov['model'])      # 只覆盖 model.default,保留 router base_url/key
if 'toolsets' in ov: cfg['toolsets'] = ov['toolsets']
if 'mcp_servers' in ov: cfg['mcp_servers'] = ov['mcp_servers']
if 'agent' in ov: cfg.setdefault('agent',{}).update(ov['agent'])      # disabled_toolsets
yaml.safe_dump(cfg, open(cfg_p,'w'), allow_unicode=True, sort_keys=False)
PY
    echo "   ✓ config.overrides 合并(toolsets/mcp/disabled/model)"
  fi

  # 4) 裁剪 skills 实现差异化:只保留 agent-card 声明的 skill 路径;本地策展(team/skills/<x>.md)按需补
  python3 - "$dist/agent-card.json" "$pdir/skills" "$TEAM_DIR/skills" <<'PY'
import sys, json, os, shutil
card, skdir, localsk = sys.argv[1], sys.argv[2], sys.argv[3]
want = [s['name'] for s in json.load(open(card)).get('skills',[])]   # e.g. devops/kanban-orchestrator, software-development, writing-plans
cats = {w.split('/')[0]: None for w in want}                          # 顶层类目
subs = {}                                                            # 类目→指定子 skill 集
for w in want:
    p=w.split('/')
    if len(p)>1: subs.setdefault(p[0],set()).add(p[1])
if os.path.isdir(skdir):
    for top in list(os.listdir(skdir)):
        tp=os.path.join(skdir,top)
        if top not in cats:                                          # 整个类目不在声明 → 删
            shutil.rmtree(tp, ignore_errors=True) if os.path.isdir(tp) else os.remove(tp)
        elif top in subs and os.path.isdir(tp):                      # 类目在,但只留指定子 skill
            for sub in os.listdir(tp):
                if sub not in subs[top]: shutil.rmtree(os.path.join(tp,sub), ignore_errors=True)
# 本地策展单文件 skill(如 writing-plans.md)
for w in want:
    f=os.path.join(localsk, w.split('/')[-1]+'.md')
    if os.path.isfile(f): os.makedirs(skdir,exist_ok=True); shutil.copy(f, skdir)
print('   ✓ skills 裁剪为:', ', '.join(want))
PY

  # 5) CC 手(workmode 杠杆②):worker 角色挂 per-profile claude-code(creds 软链→共享 + .claude.json)
  if [ "$role" != "cto" ] && [ -d "$HOME_DIR/claude-code" ]; then
    cc="$pdir/claude-code"; mkdir -p "$cc"
    [ -e "$cc/.credentials.json" ] || ln -s ../../../claude-code/.credentials.json "$cc/.credentials.json"
    [ -f "$cc/.claude.json" ] || { [ -f "$HOME_DIR/claude-code/.claude.json" ] && cp "$HOME_DIR/claude-code/.claude.json" "$cc/.claude.json"; }
    echo "   ✓ CC 手已挂"

    # 5b) CC config = 插件清单(team/plugins.yaml → 声明式 settings.json:extraKnownMarketplaces + enabledPlugins)
    #     ⚠️ per-profile 隔离 bug anthropics/claude-code#15071;plugin slug 以各 marketplace 实际名为准。
    if [ -f "$TEAM_DIR/plugins.yaml" ]; then
      python3 - "$TEAM_DIR/plugins.yaml" "$dist/agent-card.json" "$cc/settings.json" "$role" <<'PY'
import sys, json, os, yaml
pf, card_p, out_p, role = sys.argv[1:5]
P = yaml.safe_load(open(pf)) or {}
mkts = P.get('marketplaces', {}) or {}
division = ((json.load(open(card_p)).get('x-oc', {}) or {}).get('division', '')) if os.path.exists(card_p) else ''
plugs = list(P.get('shared', []) or [])
if division == 'engineering': plugs += (P.get('shared_engineering', []) or [])
plugs += ((P.get('roles', {}) or {}).get(role, []) or [])
enabled, extra, skillkit = {}, {}, []
for entry in plugs:
    mkt, plugin = (entry.split('/', 1) + [None])[:2] if '/' in entry else (entry, None)
    if mkt == 'official':                      # 官方 marketplace 自动可用,无需声明
        if plugin: enabled[f'{plugin}@claude-plugins-official'] = True
        continue
    spec = mkts.get(mkt, {})
    if spec.get('type') == 'github':
        extra[mkt] = {'source': {'source': 'github', 'repo': spec['repo']}, 'autoUpdate': True}
        if plugin: enabled[f'{plugin}@{mkt}'] = True
    elif spec.get('type') == 'skillkit':
        skillkit.append(spec['repo'])          # 非 marketplace,另跑 npx skillkit install
    # 其余(local/未知,如 deep-research 本地已装)→ 跳过
settings = {}
if os.path.exists(out_p):
    try: settings = json.load(open(out_p))
    except Exception: settings = {}
settings['extraKnownMarketplaces'] = {**settings.get('extraKnownMarketplaces', {}), **extra}
settings['enabledPlugins'] = {**settings.get('enabledPlugins', {}), **enabled}
settings['_oc_note'] = 'generated by install-team.sh from team/plugins.yaml; verify plugin slugs vs each marketplace; per-profile isolation bug anthropics/claude-code#15071; skillkit installs run separately'
json.dump(settings, open(out_p, 'w'), ensure_ascii=False, indent=2)
print(f"   ✓ CC config: {len(enabled)} plugins, {len(extra)} marketplaces" + (f"; skillkit→ {','.join(skillkit)}" if skillkit else ""))
PY
    fi
  fi
done

# 看板
if [ "$MAKE_BOARD" -eq 1 ]; then
  hermes kanban boards create "$BOARD_SLUG" --default-workdir "$BOARD_WORKDIR" --switch 2>/dev/null \
    && echo "▶ 看板 '$BOARD_SLUG' 已建/切换" || echo "▶ 看板可能已存在(跳过)"
fi

# root 跑(sudo)→ 归还 hermes-home 属主,否则 CC 手读不了 root 的 600 文件
if [ "$(id -u)" = "0" ]; then
  for line in "${LINES[@]}"; do r="${line%% *}"; [ -d "$PROFILES_DIR/$r" ] && chown -R --reference="$HOME_DIR" "$PROFILES_DIR/$r" 2>/dev/null || true; done
  echo "▶ root 运行 → 已 chown 回 hermes-home 属主"
fi

echo; echo "✅ team 已安装到 hermes-home。能力真相源在 team/profiles/;改了它重跑本脚本即同步。"
echo "   全景:team/TEAM.md(scripts/gen-team.sh 生成)· 路由:team/routing.md · 手层:docs/team-hand-layer.md"
echo "   CC config:已据 team/plugins.yaml 写各 profile claude-code/settings.json(enabledPlugins)。"
echo "   ⚠️ 真正装插件:CC 启动会按 settings 提示安装;headless 强装用 'CLAUDE_CONFIG_DIR=<profile>/claude-code claude plugin install <p>@<mkt>'。"
echo "   ⚠️ marketingskills(skillkit)需另跑:cd <profile>/claude-code && npx skillkit install coreyhaines31/marketingskills。"
echo "   跑一轮:webui 切 cto → /goal 拆 monge-ai roadmap-phase1。"
