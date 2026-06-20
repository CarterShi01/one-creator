#!/usr/bin/env python3
"""gen-profiles.py — 从 roster v2 物化 NATIVE Hermes profile 分发样板(ADR 0034 元模型 v2)。

v2 起:roster 是中立顶点,资源经 selector 绑定+编译期压平(roster_v2.resolve_resources);
role 能力面是 A2A-native descriptor,这里渲染成两份投影:
  · profile.yaml.description  = render_hermes_description(descriptor)  ← 原生 kanban_decompose 路由面
  · .gen/agent-cards/<role>.json = render_agent_card(...)             ← A2A 对外名片(导出=恒等)

每个角色产出 .gen/profiles/<role>/:
  · SOUL.md             ← roles/<role>.md
  · profile.yaml        ← name + description(渲染串)+ external_bridge marker
  · config.overrides.yaml ← model + toolsets(resolved)+ agent.disabled_toolsets + mcp_servers(resolved→tools.yaml 端点)
  · distribution.yaml   ← native manifest
  · resources.json      ← 压平后的 {skills,mcp,plugins,toolsets}(install-team / cc-adapter 消费,不再 re-parse roster)
另:.gen/roles.tsv(name|tier|hand,install-team 角色清单)· .gen/agent-cards/<role>.json

hand != none → external_bridge(human-driven CC);handoff dispatcher 据此分流。可重跑(从头重建 .gen/)。
用法:python3 gen-profiles.py [<roster.yaml>]   # 默认 team/roster.yaml
"""
import json
import os
import shutil
import sys

import yaml

import roster_v2 as rv2

TEAM = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_GEN_ROOT = os.path.join(TEAM, ".gen")
# GEN/CARDS 在 main() 内根据 gen_root 重新计算(Sprint 4.P2:--check 模式重定向到 tmpdir)
GEN = os.path.join(DEFAULT_GEN_ROOT, "profiles")
CARDS = os.path.join(DEFAULT_GEN_ROOT, "agent-cards")

DIST_TMPL = {
    "version": "0.1.0",
    "hermes_requires": ">=0.13.0",
    "author": "one-creator",
    "license": "MIT",
    "distribution_owned": ["SOUL.md", "skills/"],
}


def main(roster_path=None, gen_root=None):
    """Sprint 4.P2 起加 gen_root 重定向(--check 模式写到 tmpdir 后对比 .gen/)。"""
    global GEN, CARDS  # noqa: PLW0603 — explicit module-level redirect for sub-callers
    if gen_root:
        GEN = os.path.join(gen_root, "profiles")
        CARDS = os.path.join(gen_root, "agent-cards")
    else:
        GEN = os.path.join(DEFAULT_GEN_ROOT, "profiles")
        CARDS = os.path.join(DEFAULT_GEN_ROOT, "agent-cards")

    roster = rv2.load_roster(roster_path or os.path.join(TEAM, "roster.yaml"))
    defaults = roster.get("defaults", {}) or {}
    tools = (yaml.safe_load(open(os.path.join(TEAM, "tools.yaml"), encoding="utf-8")) or {}).get("tools", {}) or {}

    for d in (GEN, CARDS):
        if os.path.isdir(d):
            shutil.rmtree(d)
    os.makedirs(CARDS, exist_ok=True)

    n = ext = 0
    rows = []  # name|tier|hand —— install-team 角色清单真相源
    for r in roster.get("roles", []):
        role = r.get("name")
        soul_src = os.path.join(TEAM, "roles", f"{role}.md")
        if not role or not os.path.isfile(soul_src):
            continue

        labels = rv2.effective_labels(r, defaults)
        hand = labels.get("hand")
        is_external = hand not in (None, "none")
        res = rv2.resolve_resources(r, roster)
        descriptor = r.get("descriptor", {}) or {}
        desc = rv2.render_hermes_description(descriptor)

        d = os.path.join(GEN, role)
        os.makedirs(os.path.join(d, "skills"), exist_ok=True)

        # SOUL.md = persona
        soul = open(soul_src, encoding="utf-8").read().rstrip() + "\n"
        open(os.path.join(d, "SOUL.md"), "w", encoding="utf-8").write(soul)

        # profile.yaml — ★路由面(render_hermes_description 的投影)
        prof = {
            "name": role,
            "description": desc,
            "description_auto": False,
            "external_bridge": bool(is_external),
        }
        with open(os.path.join(d, "profile.yaml"), "w", encoding="utf-8") as f:
            yaml.safe_dump(prof, f, allow_unicode=True, sort_keys=False)

        # config overrides(install-team merge 进 native config.yaml)
        cfg = {
            "model": {"default": r.get("model", defaults.get("model"))},
            "toolsets": res["toolset"],
            "agent": {"disabled_toolsets": r.get("disabled_toolsets", [])},
            "mcp_servers": {
                name: {"url": tools[name]["endpoint"]} for name in res["mcp"] if name in tools
            },
        }
        with open(os.path.join(d, "config.overrides.yaml"), "w", encoding="utf-8") as f:
            yaml.safe_dump(cfg, f, allow_unicode=True, sort_keys=False)

        # distribution.yaml
        dist = dict(name=role, description=desc, **DIST_TMPL)
        with open(os.path.join(d, "distribution.yaml"), "w", encoding="utf-8") as f:
            yaml.safe_dump(dist, f, allow_unicode=True, sort_keys=False)

        # resources.json — 压平资源(install-team/cc-adapter 消费,不再 re-parse roster)
        with open(os.path.join(d, "resources.json"), "w", encoding="utf-8") as f:
            json.dump({"skills": res["skill"], "plugins": res["plugin"], "mcp": res["mcp"], "toolsets": res["toolset"]},
                      f, ensure_ascii=False, indent=2)

        # A2A Agent Card(对外名片,导出=恒等)
        card = rv2.render_agent_card(role, descriptor, labels=labels)
        with open(os.path.join(CARDS, f"{role}.json"), "w", encoding="utf-8") as f:
            json.dump(card, f, ensure_ascii=False, indent=2)

        rows.append(f"{role}|{labels.get('tier', 'default')}|{hand or 'none'}")
        n += 1
        ext += is_external

    with open(os.path.join(os.path.dirname(GEN), "roles.tsv"), "w", encoding="utf-8") as f:
        f.write("\n".join(rows) + ("\n" if rows else ""))
    print(f"gen-profiles(v2/ADR 0034): 生成 {n} 个 profile distribution(其中 {ext} 个 external_bridge)"
          f" + {n} 张 A2A Agent Card → .gen/profiles/<role>/ + .gen/agent-cards/ + .gen/roles.tsv")


def _check_drift():
    """Sprint 4.P2:生成到 tmpdir,与现有 .gen/ 做完整文件树 diff;漂移 exit 1。
    用法:`python3 gen-profiles.py --check`,挂 CI 守"声明改动 → .gen/ 必须重生"不变式。"""
    import filecmp
    import tempfile
    tmp = tempfile.mkdtemp(prefix="oc-genprofiles-check-")
    try:
        main(gen_root=tmp)
    except Exception as e:  # noqa: BLE001
        print(f"❌ gen-profiles 在 --check 模式下挂了:{e}", file=sys.stderr)
        shutil.rmtree(tmp, ignore_errors=True)
        sys.exit(1)

    real = DEFAULT_GEN_ROOT
    if not os.path.isdir(real):
        print(f"❌ 实际 .gen/ 目录不存在: {real}\n   先跑一次 `python3 gen-profiles.py` 生成,"
              f"然后 commit .gen/,再跑 --check 守漂移", file=sys.stderr)
        shutil.rmtree(tmp, ignore_errors=True)
        sys.exit(1)

    def _walk_diff(d1, d2, rel=""):
        """递归对比 d1(tmpdir) vs d2(实际),返回 [(kind, rel_path), ...]。"""
        diffs = []
        if not (os.path.isdir(d1) and os.path.isdir(d2)):
            diffs.append(("MISSING_DIR", rel or "<root>"))
            return diffs
        cmp = filecmp.dircmp(d1, d2)
        for nm in cmp.left_only:
            diffs.append(("ONLY_IN_FRESH(声明新加,未 regen)", os.path.join(rel, nm)))
        for nm in cmp.right_only:
            diffs.append(("ONLY_IN_REAL(声明已删,.gen/ 残留)", os.path.join(rel, nm)))
        for nm in cmp.diff_files:
            diffs.append(("DIFF(声明改动未 regen)", os.path.join(rel, nm)))
        for nm in cmp.funny_files:
            diffs.append(("FUNNY(无法对比)", os.path.join(rel, nm)))
        for sub in cmp.common_dirs:
            diffs.extend(_walk_diff(os.path.join(d1, sub), os.path.join(d2, sub),
                                    os.path.join(rel, sub)))
        return diffs

    # 只关心 gen-profiles 自己的三个产物(.gen/ 还有 gen-roster-view 等别的脚本产物,不归我管)
    diffs = []
    for sub in ("profiles", "agent-cards"):
        diffs.extend(_walk_diff(os.path.join(tmp, sub), os.path.join(real, sub), sub))
    # roles.tsv 单文件
    fresh_tsv = os.path.join(tmp, "roles.tsv")
    real_tsv = os.path.join(real, "roles.tsv")
    if os.path.isfile(fresh_tsv) and os.path.isfile(real_tsv):
        if not filecmp.cmp(fresh_tsv, real_tsv, shallow=False):
            diffs.append(("DIFF(声明改动未 regen)", "roles.tsv"))
    elif os.path.isfile(fresh_tsv) != os.path.isfile(real_tsv):
        diffs.append(("DIFF(声明改动未 regen)", "roles.tsv (存在性不一致)"))
    if diffs:
        print("❌ team/.gen/ 与 roster/tools/roles 声明漂移(改了 roster.yaml/tools.yaml/roles/* 但没"
              "重跑 gen-profiles)\n  修法:repo 根 `python3 team/scripts/gen-profiles.py` 并 commit .gen/")
        for kind, path in diffs[:40]:   # 最多列 40 条,够定位
            print(f"  · [{kind}] {path}")
        if len(diffs) > 40:
            print(f"  ... 共 {len(diffs)} 处漂移,只列前 40")
        shutil.rmtree(tmp, ignore_errors=True)
        sys.exit(1)

    print(f"✅ gen-profiles --check:team/.gen/ 与声明一致(无漂移)")
    shutil.rmtree(tmp, ignore_errors=True)
    sys.exit(0)


if __name__ == "__main__":
    flags = [a for a in sys.argv[1:] if a.startswith("-")]
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    if "--check" in flags:
        _check_drift()
    main(args[0] if args else None)
