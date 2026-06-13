#!/usr/bin/env bash
# team/scripts/project-workspace-shared.sh
#
# 让所有 profile 共享同一份 webui workspace 清单(= founder 的"项目菜单")。
# 做法:把每个 profile 的 webui_state/workspaces.json 软链到【全局那份】。
#
# 为什么这样就够(全骑原生、零轮子):
#   · 原生 workspaces.json = [{'path','name'}] 纯路径清单,只登记已存在目录,
#     不建目录 / 不建 worktree / 完全不碰 git → 普通目录和 repo 登记方式一样(非 git 非问题)。
#   · 原生 save_workspaces 是 write_text 直写(非原子替换)→ 写软链会写穿到目标、保留软链。
#   · 共享同一文件后"同步"不存在了:在任一 profile 加一个项目 → 其他 profile 下次读就有,
#     零延迟、零脚本、零 cron。写的全是原生自己的状态文件、用原生自己的格式。
#
# 不共享 last_workspace.txt(各帽子记各自停留的 workspace)——清单共享、位置各记,最佳组合。
# worktree 隔离是【执行层】(并发 CC 手各占 worktree)另一回事,不在这份清单里,共享它不违反 worktree-first。
#
# 幂等:已是软链 → 跳过;遇到真文件 → 先把它的条目并进全局(按 path 去重)再换软链,不丢已有项目。
# per-profile opt-out:想让某顶帽子【不】看到所有项目,就那一个 profile 不跑本脚本/删掉它的软链即可。
#
# 用法:install-team 末尾自动调一次;也可单独跑:
#   HERMES_HOME=<hermes_home> bash team/scripts/project-workspace-shared.sh [roles.tsv]
set -euo pipefail

TEAM_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
HOME_DIR="${HERMES_HOME:-$HOME/.hermes}"
PROFILES_DIR="$HOME_DIR/profiles"
# 全局 workspaces.json 落点 = 原生 config.py 的 STATE_DIR(HERMES_WEBUI_STATE_DIR 覆盖,否则 <home>/webui)
GLOBAL_WS="${HERMES_WEBUI_STATE_DIR:-$HOME_DIR/webui}/workspaces.json"
ROLES_TSV="${1:-$TEAM_DIR/.gen/roles.tsv}"

[ -f "$ROLES_TSV" ] || { echo "✗ project-workspace-shared:找不到 roles.tsv: $ROLES_TSV" >&2; exit 1; }

python3 - "$PROFILES_DIR" "$GLOBAL_WS" "$ROLES_TSV" <<'PY'
import json, os, sys
profiles_dir, global_ws, roles_tsv = sys.argv[1:4]

def load(p):
    try:
        return json.load(open(p, encoding="utf-8")) or []
    except Exception:
        return []

# 全局清单 = 共享真相源(default profile 直读它,命名 profile 软链到它)
os.makedirs(os.path.dirname(global_ws), exist_ok=True)
glob = load(global_ws)
seen = {w.get("path") for w in glob if isinstance(w, dict)}

roles = []
for line in open(roles_tsv, encoding="utf-8"):
    line = line.strip()
    if line and line.split("|", 1)[0]:
        roles.append(line.split("|", 1)[0])

linked = skipped = merged = 0
for role in roles:
    pdir = os.path.join(profiles_dir, role)
    if not os.path.isdir(pdir):
        continue  # profile 没装,跳过
    ws_dir = os.path.join(pdir, "webui_state")
    os.makedirs(ws_dir, exist_ok=True)
    target = os.path.join(ws_dir, "workspaces.json")

    if os.path.islink(target):
        skipped += 1
        continue
    if os.path.isfile(target):
        # 真文件:条目并进全局(按 path 去重)→ 删掉 → 换软链,不丢用户已有项目
        for w in load(target):
            if isinstance(w, dict) and w.get("path") and w["path"] not in seen:
                glob.append(w); seen.add(w["path"]); merged += 1
        os.remove(target)
    os.symlink(os.path.abspath(global_ws), target)
    linked += 1

json.dump(glob, open(global_ws, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
print(f"   ✓ project-workspace-shared:{linked} 个 profile 共享全局 workspace 清单"
      f"(跳过已链 {skipped};并入已有条目 {merged})→ {global_ws}")
PY
