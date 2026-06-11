#!/usr/bin/env bash
# install-team.sh — 把 team 的声明安装/同步到 hermes-home/profiles/<role>/(运行实例)。
# ADR 0015:源 = roster + roles/<role>.md(=SOUL)+ skills/ + tools.yaml + bridge/{engines,plugins}.yaml;Hermes 分发样板由 gen-profiles.py
#   物化时生成到 .gen/profiles/<role>/(本脚本消费它)。单向 git→机器;运行态(memories/sessions/creds)永不动。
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

# ADR 0015:把扁平 source(roster + roles/*.md + skills/ + tools + bridge/*)展开成 Hermes 分发 staging(.gen/profiles/),随后消费它
python3 "$TEAM_DIR/scripts/gen-profiles.py"

for line in "${LINES[@]}"; do
  role="${line%% *}"; tier="${line##* }"
  [ -z "$role" ] && continue
  if [ "$tier" = "optional" ] && [ "$WITH_ALL" -ne 1 ]; then echo "  · 跳过 optional '$role'(--all 才建)"; continue; fi
  dist="$TEAM_DIR/.gen/profiles/$role"   # ADR 0015:gen-profiles.py 生成的分发 staging(源 = roles/$role.md)
  [ -d "$dist" ] || { echo "  ⚠ 缺生成分发 $dist(roles/$role.md 缺失?),跳过">&2; continue; }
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
  if [ "$role" != "cto" ] && [ -d "$HOME_DIR/claude-code" ]; then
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
        if plugin: installs.append(f'{plugin}@claude-plugins-official')
        continue
    spec = mkts.get(mkt, {})
    if spec.get('type') == 'github':
        if mkt not in seen: adds.append((mkt, spec['repo'])); seen.add(mkt)
        if plugin: installs.append(f'{plugin}@{mkt}')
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

    # 5c) ★治理硬层(ADR 0016 终态):7 硬门 = CC 原生 permission `deny`/`ask`;autonomy → `defaultMode`。
    #     原生硬强制(CC 当场拦),对 Hermes 透明(治理在手的 settings.json 里,大脑不感知)。退役了
    #     governance_check 软建议。受控 read-modify-write:只补 permissions 两键,不碰 enabledPlugins
    #     (避开 settings 手写 merge bug #27247/#17832 —— 那是多源运行时 merge,单文件加键安全)。
    python3 - "$cc/settings.json" "$TEAM_DIR/roster.yaml" "$role" <<'PY'
import sys, os, json, yaml
settings_p, roster_p, role = sys.argv[1:4]
R = yaml.safe_load(open(roster_p)) or {}
rec = next((r for r in R.get("roles", []) if r.get("name") == role), {}) or {}
autonomy = rec.get("autonomy", (R.get("defaults", {}) or {}).get("autonomy", "hitl-assistant"))

# 7 永久硬门 → CC deny(无歧义的不可逆/对外/凭证/上线动作:当场硬拦)。共享给所有手。
DENY = [
    "Bash(git push:*)", "Bash(gh pr merge:*)", "Bash(git merge:*)",          # ① merge/push 主干
    "Bash(rm -rf:*)", "Bash(drop table:*)", "Bash(truncate:*)", "Bash(mkfs:*)",  # ② 删数据/不可逆
    "Bash(docker compose:*)", "Bash(docker-compose:*)",                       # ⑦ 改运行栈/上线
    "Edit(**/.env)", "Edit(**/.env.*)", "Write(**/.env)", "Edit(**/*.credentials*)", "Edit(**/secrets/**)",  # ⑤ 改凭证
]
# 花钱 / 对外发送 / 法务-民族语言 = 语义门,无法用命令 pattern 抓全 → 留 SOUL 指令 + report kind='gate' 兜。
ASK = ["Bash(gh release:*)", "Bash(npm publish:*)", "Bash(git tag:*)"]       # 临界对外/发布 → 问

# autonomy → defaultMode:autonomous 自由改码(deny 仍硬卡门);hitl-assistant 改文件也先问(产草稿、人定)。
MODE = {"autonomous": "acceptEdits", "hitl-assistant": "default"}.get(autonomy, "default")

s = {}
if os.path.isfile(settings_p):
    try: s = json.load(open(settings_p)) or {}
    except Exception: s = {}
perm = s.get("permissions", {}) or {}
perm["defaultMode"] = MODE
perm["deny"] = sorted(set((perm.get("deny") or []) + DENY))
perm["ask"] = sorted(set((perm.get("ask") or []) + ASK))
s["permissions"] = perm
os.makedirs(os.path.dirname(settings_p), exist_ok=True)
json.dump(s, open(settings_p, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
print(f"   ✓ CC permission 硬门写入(defaultMode={MODE}, deny×{len(perm['deny'])}/ask×{len(perm['ask'])})")
PY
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

echo; echo "✅ team 已安装到 hermes-home。源在 team/roster.yaml + roles/<role>.md;改了它重跑本脚本即同步。"
echo "   全景:team/.gen/TEAM.md(scripts/gen-team.sh 生成)· 路由:team/docs/routing.md · 手层:team/docs/HANDS.md"
echo "   CC config:已据 team/bridge/plugins.yaml 写各 profile claude-code/settings.json(enabledPlugins)。"
echo "   ⚠️ 真正装插件:CC 启动会按 settings 提示安装;headless 强装用 'CLAUDE_CONFIG_DIR=<profile>/claude-code claude plugin install <p>@<mkt>'。"
echo "   ⚠️ marketingskills(skillkit)需另跑:cd <profile>/claude-code && npx skillkit install coreyhaines31/marketingskills。"
echo "   跑一轮:webui 切 cto → /goal 拆 monge-ai roadmap-phase1。"
