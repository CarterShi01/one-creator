#!/usr/bin/env python3
"""materialize.py — (kind×hand) 物化器(ADR 0045 P4 / capability-materialization §5)。

分工:ruler 投【标准件】内容原子(skill/mcp/rules);**本器管 ruler 投不了的【个性化 kind】真物化**——
  · cc-plugin → `claude plugin marketplace add` + `claude plugin install`(纯 CLI,无 LLM,**不走成本门**)
  · cc-workflow → 待真资源出现再加一格(不预建空 kind;ADR 0045/团队精简范式)

**单一真相**:install-team(批量)、self_supplement(projector)、未来 per-enable 三处共用 `plan_cc_plugins`,
不再各自内联重复(取代原 install-team.sh 内联 python)。计划(plan)与执行(apply)分离:plan 纯函数可单测、
apply 真跑 CLI(零计费)。

CLI:
  python3 materialize.py --emit-install-team <resources.json> <capability catalog>  # 印 MARKETPLACE/INSTALL/SKILLKIT 行(install-team.sh 消费)
  python3 materialize.py --apply <resources.json> <capability catalog> <config_dir> # 真跑 claude plugin ... 到 config_dir
  python3 materialize.py --selftest
"""
import json
import os
import subprocess
import sys

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
TEAM = HERE                                            # 向上找 team/(深度无关)
while os.path.basename(TEAM) != "team" and TEAM != os.path.dirname(TEAM):
    TEAM = os.path.dirname(TEAM)
REPO = os.path.dirname(TEAM)
RESOURCES = os.path.join(REPO, "capability", "core", "catalog.yaml")


def load_marketplaces(resources_yaml=None):
    """cc-plugin 装源目录(OC 别名 → {type, repo, name?})。ADR 0047:marketplace 是 Claude Code 专属机制,
    住 hands.yaml 的 claude-code 条目(不在通用 capability catalog 顶层)。"""
    p = os.path.join(TEAM, "core", "hands.yaml")   # ADR 0055:hands.yaml 迁 core/(声明层)
    d = yaml.safe_load(open(p, encoding="utf-8")) or {}
    return ((d.get("hands") or {}).get("claude-code") or {}).get("marketplaces", {}) or {}


def plan_cc_plugins(plugin_names, marketplaces):
    """cc-plugin 名单 + marketplace 目录 → {marketplace_add:[repo], install:[spec], skillkit:[repo]}。
    = 原 install-team.sh 内联逻辑的单一真相提取(行为逐字一致)。纯函数,不碰网络/磁盘。"""
    adds, installs, skillkit, seen = [], [], [], set()
    for entry in plugin_names or []:
        mkt, plugin = (entry.split("/", 1) + [None])[:2] if "/" in entry else (entry, None)
        if mkt == "official":
            # 官方源理论上"自动可用",但实测部分 CC 版本不自动注册 → 显式 add anthropics/claude-plugins-official
            if "official" not in seen:
                adds.append("anthropics/claude-plugins-official"); seen.add("official")
            if plugin:
                installs.append(f"{plugin}@claude-plugins-official")
            continue
        spec = marketplaces.get(mkt, {})
        if spec.get("type") == "github":
            market = spec.get("name", mkt)   # 实际注册名(claude plugin add 后的名),非 OC 别名
            if mkt not in seen:
                adds.append(spec["repo"]); seen.add(mkt)
            if plugin:
                installs.append(f"{plugin}@{market}")
        elif spec.get("type") == "skillkit":
            skillkit.append(spec["repo"])
    return {"marketplace_add": adds, "install": installs, "skillkit": skillkit}


# ── (kind × hand) 派发表(ADR 0045 §4 根因:物化缺这一层按 kind 派发)──
# 今天只 cc-plugin × claude-code 一格落地;cc-workflow / codex-* 出现真资源时各加一行。
def materialize_plan(resources, engine, marketplaces):
    """ruler 投不了的个性化 kind 的物化计划,按 (kind × hand) 派发。
    resources = 压平资源 {cc-plugin:[...], ...};engine = 执行手键(claude-code/codex)。
    返回 {kind: plan};空 = 无个性化资源 / 该手无对应物化器。"""
    plan = {}
    if engine == "claude-code":
        cc = resources.get("cc-plugin") or []
        if cc:
            plan["cc-plugin"] = plan_cc_plugins(cc, marketplaces)
    # codex / cc-workflow:待真资源 + 该手的物化器(不预建)
    return plan


def apply_cc_plugins(plan, config_dir):
    """真跑 cc-plugin 物化到 config_dir(CLAUDE_CONFIG_DIR):marketplace add + plugin install。
    纯 CLI(git clone + 写 config),**无 LLM、不走 cc-headless-guard 成本门、零计费**。
    返回 {marketplace_add:[{repo,rc}], install:[{spec,rc,err}], skillkit:[repo]}。"""
    env = {**os.environ, "CLAUDE_CONFIG_DIR": config_dir}
    out = {"marketplace_add": [], "install": [], "skillkit": list(plan.get("skillkit", []))}
    for repo in plan.get("marketplace_add", []):
        r = subprocess.run(["claude", "plugin", "marketplace", "add", repo],
                           env=env, capture_output=True, text=True)
        out["marketplace_add"].append({"repo": repo, "rc": r.returncode})
    for spec in plan.get("install", []):
        r = subprocess.run(["claude", "plugin", "install", spec],
                           env=env, capture_output=True, text=True)
        out["install"].append({"spec": spec, "rc": r.returncode,
                               "err": ("" if r.returncode == 0 else (r.stderr or r.stdout or "")[-200:])})
    return out


def _emit_install_team(res_json, res_yaml):
    """印 install-team.sh bash 消费的命令行(MARKETPLACE/INSTALL/SKILLKIT)——
    复数键 'plugins'(P3 保留的集合键)持 cc-plugin 名单。"""
    plugs = (json.load(open(res_json, encoding="utf-8")) or {}).get("plugins", []) or []
    plan = plan_cc_plugins(plugs, load_marketplaces(res_yaml))
    for repo in plan["marketplace_add"]:
        print(f"MARKETPLACE {repo}")
    for spec in plan["install"]:
        print(f"INSTALL {spec}")
    for repo in plan["skillkit"]:
        print(f"SKILLKIT {repo}")


def _selftest():
    mkts = {"superpowers": {"type": "github", "repo": "obra/superpowers", "name": "superpowers"},
            "anthropics-skills": {"type": "github", "repo": "anthropics/skills", "name": "anthropics-skills"},
            "marketingskills": {"type": "skillkit", "repo": "coreyhaines31/marketingskills"}}
    # official(自动注册名)+ github(别名→实际注册名)+ skillkit
    p = plan_cc_plugins(["official/commit-commands", "superpowers/superpowers",
                         "anthropics-skills/document-skills", "marketingskills"], mkts)
    ok = True

    def chk(name, cond):
        nonlocal ok
        print(("✓" if cond else "✗"), name)
        ok = ok and cond
    chk("official → marketplace anthropics/claude-plugins-official", "anthropics/claude-plugins-official" in p["marketplace_add"])
    chk("official install spec @claude-plugins-official", "commit-commands@claude-plugins-official" in p["install"])
    chk("github 别名 superpowers → repo obra/superpowers", "obra/superpowers" in p["marketplace_add"])
    chk("github install spec=plugin@注册名(不带 mkt 前缀)", "superpowers@superpowers" in p["install"])
    chk("marketplace 去重(seen)", p["marketplace_add"].count("anthropics/claude-plugins-official") == 1)
    chk("skillkit 分流", "coreyhaines31/marketingskills" in p["skillkit"])
    # (kind×hand) 派发:非 cc 手 / 无 cc-plugin → 空
    chk("materialize_plan codex 手 → 空(无 cc-plugin 物化器)", materialize_plan({"cc-plugin": ["x"]}, "codex", mkts) == {})
    chk("materialize_plan cc 手无 cc-plugin → 空", materialize_plan({"cc-plugin": []}, "claude-code", mkts) == {})
    chk("materialize_plan cc 手有 cc-plugin → 出 cc-plugin 计划",
        "cc-plugin" in materialize_plan({"cc-plugin": ["official/commit-commands"]}, "claude-code", mkts))
    print("\n" + ("== materialize selftest PASS ==" if ok else "== FAIL =="))
    return 0 if ok else 1


if __name__ == "__main__":
    a = sys.argv[1:]
    if a and a[0] == "--selftest":
        sys.exit(_selftest())
    if a and a[0] == "--emit-install-team" and len(a) >= 3:
        _emit_install_team(a[1], a[2]); sys.exit(0)
    if a and a[0] == "--apply" and len(a) >= 4:
        res, ry, cfg = a[1], a[2], a[3]
        plugs = (json.load(open(res, encoding="utf-8")) or {}).get("plugins", []) or []
        plan = plan_cc_plugins(plugs, load_marketplaces(ry))
        print(json.dumps(apply_cc_plugins(plan, cfg), ensure_ascii=False, indent=2))
        sys.exit(0)
    print(__doc__); sys.exit(2)
