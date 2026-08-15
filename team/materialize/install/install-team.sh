#!/usr/bin/env bash
# install-team.sh — 把 Team 声明安装到受管 Hermes Provider Home 的 profiles/<role>/。
# ADR 0015:源 = roster + roles/<role>.md(=SOUL)+ skills/ + team/core/catalog.yaml + hands.yaml;Hermes 分发样板由 gen-profiles.py
#   物化时生成到 .gen/profiles/<role>/(本脚本消费它)。单向 git→机器;运行态(memories/sessions/creds)永不动。
#
# 在容器内跑(hermes + pyyaml 都在容器里):
#   docker compose exec -u hermes hermes-agent bash /one-creator/team/materialize/install/install-team.sh        # 默认建 default tier
#   ... team/materialize/install/install-team.sh --all       # 含 optional 角色(team-consult/team-discuss 是 core,默认就建)
set -euo pipefail
WITH_ALL=0
while [ $# -gt 0 ]; do case "$1" in
  --all) WITH_ALL=1;;
  *) echo "未知参数 $1">&2; exit 2;; esac; shift; done

TEAM_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"   # materialize/install/ → team/
REPO_DIR="$(cd "$TEAM_DIR/.." && pwd)"
CAPABILITY_CATALOG="$REPO_DIR/team/core/catalog.yaml"
[ -f "$CAPABILITY_CATALOG" ] || CAPABILITY_CATALOG="$TEAM_DIR/core/resources.yaml"
HOME_DIR="${HERMES_HOME:?HERMES_HOME must be the Storage-managed Hermes Provider Home}"; PROFILES_DIR="$HOME_DIR/profiles"
command -v hermes >/dev/null || { echo "✗ 需在 hermes-agent 容器内跑(找不到 hermes)";>&2 exit 1; }
echo "▶ team=$TEAM_DIR  →  HERMES_HOME=$HOME_DIR"; echo

existing="$(hermes profile list 2>/dev/null || true)"

# ADR 0015:把扁平 source(roster + roles/*.md + skills/ + tools + bridge/*)展开成 Hermes 分发 staging(.gen/profiles/),
# 并顺带产出 .gen/roles.tsv(角色清单真相源 name|tier|hand)。
python3 "$TEAM_DIR/materialize/compile/hermes/gen-profiles.py"

# ADR 0034:产出 webui Team tab 用的 v1 扁平 roster 视图(.gen/roster.v1.json,经 role_view 解析),
# 让 vendor webui 后端直接发给前端、team.js 零解析 v2 结构(避免在 JS 复刻 selector 绑定)。
python3 "$TEAM_DIR/materialize/compile/views/gen-roster-view.py"
# resource-centric 门户数据依赖 OC Storage ledgers。Hermes Provider 容器刻意不挂
# business Storage，因此 profile 安装不能把该附带视图当成前置条件。是否具备已配置
# 的业务 Storage 只能问 Storage API，不能由这个 Provider adapter 自己读取或拼地址。
# Portal 自己的发布流程仍可严格生成。
if PYTHONPATH="$REPO_DIR${PYTHONPATH:+:$PYTHONPATH}" python3 - <<'PY'
try:
    from storage.api import is_configured
except ImportError:
    raise SystemExit(1)
raise SystemExit(0 if is_configured() else 1)
PY
then
  python3 "$TEAM_DIR/materialize/compile/views/gen-portal-view.py" \
    || echo "⚠️ portal view 刷新失败(非致命,不阻断 Hermes profile 安装)"
else
  echo "   ↷ 跳过 portal view(Hermes Provider 不持有 OC business Storage)"
fi
# ADR 0055:分发 bundle 与部署原子刷新 —— bundle 永远 == **已部署声明状态**(不追 core/ HEAD,杜绝
# bundle 比 live profiles 新的 skew)。纯 stdlib,容器裸 python3 可跑;brain-mcp GET 端点静态发它。
python3 "$TEAM_DIR/../distribution/bundle/build_bundle.py" || echo "⚠️ build_bundle 失败(非致命,分发 bundle 未刷新)"

# Hermes API server 常驻在 default profile；Runner 的 per-Card toolset 只能从 default
# profile 已注册的 MCP server 中做减法。这里 additive upsert 一条只暴露
# `team_draft_create` 的 Brain leaf，供受治理 automation Card 创建人审 draft；不替换
# 其它 MCP、也不把完整 Brain 写面授给无人值守 Agent。
python3 "$TEAM_DIR/materialize/install/install-runner-brain-mcp.py"

# 角色清单【直接读 gen-profiles 写的 .gen/roles.tsv】(它用脚本文件解析 roster,结果可靠)——
# 不再在这里自己 `python3 -c` 解析 roster:容器 bash 里那个多行 -c 会诡异地把首行输出成 "33"(已实测,raw=「33」)。
[ -f "$TEAM_DIR/.gen/roles.tsv" ] || { echo "✗ gen-profiles 未产出 .gen/roles.tsv(它失败了?)">&2; exit 1; }
mapfile -t LINES < "$TEAM_DIR/.gen/roles.tsv"
[ "${#LINES[@]}" -gt 0 ] || { echo "✗ .gen/roles.tsv 为空(roster 无可建角色?)">&2; exit 1; }

for line in "${LINES[@]}"; do
  IFS="|" read -r role hand <<< "$line"
  [ -z "$role" ] && continue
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

  # 1b) 将 Role 富描述写入 Provider 原生 profile.yaml，用于人/网关选择 Role
  #     与 resident run 的身份提示。Hermes 原生 Kanban/decompose 已退役，此处不授予路由或落卡权威。
  python3 - "$dist/profile.yaml" "$pdir/profile.yaml" <<'PY'
import sys, yaml, os
src, dst = sys.argv[1], sys.argv[2]
desc = (yaml.safe_load(open(src)) or {}).get("description", "")
p = yaml.safe_load(open(dst)) if os.path.isfile(dst) else {}
p = p or {}
p["description"] = desc
p["description_auto"] = False     # 关掉 LLM 自动描述,锁定我们的富描述
yaml.safe_dump(p, open(dst, "w", encoding="utf-8"), allow_unicode=True, sort_keys=False)
print("   ✓ profile.yaml 富描述写入 → Role 身份/resident run 使用")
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
if 'plugins' in ov:
    current = cfg.setdefault('plugins',{}).get('enabled', []) or []
    wanted = (ov.get('plugins') or {}).get('enabled', []) or []
    cfg.setdefault('plugins',{})['enabled'] = sorted(set(current) | set(wanted))
if 'platform_toolsets' in ov:
    cfg.setdefault('platform_toolsets',{}).update(ov['platform_toolsets'])
yaml.safe_dump(cfg, open(cfg_p,'w'), allow_unicode=True, sort_keys=False)
PY
    echo "   ✓ config.overrides 合并(toolsets/mcp/disabled/model/plugins/platform_toolsets)"
  fi

  # 3b) Hermes adapter 私有运行时插件。只同步生成物列出的 profile-local 插件，
  # 不碰该 profile 里用户自行安装的其他插件目录。
  if [ -d "$dist/plugins" ]; then
    mkdir -p "$pdir/plugins"
    for plugin_src in "$dist"/plugins/*; do
      [ -d "$plugin_src" ] || continue
      plugin_name="$(basename "$plugin_src")"
      rm -rf "$pdir/plugins/$plugin_name"
      cp -a "$plugin_src" "$pdir/plugins/$plugin_name"
      echo "   ✓ runtime plugin $plugin_name"
    done
  fi

  # 4) 裁剪 skills:只保留 resources.json 解析出的 skill(ADR 0034 v2:selector 压平后,含组级继承);本地策展按需补
  python3 - "$dist/resources.json" "$pdir/skills" "$TEAM_DIR/core/skills" <<'PY'
import sys, json, os, shutil
res_p, skdir, localsk = sys.argv[1], sys.argv[2], sys.argv[3]
want = (json.load(open(res_p)) or {}).get('skills', []) or []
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
  # 只给 hand==claude-code 的执行座(hermes 座不配;codex 座在 codex 主机经 oc bundle 物化,
  # 误配 claude-code 目录=错手供给,2026-07-03 加 codex 席位时收准)。
  if [ "$hand" = "claude-code" ] && [ -d "$HOME_DIR/claude-code" ]; then
    cc="$pdir/claude-code"; mkdir -p "$cc"
    # [-e] 对【断链】返回 false → 旧逻辑会 ln 撞 "File exists" + set -e abort 整脚本。
    # 加 [-L]:已是软链(哪怕断的)就跳过,不重建、不删真凭证。断链=凭证缺失(移过 .hermes),另行补。
    [ -e "$cc/.credentials.json" ] || [ -L "$cc/.credentials.json" ] || ln -s ../../../claude-code/.credentials.json "$cc/.credentials.json"
    [ -f "$cc/.claude.json" ] || { [ -f "$HOME_DIR/claude-code/.claude.json" ] && cp "$HOME_DIR/claude-code/.claude.json" "$cc/.claude.json"; }
    echo "   ✓ CC 手已挂"

    # 5b) CC config = 插件清单(team/core/catalog.yaml)→ 用官方 `claude plugin` CLI 装(blessed path,
    #     避开手写 settings.json 的静默合并 bug #27247/#17832)。division 取自 roster.yaml。
    #     ⚠️ marketplace/plugin 名以各 repo 实际为准;per-profile 隔离 bug anthropics/claude-code#15071。
    if [ -f "$CAPABILITY_CATALOG" ]; then
      # ADR 0045 P4:cc-plugin 物化命令由单一真相源 plugins.py(原 materialize.py)出(install-team 批量 / per-enable / self_supplement 共用,不再内联重复)
      mapfile -t CMDS < <(python3 "$TEAM_DIR/materialize/compile/plugins.py" --emit-install-team "$dist/resources.json" "$CAPABILITY_CATALOG")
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
    #     此策略下无任何权限拦截 —— 安全靠:① 结构性(手的容器无 push主干/花钱/prod 凭证,
    #     不可逆操作够不到)② SOUL 7 门软指令(gen-profiles)③ 经 Brain work_signal/report 留审计记录。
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

    # 5d) ★ADR 0060:CC 手 MCP 供给层(此前缺失=声明绑了但运行态无定义,serena 等悬空;http leaf 先行)。
    #     bound 的 http leaf → upsert 进 .claude.json mcpServers:GATEWAY_ROUTED 名单内写 per-profile
    #     网关路由(不直连 upstream),名单外写 upstream。铁律=additive merge:只 upsert 本角色 bound
    #     的 http leaf、绝不删/动其他 key(保手调项 a-browser/a-win/a-cu 的 Host 覆盖 + brain-mcp)。
    #     stdio 供给(serena 等,涉 --project 注入设计)= 独立后续决策,本步不碰。
    python3 - "$cc/.claude.json" "$dist/resources.json" "$TEAM_DIR" "$role" <<'PY'
import sys, os, json
cj_p, res_p, team, role = sys.argv[1:5]
sys.path.insert(0, os.path.join(team, "materialize", "model"))
import roster_resolver as rres
bound = (json.load(open(res_p)).get("mcp") or [])
tv = rres.tools_view()
d = {}
if os.path.isfile(cj_p):
    try: d = json.load(open(cj_p)) or {}
    except Exception: d = {}
ms = d.setdefault("mcpServers", {})
changed = []
n_http = sum(1 for m in bound if (tv.get(m) or {}).get("transport") == "http")   # 路径形状(同源 rres 规则)
for name in bound:
    t = tv.get(name) or {}
    if t.get("transport") != "http":
        continue                                  # stdio 不在本步(见块注)
    url = rres.gateway_url(role, name, n_http) if name in rres.GATEWAY_ROUTED else (t.get("endpoint") or "")
    if not url:
        continue
    entry = {"type": "http", "url": url}
    if ms.get(name) != entry:
        ms[name] = entry; changed.append(f"{name}→{'gateway' if name in rres.GATEWAY_ROUTED else 'direct'}")
json.dump(d, open(cj_p, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
print(f"   ✓ CC mcpServers 物化(http leaf,ADR 0060):{', '.join(changed) if changed else '无变化'}")
PY
  fi
done

# E7 tier-0 共享货架(ADR 0051/0053):tier-0 skill 内容件 → 装手【裸用时】的全局 config dir(非 per-role;
#   mcp 走 gateway 不在此装,ADR 0053)。目前只 CC 有干净手全局;codex 远程 / hermes 本就 per-role,暂不装
#   (见 docs/resource-model-deploy-runbook.md E7)。无 tier:0 资源时货架为空 = no-op。
for hand in claude-code; do
  shelf="$TEAM_DIR/.gen/hands/$hand/global-resources.json"
  [ -f "$shelf" ] || continue
  GDIR="${OC_CC_GLOBAL:-$HOME_DIR/claude-code}"
  python3 - "$shelf" "$TEAM_DIR/core/skills" "$GDIR/skills" <<'PYSHELF'
import json, os, sys, shutil
shelf, src, dst = sys.argv[1], sys.argv[2], sys.argv[3]
sk = (json.load(open(shelf)) or {}).get("skills", [])
if not sk:
    sys.exit(0)
os.makedirs(dst, exist_ok=True)
for n in sk:
    s = os.path.join(src, f"{n}.md")
    if os.path.isfile(s):
        shutil.copy2(s, os.path.join(dst, f"{n}.md")); print(f"   ✓ tier-0 货架 装 {n} → {dst}")
PYSHELF
done

# Project workspace 视图不在此生成：本脚本只拿 Provider 子树，不能读取
# `project.registry` / `project.squad`。该跨 store 投影由 Brain/admin 侧
# `brain-mcp/domains/project/projects_sync.py` 执行。

# 学习环 cron 脚本单源部署:Provider 只保留 no-agent 薄触发器；pending 的读取、分组、
# WorkItem/DAG 持久化与 shipped 归档全部由 Brain 在 Storage authority 内完成。
if [ -d "$HOME_DIR/scripts" ] || mkdir -p "$HOME_DIR/scripts" 2>/dev/null; then
  cp -f "$TEAM_DIR/../tools/script/oc-reflux-reflect.py" \
        "$TEAM_DIR/../tools/script/workflow_trigger.py" "$HOME_DIR/scripts/" \
    && echo "▶ 学习环 producer 已刷新:scripts/{oc-reflux-reflect,workflow_trigger}.py" \
    || echo "⚠️ oc-reflux-reflect.py 部署失败(跳过)"
fi

# root 跑(sudo)→ 归还 Provider Home 属主，否则 Hand 读不了 root 的 600 文件
if [ "$(id -u)" = "0" ]; then
  for line in "${LINES[@]}"; do IFS='|' read -r r _ <<< "$line"; [ -d "$PROFILES_DIR/$r" ] && chown -R --reference="$HOME_DIR" "$PROFILES_DIR/$r" 2>/dev/null || true; done
  echo "▶ root 运行 → 已 chown 回 Provider Home 属主"
fi

echo; echo "✅ Team 已安装到受管 Hermes Provider Home。源在 team/core/roster.yaml + roles/<role>.md;改了它重跑本脚本即同步。"
echo "   全景:team/.gen/TEAM.md(materialize/compile/views/gen-team.sh 生成)· 路由:team/docs/routing.md · 手层:team/docs/HANDS.md"
echo "   CC config:已据 team/core/catalog.yaml 写各 profile claude-code/settings.json(enabledPlugins)。"
echo "   ⚠️ 真正装插件:CC 启动会按 settings 提示安装;headless 强装用 'CLAUDE_CONFIG_DIR=<profile>/claude-code claude plugin install <p>@<mkt>'。"
echo "   ⚠️ marketingskills(skillkit)需另跑:cd <profile>/claude-code && npx skillkit install coreyhaines31/marketingskills。"
echo "   跑一轮:webui 切 cto → /goal 拆你的项目 roadmap。"
