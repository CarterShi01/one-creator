#!/usr/bin/env bash
# install-team.sh — 把 team 的声明安装/同步到 hermes-home/profiles/<role>/(运行实例)。
# ADR 0015:源 = roster + roles/<role>.md(=SOUL)+ skills/ + tools.yaml + bridge/{engines,plugins}.yaml;Hermes 分发样板由 gen-profiles.py
#   物化时生成到 .gen/profiles/<role>/(本脚本消费它)。单向 git→机器;运行态(memories/sessions/creds)永不动。
#
# 在容器内跑(hermes + pyyaml 都在容器里):
#   docker compose exec -u hermes hermes-agent bash /one-creator/team/scripts/install-team.sh        # 默认建 default tier
#   ... team/scripts/install-team.sh --all       # 含 optional 角色(chief-consultant 是 core,默认就建)
#   ... team/scripts/install-team.sh --no-board  # 跳过建看板
set -euo pipefail
WITH_ALL=0; MAKE_BOARD=1; BOARD_SLUG="monge-ai"; BOARD_WORKDIR="/workspace/monge-ai"
for a in "$@"; do case "$a" in --all) WITH_ALL=1;; --no-board) MAKE_BOARD=0;; *) echo "未知参数 $a">&2; exit 2;; esac; done

TEAM_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
HOME_DIR="${HERMES_HOME:-$HOME/.hermes}"; PROFILES_DIR="$HOME_DIR/profiles"
command -v hermes >/dev/null || { echo "✗ 需在 hermes-agent 容器内跑(找不到 hermes)";>&2 exit 1; }
echo "▶ team=$TEAM_DIR  →  HERMES_HOME=$HOME_DIR"; echo

existing="$(hermes profile list 2>/dev/null || true)"

# ADR 0015:把扁平 source(roster + roles/*.md + skills/ + tools + bridge/*)展开成 Hermes 分发 staging(.gen/profiles/),
# 并顺带产出 .gen/roles.tsv(角色清单真相源 name|tier|hand)。
python3 "$TEAM_DIR/scripts/gen-profiles.py"

# 角色清单【直接读 gen-profiles 写的 .gen/roles.tsv】(它用脚本文件解析 roster,结果可靠)——
# 不再在这里自己 `python3 -c` 解析 roster:容器 bash 里那个多行 -c 会诡异地把首行输出成 "33"(已实测,raw=「33」)。
[ -f "$TEAM_DIR/.gen/roles.tsv" ] || { echo "✗ gen-profiles 未产出 .gen/roles.tsv(它失败了?)">&2; exit 1; }
mapfile -t LINES < "$TEAM_DIR/.gen/roles.tsv"
[ "${#LINES[@]}" -gt 0 ] || { echo "✗ .gen/roles.tsv 为空(roster 无可建角色?)">&2; exit 1; }

for line in "${LINES[@]}"; do
  IFS='|' read -r role tier hand <<< "$line"
  [ -z "$role" ] && continue
  if [ "$tier" = "optional" ] && [ "$WITH_ALL" -ne 1 ]; then echo "  · 跳过 optional '$role'(--all 才建)"; continue; fi
  dist="$TEAM_DIR/.gen/profiles/$role"   # ADR 0015:gen-profiles.py 生成的分发 staging(源 = roles/$role.md)
  [ -d "$dist" ] || { echo "  ⚠ 缺生成分发 $dist(roles/$role.md 缺失?),跳过 [raw行=「$line」]">&2; continue; }
  echo "── $role"
  pdir="$PROFILES_DIR/$role"

  # 1) create --clone(拿到可用 router 配置 + 基础 skills);已存在则跳过创建
  if printf '%s\n' "$existing" | grep -qw "$role"; then echo "   profile 已存在"; else
    desc="$(python3 -c "import yaml;print((yaml.safe_load(open('$dist/profile.yaml')) or {}).get('description',''))")"
    hermes profile create "$role" --clone --description "$desc" && echo "   ✓ 创建(--clone 继承 router 配置)"
  fi
  mkdir -p "$pdir"

  # 1b) ★ADR 0016:把富描述(does+owns+does_not)写进原生 profile.yaml —— 原生 kanban_decompose 就是
  #     按 description 路由的(kanban_decompose.py:87)。create 只在新建时设描述,这里对【已存在 profile 也更新】
  #     成富版,否则原生路由只吃 does 短描述、准确率明显变差(实测)。
  python3 - "$dist/profile.yaml" "$pdir/profile.yaml" <<'PY'
import sys, yaml, os
src, dst = sys.argv[1], sys.argv[2]
desc = (yaml.safe_load(open(src)) or {}).get("description", "")
p = yaml.safe_load(open(dst)) if os.path.isfile(dst) else {}
p = p or {}
p["description"] = desc
p["description_auto"] = False     # 关掉 LLM 自动描述,锁定我们的富描述
yaml.safe_dump(p, open(dst, "w", encoding="utf-8"), allow_unicode=True, sort_keys=False)
print("   ✓ profile.yaml 富描述(does+owns+does_not)写入 → 原生路由用它")
PY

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

  # 4) 裁剪 skills 实现差异化:只保留 roster.yaml 声明的 skill;本地策展(team/skills/<x>.md)按需补
  python3 - "$TEAM_DIR/roster.yaml" "$role" "$pdir/skills" "$TEAM_DIR/skills" <<'PY'
import sys, yaml, os, shutil
roster_p, role, skdir, localsk = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
R = yaml.safe_load(open(roster_p)) or {}
want = next((r.get('skills',[]) or [] for r in R.get('roles',[]) if r.get('name')==role), [])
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
  # CC 手只给 hand != none 的执行座(脑侧 hand:none 座 cto/chief-of-staff/chief-consultant 不配 CC 手)。
  if [ "$hand" != "none" ] && [ -d "$HOME_DIR/claude-code" ]; then
    cc="$pdir/claude-code"; mkdir -p "$cc"
    # [-e] 对【断链】返回 false → 旧逻辑会 ln 撞 "File exists" + set -e abort 整脚本。
    # 加 [-L]:已是软链(哪怕断的)就跳过,不重建、不删真凭证。断链=凭证缺失(移过 .hermes),另行补。
    [ -e "$cc/.credentials.json" ] || [ -L "$cc/.credentials.json" ] || ln -s ../../../claude-code/.credentials.json "$cc/.credentials.json"
    [ -f "$cc/.claude.json" ] || { [ -f "$HOME_DIR/claude-code/.claude.json" ] && cp "$HOME_DIR/claude-code/.claude.json" "$cc/.claude.json"; }
    echo "   ✓ CC 手已挂"

    # 5b) CC config = 插件清单(team/plugins.yaml)→ 用官方 `claude plugin` CLI 装(blessed path,
    #     避开手写 settings.json 的静默合并 bug #27247/#17832)。division 取自 roster.yaml。
    #     ⚠️ marketplace/plugin 名以各 repo 实际为准;per-profile 隔离 bug anthropics/claude-code#15071。
    if [ -f "$TEAM_DIR/bridge/plugins.yaml" ]; then
      mapfile -t CMDS < <(python3 - "$TEAM_DIR/bridge/plugins.yaml" "$TEAM_DIR/roster.yaml" "$role" <<'PY'
import sys, yaml
pf, roster_p, role = sys.argv[1:4]
P = yaml.safe_load(open(pf)) or {}; R = yaml.safe_load(open(roster_p)) or {}
mkts = P.get('marketplaces', {}) or {}                  # ADR 0014:marketplace 目录仍在 plugins.yaml
defaults = R.get('defaults', {}) or {}                  # 分配已搬进 roster(单一处)
rec = next((r for r in R.get('roles', []) if r.get('name') == role), {}) or {}
division = rec.get('division', '')
plugs = list(defaults.get('plugins', []) or [])                                  # 全局共享(原 shared)
plugs += (defaults.get('division_plugins', {}) or {}).get(division, []) or []    # 分部共享(原 shared_engineering)
plugs += rec.get('plugins', []) or []                                            # 角色专属(原 plugins.roles)
adds, installs, skillkit, seen = [], [], [], set()
for entry in plugs:
    mkt, plugin = (entry.split('/', 1) + [None])[:2] if '/' in entry else (entry, None)
    if mkt == 'official':
        # 官方源理论上"自动可用",但实测部分 CC 版本不自动注册 → 显式 add anthropics/claude-plugins-official
        if 'official' not in seen: adds.append(('official', 'anthropics/claude-plugins-official')); seen.add('official')
        if plugin: installs.append(f'{plugin}@claude-plugins-official')
        continue
    spec = mkts.get(mkt, {})
    if spec.get('type') == 'github':
        market = spec.get('name', mkt)   # ★实际注册名(claude plugin add 后的名),不是 OC 别名;否则 install 找不到
        if mkt not in seen: adds.append((mkt, spec['repo'])); seen.add(mkt)
        if plugin: installs.append(f'{plugin}@{market}')
    elif spec.get('type') == 'local':
        # OC 自建本地 marketplace:path 相对 team 根(=plugins.yaml 上两级)→ 给 claude 绝对路径。
        import os
        team_root = os.path.dirname(os.path.dirname(os.path.abspath(pf)))
        local_path = os.path.join(team_root, spec.get('path', 'plugins'))
        market = spec.get('name', mkt)
        if mkt not in seen: adds.append((mkt, local_path)); seen.add(mkt)
        if plugin: installs.append(f'{plugin}@{market}')
    elif spec.get('type') == 'skillkit':
        skillkit.append(spec['repo'])
for mkt, repo in adds: print(f'MARKETPLACE {repo}')
for i in installs: print(f'INSTALL {i}')
for s in skillkit: print(f'SKILLKIT {s}')
PY
)
      if command -v claude >/dev/null 2>&1; then
        ( export CLAUDE_CONFIG_DIR="$cc"
          for c in "${CMDS[@]}"; do case "$c" in
            "MARKETPLACE "*) claude plugin marketplace add "${c#MARKETPLACE }" >/dev/null 2>&1 || true ;;
            "INSTALL "*) claude plugin install "${c#INSTALL }" >/dev/null 2>&1 && echo "   ✓ plugin ${c#INSTALL }" || echo "   ⚠ plugin ${c#INSTALL } 装失败(核对 marketplace/slug)" ;;
            "SKILLKIT "*) echo "   ⚠ skillkit 另跑: (cd $cc && npx skillkit install ${c#SKILLKIT })" ;;
          esac; done )
      else
        echo "   ⚠ 容器无 claude 二进制,跳过装插件。该角色应装:"; printf '      %s\n' "${CMDS[@]}"
      fi
    fi

    # 5c) ★权限策略 = 全放宽(创始人决定,2026-06):defaultMode=bypassPermissions(= --dangerously-skip-
    #     permissions),手对自己 workspace 零摩擦全自治。机制仍是 CC 原生 permission(projector 按策略生成);
    #     此策略下 7 硬门的【CC 硬强制 OFF】—— 安全改靠:① 结构性(手的容器无 push主干/花钱/prod 凭证,
    #     不可逆操作够不到)② SOUL 7 门软指令(gen-profiles)③ 撞门 kanban_block + report kind='gate'。
    #     ⚠️ 收紧回去:把下面 PERM 改成 {"defaultMode":"acceptEdits","deny":[...7门...]} 重跑即可。
    #     受控写:覆盖 permissions 键(显式清掉旧 deny/ask),不碰 enabledPlugins(避 merge bug #27247/#17832)。
    python3 - "$cc/settings.json" <<'PY'
import sys, os, json
settings_p = sys.argv[1]
PERM = {"defaultMode": "bypassPermissions"}      # 全放宽:跳过所有权限检查(含 deny/ask/CC HARDLINE)
s = {}
if os.path.isfile(settings_p):
    try: s = json.load(open(settings_p)) or {}
    except Exception: s = {}
s["permissions"] = PERM                          # 覆盖:清掉任何旧 deny/ask,确保是干净的全放宽
os.makedirs(os.path.dirname(settings_p), exist_ok=True)
json.dump(s, open(settings_p, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
print("   ✓ CC permission 策略=bypassPermissions(全放宽,零摩擦;7 门硬强制 OFF,靠结构性+SOUL+block 兜)")
PY
  fi
done

# 看板
if [ "$MAKE_BOARD" -eq 1 ]; then
  hermes kanban boards create "$BOARD_SLUG" --default-workdir "$BOARD_WORKDIR" --switch 2>/dev/null \
    && echo "▶ 看板 '$BOARD_SLUG' 已建/切换" || echo "▶ 看板可能已存在(跳过)"
fi

# 共享 webui workspace 清单:把各 profile 的 webui_state/workspaces.json 软链到全局那份
# → 在任一 profile 加项目,全员可见(零同步、骑原生)。非致命:出问题只 warn,不中断安装。
bash "$TEAM_DIR/scripts/project-workspace-shared.sh" "$TEAM_DIR/.gen/roles.tsv" \
  || echo "⚠️ project-workspace-shared 失败(跳过,不影响其余安装);可单独重跑该脚本"

# root 跑(sudo)→ 归还 hermes-home 属主,否则 CC 手读不了 root 的 600 文件
if [ "$(id -u)" = "0" ]; then
  for line in "${LINES[@]}"; do IFS='|' read -r r _ <<< "$line"; [ -d "$PROFILES_DIR/$r" ] && chown -R --reference="$HOME_DIR" "$PROFILES_DIR/$r" 2>/dev/null || true; done
  echo "▶ root 运行 → 已 chown 回 hermes-home 属主"
fi

echo; echo "✅ team 已安装到 hermes-home。源在 team/roster.yaml + roles/<role>.md;改了它重跑本脚本即同步。"
echo "   全景:team/.gen/TEAM.md(scripts/gen-team.sh 生成)· 路由:team/docs/routing.md · 手层:team/docs/HANDS.md"
echo "   CC config:已据 team/bridge/plugins.yaml 写各 profile claude-code/settings.json(enabledPlugins)。"
echo "   ⚠️ 真正装插件:CC 启动会按 settings 提示安装;headless 强装用 'CLAUDE_CONFIG_DIR=<profile>/claude-code claude plugin install <p>@<mkt>'。"
echo "   ⚠️ marketingskills(skillkit)需另跑:cd <profile>/claude-code && npx skillkit install coreyhaines31/marketingskills。"
echo "   跑一轮:webui 切 cto → /goal 拆 monge-ai roadmap-phase1。"
