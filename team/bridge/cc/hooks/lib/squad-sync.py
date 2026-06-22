#!/usr/bin/env python3
"""squad-sync.py — CC adapter 的 squad 管理器(ADR 0038/0039,2026-06-22 定稿:全加载 + 运行期门)。

全加载模型下,所有角色都在 ~/.claude/agents(apply.sh 写),**本器不搬文件**。它只维护:
  脑侧权威 `projects/<slug>/squad.yaml`(brain-mcp squad_get/set)+ 本地 squad 缓存
  `~/.claude/.oc-squad/<slug>.json` —— **PreToolUse 门(squad_gate.py)每次调用 live 读这个缓存**。
故 enable/disable 改缓存即【即时生效、零重启】(绕开 CC 不热重载)。

模式:
  sync               脑 squad_get → 写本地缓存(会话开场刷新,给门 live 读);脑不可达 → 保留旧缓存
  enable  <role...>  脑 squad_set(enable=) + 写缓存(脑不可达 → 仅改本地缓存,下次 sync 对齐)
  disable <role...>  脑 squad_set(disable=) + 写缓存
  show               打印本项目当前 squad(已 enable 的 profile)

env:OC_CC_HOME(默认 ~/.claude)· OC_PROJECT(覆盖 slug)· OC_SQUAD_TIMEOUT(默认 4s)·
    OC_BRAIN_URL(覆盖,默认读 ~/.claude.json mcpServers.brain-mcp.url)。
"""
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oc_mcp   # 生产侧共享 brain-mcp 客户端(hooks/lib/oc_mcp.py;不依赖 e2e 测试代码)

HOME = os.path.expanduser(os.environ.get("OC_CC_HOME", "~/.claude"))
CACHE_DIR = os.path.join(HOME, ".oc-squad")
TIMEOUT = float(os.environ.get("OC_SQUAD_TIMEOUT", "4"))


# ── slug 解析(手侧启发式,对齐 oc-gate / squad_gate;脑 project.py 是权威)──────────
def _slug():
    if os.environ.get("OC_PROJECT", "").strip():
        return os.environ["OC_PROJECT"].strip()
    d = os.getcwd().rstrip("/") or "/"
    for rel in (".oc/project", ".oc-project"):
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
    return oc_mcp.call(oc_mcp.brain_url(), tool, args, timeout=TIMEOUT)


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


def _report(slug, enabled, source):
    prof = enabled.get("profiles", []) if isinstance(enabled, dict) else []
    print(f"squad[{slug}] via {source}: 已 enable profiles={prof or '(空=就当没 team,门全拦 OC 角色)'}")
    return 0


def cmd_sync(_roles):
    """脑 squad_get → 写本地缓存(给 PreToolUse 门 live 读)。不搬 agent 文件(全加载)。"""
    slug = _slug()
    if not slug:
        print("no project resolved (无 .oc/project / git / OC_PROJECT)", file=sys.stderr)
        return 0
    got = _mcp_call("squad_get", {"project": slug})
    if got and "enabled" in got:
        _cache_write(slug, got["enabled"])
        return _report(slug, got["enabled"], "brain")
    cached = _cache_read(slug)
    if cached is not None:
        print("⚠️ 脑不可达,保留旧缓存(门按旧 squad 判;可能未与脑对齐)", file=sys.stderr)
        return _report(slug, cached, "cache(降级)")
    print(f"squad[{slug}]: 脑不可达且无缓存 —— 选 B:门将全拦 OC 角色(就当没 team)", file=sys.stderr)
    return 0


def _cmd_set(roles, key):
    slug = _slug()
    if not slug:
        print("no project resolved", file=sys.stderr)
        return 1
    got = _mcp_call("squad_set", {"project": slug, "kind": "profile", key: roles})
    if got and "enabled" in got:
        _cache_write(slug, got["enabled"])
        print(f"✅ {key} {roles} —— 即时生效(PreToolUse 门 live 读缓存,无需重启)")
        return _report(slug, got["enabled"], f"brain({key})")
    # 脑不可达:仅改本地缓存(门照样 live 读;下次 sync 与脑对齐)
    cached = _cache_read(slug) or {"profiles": [], "skills": [], "mcp": [], "plugins": []}
    cur = set(cached.get("profiles", []))
    cur = (cur | set(roles)) if key == "enable" else (cur - set(roles))
    cached["profiles"] = sorted(cur)
    _cache_write(slug, cached)
    print("⚠️ 脑不可达,仅改本地缓存(门即时生效;下次 sync 与脑对齐)", file=sys.stderr)
    return _report(slug, cached, f"cache({key},降级)")


def cmd_show(_roles):
    slug = _slug()
    cached = _cache_read(slug) or {}
    return _report(slug or "(无项目)", cached, "cache")


def main(argv):
    if not argv:
        print(__doc__, file=sys.stderr)
        return 64
    mode, roles = argv[0], argv[1:]
    if mode == "sync":
        return cmd_sync(roles)
    if mode == "enable":
        return _cmd_set(roles, "enable")
    if mode == "disable":
        return _cmd_set(roles, "disable")
    if mode == "show":
        return cmd_show(roles)
    print(f"unknown mode '{mode}'", file=sys.stderr)
    return 64


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
