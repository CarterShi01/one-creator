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
    # 同 dump.py:bus 上的文件必须字节稳定,行尾转换不能随宿主 git 配置漂移。
    r = subprocess.run(["git", "-C", bus, "-c", "core.autocrlf=false", *args],
                       capture_output=True, text=True)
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
    """team 写入落 `.oc-suggestions.json` 推荐台账(ADR 0064:公网只收推荐,不做裁决)。

    `team_tools.py` / `materialize/api.py` 没有任何程序化写 `team/core/*.yaml` 的入口——
    现有的团队编辑方式是 team-builder 在 chat 里直接改 yaml,不是可调用函数。ADR 0064 已明确
    团队这条线的写侧原则(只收推荐、由大脑/创始人裁决),并指定复用 `team-suggestions.md`
    现成的台账格式(team-builder 产、`gen-portal-view` 读、创始人在 webui Team 面板 review)。
    公网提案因此落这里,而不是假装存在一条并不存在的"team yaml 既有写入路径"。
    """
    _bootstrap.ensure_materialize_state()
    import oc_paths
    hh = oc_paths.resolve_hermes_home()
    path = oc_paths.oc_ledger(hh, ".oc-suggestions.json", ensure_dir=True)
    entries = []
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as f:
            entries = json.load(f) or []
    sug_id = f"cockpit-{it['id']}"
    if not any(e.get("id") == sug_id for e in entries):
        entries.append({
            "id": sug_id,
            "type": "cockpit-intent",
            "priority": "medium",
            "title": it.get("title") or "来自 Cockpit 的团队提案",
            "targets": [],
            "reason": it["content"],
            "handoff": it["content"],
            "source": "cockpit",
            "submitted_at": it.get("submitted_at"),
        })
        with open(path, "w", encoding="utf-8") as f:
            json.dump(entries, f, ensure_ascii=False, indent=2)
    return {"ok": True, "file": path, "id": sug_id}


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


def selftest_appliers():
    """离线验证 APPLIERS **实际落地行为**(`intents.selftest()` 只测校验,不测执行)。
    用临时 HERMES_HOME(仅设 `HERMES_HOME`——`projects_registry`/`memory_tools`/`oc_paths`
    都以它为准),不碰真实机器状态,测完还原环境变量。"""
    import tempfile
    ok, fail = 0, []

    def chk(name, cond):
        nonlocal ok
        if cond:
            ok += 1
        else:
            fail.append(name)

    keys = ("HERMES_HOME", "OC_HERMES_HOME", "OC_PROJECTS_ROOT", "OC_MEMORY_ROOT")
    saved = {k: os.environ.get(k) for k in keys}
    with tempfile.TemporaryDirectory() as tmp:
        for k in keys:
            os.environ.pop(k, None)
        os.environ["HERMES_HOME"] = tmp
        try:
            _bootstrap.ensure_brain_mcp()
            import projects_registry as reg
            reg.write("selftest-proj", {})

            it_mem = {"id": "m-1", "target": "memory", "op": "upsert", "content": "selftest 内容",
                      "scope": "project", "slug": "selftest-proj", "title": None, "submitted_at": None}
            _apply_memory(it_mem)
            mem_path = reg.memory_path("selftest-proj")
            chk("memory 落地写入", os.path.isfile(mem_path)
                and "selftest 内容" in open(mem_path, encoding="utf-8").read())

            _bootstrap.ensure_materialize_state()
            import oc_paths
            hh = oc_paths.resolve_hermes_home()
            sug_path = oc_paths.oc_ledger(hh, ".oc-suggestions.json", ensure_dir=True)
            with open(sug_path, "w", encoding="utf-8") as f:
                json.dump([{"id": "sug-01", "type": "merge", "reason": "team-builder 已有建议"}], f)

            it_team = {"id": "t-1", "target": "team", "op": "upsert", "content": "建议合并 xxx/yyy",
                       "scope": "project", "slug": None, "title": "合并建议",
                       "submitted_at": "2026-07-26T00:00:00"}
            _apply_team(it_team)
            _apply_team(it_team)  # 重复调用应去重,不该出现两条

            with open(sug_path, encoding="utf-8") as f:
                entries = json.load(f)
            chk("既有建议保留(不覆盖 team-builder 写的条目)",
                any(e.get("id") == "sug-01" for e in entries))
            chk("cockpit 提案写入", any(e.get("id") == "cockpit-t-1" for e in entries))
            chk("重复调用去重", sum(1 for e in entries if e.get("id") == "cockpit-t-1") == 1)
        finally:
            for k, v in saved.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v

    print(f"apply appliers selftest: {ok} 过 · {len(fail)} 败")
    for f in fail:
        print(f"  ✗ {f}")
    return not fail


def main(argv=None):
    ap = argparse.ArgumentParser(description="OPC Cockpit 意图流 applier(M1b)")
    ap.add_argument("--bus", default=DEFAULT_BUS)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)

    if a.selftest:
        return 0 if (intents.selftest() and selftest_appliers()) else 1

    res = run(a.bus, dry_run=a.dry_run)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    if res["rejected"]:
        print(f"\n⚠ {len(res['rejected'])} 条被拒(已留痕到 {STATE})", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
