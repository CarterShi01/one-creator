#!/usr/bin/env python3
"""squad-sync.py — CC adapter 的 squad 管理器(ADR 0038/0039,2026-06-22 定稿:全加载 + 运行期门)。

全加载模型下,所有角色都在 ~/.claude/agents(apply.sh 写),**本器不搬文件**。它只维护:
  脑侧权威 `projects/<slug>/squad.yaml`(brain-mcp squad_get/set)+ 本地 squad 缓存
  `~/.claude/.oc-squad/<slug>.json` —— **PreToolUse 门(squad_gate.py)每次调用 live 读这个缓存**。
故 enable/disable 改缓存即【即时生效、零重启】(绕开 CC 不热重载)。

模式(ADR 0050:四 kind 统一,enable 只写 squad,运行期门 live 读 → 即时生效):
  sync                          脑 squad_get → 写本地缓存(会话开场刷新,给门 live 读);脑不可达 → 保留旧缓存
  enable  [--kind K] <name...>  脑 squad_set(kind=K, enable=) + 写缓存(脑不可达 → 仅改本地缓存,下次 sync 对齐)
  disable [--kind K] <name...>  脑 squad_set(kind=K, disable=) + 写缓存
  show                          打印本项目当前 squad(已 enable 的各 kind)
  --kind ∈ {profile(默认), skill, mcp, cc-plugin}(对齐 brain-mcp squad_api.KINDS)

env:OC_CC_HOME(默认 ~/.claude)· OC_PROJECT(覆盖 slug)· OC_SQUAD_TIMEOUT(默认 4s)·
    OC_BRAIN_URL(覆盖,默认读 ~/.claude.json mcpServers.brain-mcp.url)。
"""
import json
import os
import subprocess
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _HERE)
sys.path.insert(0, os.path.normpath(os.path.join(_HERE, "..", "..", "..", "_shared")))  # 源码态:render/_shared/
import oc_mcp   # 生产侧共享 brain-mcp 客户端(hooks/lib/oc_mcp.py;不依赖 e2e 测试代码)
import oc_project  # 锚驱动 slug 判据(与 oc-gate/squad_gate 共用唯一判据)
from squad_policy import KIND_TO_KEY  # kind→缓存复数键映射(单一真相,与门同源)

HOME = os.path.expanduser(os.environ.get("OC_CC_HOME", "~/.claude"))
CACHE_DIR = os.path.join(HOME, ".oc-squad")
TIMEOUT = float(os.environ.get("OC_SQUAD_TIMEOUT", "4"))


# ── slug 解析:锚驱动(与 oc-gate / squad_gate 共用唯一判据 oc_project;脑 project.py 是权威)──
def _slug():
    # OC_PROJECT env > `.oc/project` 锚 > ""(非 OC 项目)。不回落 git-remote/basename
    # —— 与两个门一致:没锚 = 不接入,enable/disable 不该落到一个没接入的目录上。
    return oc_project.oc_slug()


def _mcp_call(tool, args):
    return oc_mcp.call(oc_mcp.brain_url(), tool, args, timeout=TIMEOUT)


def _mcp_call_ex(tool, args):
    """(payload, kind);kind ∈ ok|transport|tool —— 别再把「工具不在本面」谎报成「脑不可达」。"""
    return oc_mcp.call_ex(oc_mcp.brain_url(), tool, args, timeout=TIMEOUT)


def _fail_reason(kind):
    return ("脑不可达(传输失败)" if kind == "transport"
            else "本面无此工具(thin 打工面无 squad 权威;座舱 :8932 才有 squad_get/set)")


def _oc_dir(slug):
    """当前 cwd 的 `.oc/` 目录 —— **仅当其锚内容 == slug**(否则 OC_PROJECT env 覆盖时会写错别的项目 .oc/)。
    ADR 0041:per-project OC 缓存(squad/team)统一住 `.oc/`。"""
    d = os.path.join(os.getcwd(), ".oc")
    try:
        for line in open(os.path.join(d, "project"), encoding="utf-8"):
            line = line.strip()
            if line and not line.startswith("#"):
                return d if line == slug else None
    except OSError:
        pass
    return None


def _cache_path(slug):
    return os.path.join(CACHE_DIR, f"{slug}.json")


def _cache_targets(slug):
    """缓存写/读位置(优先序):新 `.oc/squad.json`(锚==slug)→ 旧 `~/.claude/.oc-squad/<slug>.json`(兜底)。"""
    ocd = _oc_dir(slug)
    return [p for p in (
        (os.path.join(ocd, "squad.json") if ocd else None),
        _cache_path(slug)) if p]


def _cache_write(slug, enabled):
    # 双写(ADR 0041 + 不损伤原功能):新 .oc/squad.json(门优先读)+ 旧路径(兜底,过渡期)。
    for path in _cache_targets(slug):
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            json.dump(enabled, open(path, "w", encoding="utf-8"), ensure_ascii=False)
        except Exception:
            pass


def _cache_read(slug):
    # 优先 .oc/squad.json(新),兜底旧路径 —— 与门读序一致。
    for path in _cache_targets(slug):
        try:
            return json.load(open(path, encoding="utf-8"))
        except Exception:
            continue
    return None


def _team_cache_refresh(slug):
    """ADR 0041:把团队真相(roster + 资源候选)从脑物化到 `.oc/team.json` —— 给 `/team` 咨询读本地缓存
    (快/离线/任何手;源头仍是脑,不读 team/ 源文件)。脑不可达 → 保留旧 .oc/team.json,不裸奔。"""
    ocd = _oc_dir(slug)
    if not ocd:
        return
    surf = _mcp_call("team_surface", {"project": slug})
    res = _mcp_call("team_resources", {"project": slug})
    data = {}
    if surf and isinstance(surf.get("roster"), list):
        data["roster"] = surf["roster"]
    if res and "candidates" in res:
        data["resources"] = res["candidates"]
        data["counts"] = res.get("counts", {})
    if data:   # 至少拿到一半才写(脑全不可达 → 不动旧缓存)
        try:
            json.dump(data, open(os.path.join(ocd, "team.json"), "w", encoding="utf-8"), ensure_ascii=False)
        except Exception:
            pass


def _report(slug, enabled, source):
    e = enabled if isinstance(enabled, dict) else {}
    parts = [f"{k}={e.get(k) or '∅'}" for k in ("profiles", "skills", "mcp", "plugins")]
    empty = not any(e.get(k) for k in ("profiles", "skills", "mcp", "plugins"))
    tail = "  (全空=就当没 team,门全拦 OC 管辖资源)" if empty else ""
    print(f"squad[{slug}] via {source}: " + " ".join(parts) + tail)
    return 0


def cmd_sync(_roles):
    """脑 squad_get → 写本地缓存(给 PreToolUse 门 live 读)。不搬 agent 文件(全加载)。"""
    slug = _slug()
    if not slug:
        print("no project resolved (无 .oc/project / git / OC_PROJECT)", file=sys.stderr)
        return 0
    _team_cache_refresh(slug)   # ADR 0041:同时刷 .oc/team.json(roster + 资源候选,给 /team 咨询读)
    got, fkind = _mcp_call_ex("squad_get", {"project": slug})
    if got and "enabled" in got:
        _cache_write(slug, got["enabled"])
        return _report(slug, got["enabled"], "brain")
    cached = _cache_read(slug)
    if cached is not None:
        print(f"⚠️ {_fail_reason(fkind)},保留旧缓存(门按旧 squad 判;可能未与脑对齐)", file=sys.stderr)
        return _report(slug, cached, "cache(降级)")
    print(f"squad[{slug}]: {_fail_reason(fkind)}且无缓存 —— 选 B:门将全拦 OC 角色(就当没 team)", file=sys.stderr)
    return 0


def _cmd_set(names, key, kind="profile"):
    """enable/disable 某 kind 的若干资源:脑 squad_set 为权威 + 写本地缓存(门 live 读)。
    ADR 0050:这是 enable 的唯一动作 —— 只改 squad,不再调 projector 物化(物化属阶段一/install)。"""
    if kind not in KIND_TO_KEY:
        print(f"unknown --kind '{kind}'(应 {sorted(KIND_TO_KEY)})", file=sys.stderr)
        return 64
    slug = _slug()
    if not slug:
        print("no project resolved", file=sys.stderr)
        return 1
    got, fkind = _mcp_call_ex("squad_set", {"project": slug, "kind": kind, key: names})
    if got and "enabled" in got:
        _cache_write(slug, got["enabled"])
        print(f"✅ {kind} {key} {names} —— 即时生效(PreToolUse 门 live 读缓存,无需重启)")
        return _report(slug, got["enabled"], f"brain({kind}.{key})")
    # 降级:仅改本地缓存对应 kind 键(门照样 live 读)。如实报因,别给假承诺:
    #  transport → 脑不可达,下次 sync 对齐;tool → thin 面根本没有 squad 权威,
    #  本地 enable 不会同步到脑 —— 要入脑得在座舱(:8932)侧 enable 或交 founder。
    cache_key = KIND_TO_KEY[kind]
    cached = _cache_read(slug) or {v: [] for v in KIND_TO_KEY.values()}
    cur = set(cached.get(cache_key, []))
    cur = (cur | set(names)) if key == "enable" else (cur - set(names))
    cached[cache_key] = sorted(cur)
    _cache_write(slug, cached)
    if fkind == "transport":
        print("⚠️ 脑不可达,仅改本地缓存(门即时生效;下次 sync 与脑对齐)", file=sys.stderr)
    else:
        print("⚠️ 本面无 squad 权威(thin 打工面),仅改本地缓存 —— 不会自动同步到脑;"
              "要入脑:座舱(:8932)侧 enable,或交 founder", file=sys.stderr)
    return _report(slug, cached, f"cache({kind}.{key},降级)")


def cmd_show(_roles):
    slug = _slug()
    cached = _cache_read(slug) or {}
    return _report(slug or "(无项目)", cached, "cache")


def _parse_kind(args):
    """从 args 抽出 `--kind K` / `-k K`(默认 profile),返回 (kind, 剩余 names)。"""
    kind, names, it = "profile", [], iter(args)
    for a in it:
        if a in ("--kind", "-k"):
            kind = next(it, "profile")
        else:
            names.append(a)
    return kind, names


def main(argv):
    if not argv:
        print(__doc__, file=sys.stderr)
        return 64
    mode, rest = argv[0], argv[1:]
    if mode == "sync":
        return cmd_sync(rest)
    if mode in ("enable", "disable"):
        kind, names = _parse_kind(rest)
        return _cmd_set(names, mode, kind)
    if mode == "show":
        return cmd_show(rest)
    print(f"unknown mode '{mode}'", file=sys.stderr)
    return 64


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
