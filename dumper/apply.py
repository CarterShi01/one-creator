#!/usr/bin/env python3
"""dumper · apply — M1b:pull bus 的 `cockpit` 分支 → 白名单校验 → 经既有写入路径应用 → 记 ack。

用法:
    python3 dumper/apply.py --dry-run          # 只看会应用什么,不写
    python3 dumper/apply.py --selftest
    python3 dumper/apply.py --bus <path>       # 真应用

流向(ADR 0063):

    公网面板 ──写意图──▶ bus:cockpit/pending.json
                            │ 本脚本 pull
                            ▼
                  白名单校验(intents.py)──▶ 经【既有】写入路径应用
                            │
                            ▼
                  记进 .state/applied.json ──▶ 下一轮 dump 填 applied_intents ──▶ 面板翻"已应用"

**公网绝不直投真相源**:这里是唯一的落地点,而且只走既有写入路径,不自建第二条写通道。
"""
import argparse
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _bootstrap  # noqa: E402
import intents  # noqa: E402

BRANCH = "cockpit"
RELPATH = os.path.join("cockpit", "pending.json")
STATE = os.path.join(_bootstrap.HERE, ".state", "applied.json")
DEFAULT_BUS = os.path.join(os.path.dirname(_bootstrap.REPO), "oc-cockpit-bus")


def _git(bus, *args, check=True):
    r = subprocess.run(["git", "-C", bus, *args], capture_output=True, text=True)
    if check and r.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} 失败:{(r.stderr or r.stdout).strip()[:300]}")
    return (r.stdout or "").strip()


def fetch_pending(bus):
    """从 bus 取回全量未确认意图。覆盖式分支 → 直接 reset 到远端,不留本地分叉。"""
    _git(bus, "fetch", "-q", "origin", BRANCH)
    blob = _git(bus, "show", f"origin/{BRANCH}:{RELPATH.replace(os.sep, '/')}")
    doc = json.loads(blob or "{}")
    return doc.get("pending") or []


def load_state():
    if not os.path.isfile(STATE):
        return {"applied": [], "rejected": []}
    with open(STATE, encoding="utf-8") as f:
        return json.load(f)


def save_state(st):
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(st, f, ensure_ascii=False, indent=2)
        f.write("\n")


# ── 应用:只走【既有】写入路径 ────────────────────────────────────────────────
def _require_known_slug(it):
    """第二道:slug 必须是注册表里**已存在**的项目。

    第一道在 `intents.SLUG_RE`(挡路径穿越)。这一道挡的是另一件事:公网**不许凭空建项目**——
    `memory_tools._project_file(create=True)` 会 `os.makedirs`,没这道校验的话一条意图就能在
    私域 `hermes-home/projects/` 下种出任意名字的新项目目录。
    """
    slug = it.get("slug")
    if not slug:
        raise intents.Rejected("memory 写入需要 slug(项目维度记忆,scope=project)")
    _bootstrap.ensure_brain_mcp()          # 自足:不依赖调用方先引导过
    import projects_registry as reg
    known = {r.get("slug") for r in reg.list_all()}
    if slug not in known:
        raise intents.Rejected(f"slug 不在项目注册表:{slug}(公网不许凭空建项目)")


def _apply_memory(it):
    """经 `memory_tools.write()` —— 手回流学习用的同一条既有路径(ADR 0021 / learn_deposit 底层)。"""
    _bootstrap.ensure_brain_mcp()
    import memory_tools as M
    _require_known_slug(it)
    return M.write(it["content"], scope=it["scope"], slug=it.get("slug"), title=it.get("title"))


def _apply_team(it):
    """team 的写入必须经 materialize 的 `api` 门(ADR 0055:api 是唯一门)。

    ⚠ **暂不实现**:那条路径在 `team/` 与 materialize 引擎里,而 dumper 目前受
    "只读其他目录、不改其他目录"约束。宁可**明确拒绝**,也不自建第二条写通道——
    自建等于把 `api` 唯一门这条不变式破掉,比不做危险得多。
    """
    raise intents.Rejected("team 写入未接通:需经 materialize api 门,待创始人放行")


APPLIERS = {"memory": _apply_memory, "team": _apply_team}


def run(bus, dry_run=False):
    pending = fetch_pending(bus)
    passed, rejected = intents.partition(pending)
    st = load_state()
    already = set(st.get("applied") or [])

    todo = [it for it in passed if it["id"] not in already]
    applied, failed = [], list(rejected)

    for it in todo:
        if dry_run:
            applied.append(it["id"])
            continue
        try:
            APPLIERS[it["target"]](it)
            applied.append(it["id"])
        except Exception as e:
            failed.append({"id": it["id"], "reason": f"{type(e).__name__}: {e}"[:300]})

    if not dry_run and (applied or failed):
        st["applied"] = sorted(already | set(applied))
        st["rejected"] = (st.get("rejected") or [])[-200:] + failed   # 拒绝要留痕
        save_state(st)

    return {"pending": len(pending), "passed": len(passed), "skipped_already": len(passed) - len(todo),
            "applied": applied, "rejected": failed}


def main(argv=None):
    ap = argparse.ArgumentParser(description="OPC Cockpit 意图流 applier(M1b)")
    ap.add_argument("--bus", default=DEFAULT_BUS)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)

    if a.selftest:
        return 0 if intents.selftest() else 1

    res = run(a.bus, dry_run=a.dry_run)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    if res["rejected"]:
        print(f"\n⚠ {len(res['rejected'])} 条被拒(已留痕到 {STATE})", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
