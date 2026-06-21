#!/usr/bin/env python3
"""squad-sync.py — CC adapter 的 squad 物化器(ADR 0038/0039)。

把"本项目已开的资源(profile)"在 **本地库 ↔ CC 可见位** 之间物化:
  库   = OC_CC_HOME/agents-library/<role>.md   (apply.sh 一次性装全,默认全 disabled)
  可见 = OC_CC_HOME/agents/<role>.md           (CC 真正能 spawn/自动委派的位)

真相在脑侧 `projects/<slug>/squad.yaml`(brain-mcp squad_get/set,按 slug);本器是手侧物化。
模式:
  sync               从脑拉 squad_get → 缓存 → 物化(脑不可达 → 用缓存降级,打印"未对齐")
  enable  <role...>  squad_set(enable=…) 到脑 + 缓存 + 物化
  disable <role...>  squad_set(disable=…) 到脑 + 缓存 + 物化
  jit     <role...>  ★纯本地★:把这些角色从库物化到可见位(不碰脑/squad)——/work 跑卡借 assignee。
                     blind worker(:8930,无 squad_get)用它,故 worker 不需 squad 意图(ADR 0011 失明不破)。

env:OC_CC_HOME(默认 ~/.claude)· OC_PROJECT(覆盖 slug)· OC_SQUAD_TIMEOUT(默认 4s)·
    OC_BRAIN_URL(覆盖,默认读 ~/.claude.json mcpServers.brain-mcp.url)。
"""
import json
import os
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oc_mcp   # 生产侧共享 brain-mcp 客户端(hooks/lib/oc_mcp.py;不依赖 e2e 测试代码)

HOME = os.path.expanduser(os.environ.get("OC_CC_HOME", "~/.claude"))
LIB = os.path.join(HOME, "agents-library")
ACTIVE = os.path.join(HOME, "agents")
CACHE_DIR = os.path.join(HOME, ".oc-squad")
TIMEOUT = float(os.environ.get("OC_SQUAD_TIMEOUT", "4"))


# ── slug 解析(手侧启发式,对齐 oc-gate;脑 project.py 是权威)──────────────────
def _slug():
    if os.environ.get("OC_PROJECT", "").strip():
        return os.environ["OC_PROJECT"].strip()
    d = os.getcwd().rstrip("/") or "/"
    for rel in (".oc/project", ".oc-project"):       # 统一 .oc/ 优先 + legacy(对齐 project.py)
        p = os.path.join(d, rel)
        if os.path.isfile(p):
            try:
                for line in open(p, encoding="utf-8"):
                    line = line.strip()
                    if line and not line.startswith("#"):
                        return line
            except OSError:
                pass
    try:
        o = subprocess.run(["git", "config", "--get", "remote.origin.url"],
                           capture_output=True, text=True, timeout=2)
        url = (o.stdout or "").strip()
        if url:
            name = url.rstrip("/").split("/")[-1]
            return name[:-4] if name.endswith(".git") else name
    except Exception:
        pass
    return os.path.basename(d) or ""


def _mcp_call(tool, args):
    """调 brain-mcp <tool>(经共享 oc_mcp);成功 → payload,失败 → None(脑不可达/工具不在面)。"""
    return oc_mcp.call(oc_mcp.brain_url(), tool, args, timeout=TIMEOUT)


# ── 缓存(降级用)+ 物化 ───────────────────────────────────────────────────────
def _cache_path(slug):
    return os.path.join(CACHE_DIR, f"{slug}.json")


def _cache_write(slug, enabled):
    os.makedirs(CACHE_DIR, exist_ok=True)
    json.dump(enabled, open(_cache_path(slug), "w", encoding="utf-8"), ensure_ascii=False)


def _cache_read(slug):
    try:
        return json.load(open(_cache_path(slug), encoding="utf-8"))
    except Exception:
        return None


def _library_roles():
    if not os.path.isdir(LIB):
        return set()
    return {f[:-3] for f in os.listdir(LIB) if f.endswith(".md")}


def _materialize_profiles(enabled_profiles):
    """让可见位的【库内角色】恰好 = enabled 集:开的从库拷过来,没开的从可见位删。
    只动库里有的角色名,绝不碰用户自有 agents(真·收敛)。"""
    os.makedirs(ACTIVE, exist_ok=True)
    lib = _library_roles()
    want = set(enabled_profiles) & lib
    added, removed = [], []
    for r in sorted(want):                       # 开:库 → 可见
        src, dst = os.path.join(LIB, f"{r}.md"), os.path.join(ACTIVE, f"{r}.md")
        if not os.path.isfile(dst):
            shutil.copyfile(src, dst)
            added.append(r)
    for r in sorted(lib - want):                 # 没开:可见 → 删(只删库内角色)
        dst = os.path.join(ACTIVE, f"{r}.md")
        if os.path.isfile(dst):
            os.remove(dst)
            removed.append(r)
    return added, removed


# ── 模式 ──────────────────────────────────────────────────────────────────────
def cmd_jit(roles):
    """纯本地:把指定角色从库物化到可见位(不碰脑/squad)。/work 跑卡借 assignee。"""
    os.makedirs(ACTIVE, exist_ok=True)
    done = []
    for r in roles:
        src, dst = os.path.join(LIB, f"{r}.md"), os.path.join(ACTIVE, f"{r}.md")
        if os.path.isfile(src) and not os.path.isfile(dst):
            shutil.copyfile(src, dst)
            done.append(r)
    print(f"jit-enabled: {done or '(已在位或库中无)'}")
    return 0


def _sync_with(slug, enabled, source):
    prof = enabled.get("profiles", []) if isinstance(enabled, dict) else []
    added, removed = _materialize_profiles(prof)
    print(f"squad[{slug}] via {source}: enabled profiles={prof} (+{added} -{removed})")
    return 0


def cmd_sync(_roles):
    slug = _slug()
    if not slug:
        print("no project resolved (无 .oc/project / git / OC_PROJECT)", file=sys.stderr)
        return 0
    got = _mcp_call("squad_get", {"project": slug})
    if got and "enabled" in got:
        # 迁移安全:脑上还没 squad.yaml(configured=False)→ no-op,别剪掉 apply 铺的 all-enabled。
        if got.get("configured") is False and _cache_read(slug) is None:
            print(f"squad[{slug}]: 未配置(迁移期保持现状,/team enable 后才接管)")
            return 0
        _cache_write(slug, got["enabled"])
        return _sync_with(slug, got["enabled"], "brain")
    cached = _cache_read(slug)
    if cached is not None:
        print("⚠️ 脑不可达,用本地缓存(squad 可能未与脑对齐)", file=sys.stderr)
        return _sync_with(slug, cached, "cache(降级)")
    print(f"squad[{slug}]: 脑不可达且无缓存,跳过物化(等脑回来再 sync)", file=sys.stderr)
    return 0


def _cmd_set(roles, key):
    slug = _slug()
    if not slug:
        print("no project resolved", file=sys.stderr)
        return 1
    args = {"project": slug, "kind": "profile", key: roles}
    got = _mcp_call("squad_set", args)
    if got and "enabled" in got:
        _cache_write(slug, got["enabled"])
        return _sync_with(slug, got["enabled"], f"brain({key})")
    # 脑不可达:本地缓存上改 + 物化(降级;下次 sync 会与脑对齐)
    cached = _cache_read(slug) or {"profiles": [], "skills": [], "mcp": [], "plugins": []}
    cur = set(cached.get("profiles", []))
    cur = (cur | set(roles)) if key == "enable" else (cur - set(roles))
    cached["profiles"] = sorted(cur)
    _cache_write(slug, cached)
    print("⚠️ 脑不可达,仅改本地缓存 + 物化(下次 sync 与脑对齐)", file=sys.stderr)
    return _sync_with(slug, cached, f"cache({key},降级)")


def main(argv):
    if not argv:
        print(__doc__, file=sys.stderr)
        return 64
    mode, roles = argv[0], argv[1:]
    if mode == "jit":
        return cmd_jit(roles)
    if mode == "sync":
        return cmd_sync(roles)
    if mode == "enable":
        return _cmd_set(roles, "enable")
    if mode == "disable":
        return _cmd_set(roles, "disable")
    print(f"unknown mode '{mode}'", file=sys.stderr)
    return 64


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
