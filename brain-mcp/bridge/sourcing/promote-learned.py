#!/usr/bin/env python3
"""promote-learned.py — 搬运:把【候选区】某条 skill 搬进【资源中心】(人工门)。

候选区 = 角色 profile 里 Hermes 每周自学攒下的 skill(profiles/<role>/skills/)。它们先蹲在那,
你看顺眼的才搬进资源中心(team 唯一真相源),搬进去之后跟普通声明 skill 一样被 install-team 发下去。

做法:找到 profiles/<role>/skills 下名为 <skill> 的 SKILL.md → 复用 learn-skill.py 写进资源中心
(team/core/skills/ + resources.yaml,带 labels 绑定)→ 删掉原候选副本。已在资源中心则报错。

用法:
  promote-learned.py --role dev --skill <name>
     [--division engineering] [--hand '*'] [--project '*'] [--force] [--dry-run]
     [--hermes-home <dir>]
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))


def _repo_root(start):
    # restructure: sourcing 迁入 brain-mcp/bridge/sourcing/;向上找含 team/+brain-mcp/ 的 repo 根(深度无关)
    d = start
    while d != os.path.dirname(d):
        if os.path.isdir(os.path.join(d, "team")) and os.path.isdir(os.path.join(d, "brain-mcp")):
            return d
        d = os.path.dirname(d)
    return os.path.dirname(os.path.dirname(os.path.dirname(start)))  # 兜底:sourcing→bridge→brain-mcp→repo


REPO = _repo_root(HERE)
sys.path.insert(0, os.path.join(REPO, "team"))   # ADR 0055:走 materialize 公共门
from materialize import api  # noqa: E402
oc_paths = api.paths  # OC 母项目台账规范路径(单一真相源)


def _role_division(role):
    try:
        roster = yaml.safe_load(open(os.path.join(REPO, "team", "core", "roster.yaml"), encoding="utf-8"))
        for node in roster.get("roles", roster.get("nodes", [])) or []:
            if node.get("name") == role:
                return (node.get("labels") or {}).get("division") or "engineering"
    except Exception:  # noqa: BLE001
        pass
    return "engineering"


def _resolve_home(arg):
    """找到真正有 profiles/ 的 hermes-home(主树=REPO/hermes-home;容器=/home/hermes/.hermes)。
    让 team-builder / 创始人在任何机器跑都不用纠结路径。"""
    for h in (arg, os.environ.get("HERMES_HOME"), os.path.expanduser("~/.hermes"), "/home/hermes/.hermes"):
        if h and os.path.isdir(os.path.join(h, "profiles")):
            return h
    return arg


def _find_candidate(home, role, skill):
    """在 profiles/<role>/skills 下找名为 <skill> 的目录(含 SKILL.md)。返回 SKILL.md 路径或 None。"""
    base = os.path.join(home, "profiles", role, "skills")
    for root, dirs, files in os.walk(base):
        if os.path.basename(root) == skill and "SKILL.md" in files:
            return os.path.join(root, "SKILL.md")
    return None


def main(argv):
    ap = argparse.ArgumentParser(description="搬运:候选区 skill → 资源中心(人工门)")
    ap.add_argument("--role", required=True)
    ap.add_argument("--skill", required=True, help="候选 skill 的目录名(= name)")
    ap.add_argument("--division", default=None)
    ap.add_argument("--hand", default="*")
    ap.add_argument("--project", default="*")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--hermes-home", default=os.environ.get("HERMES_HOME", os.path.join(REPO, "hermes-home")))
    ap.add_argument("--team-dir", default=os.path.join(REPO, "team"))
    a = ap.parse_args(argv)
    a.hermes_home = _resolve_home(a.hermes_home)

    src = _find_candidate(a.hermes_home, a.role, a.skill)
    if not src:
        print(json.dumps({"error": f"候选区里没找到 {a.role}/{a.skill}(profiles/{a.role}/skills/.../{a.skill}/SKILL.md)"},
                         ensure_ascii=False)); sys.exit(1)
    content = open(src, encoding="utf-8").read()

    # E10 确定性安全底线(ADR 0052/0053):LLM 5 维评估(skill-eval-gate)在 team-builder agent 侧,
    # 这里只兜【安全一票否决】—— 命中 secret/破坏性命令即硬 block,--force 方可越过。
    import re as _re
    _DANGER = [r'-----BEGIN [A-Z ]*PRIVATE KEY', r'AKIA[0-9A-Z]{16}', r'sk-[A-Za-z0-9-]{20,}',
               r'rm\s+-rf\s+/', r'curl[^\n]*\|\s*(sh|bash)']   # sk- 含连字符覆盖 sk-ant-/sk-proj-;不含 eval( (markdown 常见误伤)
    _hit = [p for p in _DANGER if _re.search(p, content)]
    if _hit and not a.force:
        print(json.dumps({"error": f"eval-gate 安全底线 block:命中危险模式 {_hit};人工核实后 --force 方可越过",
                          "verdict": "block"}, ensure_ascii=False)); sys.exit(2)

    # desc 从 frontmatter 取
    desc = a.skill
    if content.startswith("---"):
        try:
            fm = yaml.safe_load(content.split("---", 2)[1]) or {}
            desc = fm.get("description") or a.skill
        except Exception:  # noqa: BLE001
            pass
    div = a.division or _role_division(a.role)

    with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8") as tf:
        tf.write(content); draft = tf.name
    cmd = [sys.executable, os.path.join(HERE, "learn-skill.py"),
           "--name", a.skill, "--content-file", draft, "--desc", str(desc),
           "--hand", a.hand, "--project", a.project, "--division", div, "--from", "candidate",
           "--team-dir", a.team_dir]
    if a.force:
        cmd.append("--force")
    if a.dry_run:
        cmd.append("--dry-run")
    r = subprocess.run(cmd, capture_output=True, text=True)
    os.unlink(draft)
    try:
        res = json.loads(r.stdout)
    except Exception:  # noqa: BLE001
        res = {"error": (r.stderr or r.stdout)[-300:]}
    # 写进资源中心成功 → 删候选副本(内容已进 as-code,可溯)+ 从候选台账删该条(红点减一)
    if res.get("ok") and not a.dry_run:
        shutil.rmtree(os.path.dirname(src), ignore_errors=True)
        res["removed_candidate"] = os.path.relpath(os.path.dirname(src), a.hermes_home)
        _led = oc_paths.oc_ledger(a.hermes_home, ".oc-candidates.json")
        if os.path.isfile(_led):
            try:
                _data = [e for e in json.load(open(_led, encoding="utf-8"))
                         if not (isinstance(e, dict) and e.get("role") == a.role and e.get("skill") == a.skill)]
                json.dump(_data, open(_led, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
                res["ledger_updated"] = True
            except Exception:  # noqa: BLE001
                pass
        # 刷新 portal.json(webui 红点减一)— best-effort
        _gp = os.path.join(REPO, "team", "materialize", "views", "gen-portal-view.py")
        if os.path.isfile(_gp):
            try:
                subprocess.run([sys.executable, _gp], capture_output=True, timeout=60)
            except Exception:  # noqa: BLE001
                pass
    print(json.dumps(res, ensure_ascii=False, indent=2))
    sys.exit(0 if "error" not in res else 1)


if __name__ == "__main__":
    main(sys.argv[1:])
