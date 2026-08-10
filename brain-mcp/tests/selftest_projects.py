#!/usr/bin/env python3
"""selftest:projects 注册表 + 中心项目记忆 + project.py 反查 + projects_sync 建壳。

全程临时根(OC_PROJECTS_ROOT / OC_MEMORY_ROOT / HERMES_WEBUI_STATE_DIR / OC_WORKSPACE_ROOT),
不碰真 hermes-home。本机独立可跑:python3 brain-mcp/selftest_projects.py
"""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # restructure: tests/ → brain-mcp 根(import _paths 解析)
import _paths  # noqa: F401,E402  (restructure: 子目录入 sys.path)

_fails = []


def check(desc, cond, got=None):
    print(("  ✓ " if cond else "  ✗ ") + desc + ("" if cond else f"  | got: {got!r}"))
    if not cond:
        _fails.append(desc)


def main():
    tmp = tempfile.mkdtemp(prefix="oc-projtest-")
    os.environ["OC_PROJECTS_ROOT"] = os.path.join(tmp, "projects")
    os.environ["OC_MEMORY_ROOT"] = os.path.join(tmp, "memory")
    os.environ["HERMES_WEBUI_STATE_DIR"] = os.path.join(tmp, "webui")
    os.environ["OC_WORKSPACE_ROOT"] = os.path.join(tmp, "workspace")
    os.environ["HERMES_HOME"] = tmp   # 隔离 _hermes_home()(materialize 写 profiles 目录),不碰真 hermes-home
    # ADR 0069:声明层也得隔离 —— 否则 list_all() 会把真 repo 的 project/.gen 并进来。
    os.environ["OC_PROJECT_DECL"] = os.path.join(tmp, "projects.v1.json")
    os.makedirs(os.environ["OC_WORKSPACE_ROOT"], exist_ok=True)

    import projects_registry as reg
    import memory_tools as mem
    import project_scope as P
    import projects_sync as sync
    mem.register_projects(root=reg.root, list_all=reg.list_all)

    # ── 1. 注册表 write/read/ensure/list/反查 ──────────────────────────────
    missing_monge = os.path.join(tmp, "missing-workspace", "monge-ai")
    reg.write("monge-ai", {"slug": "monge-ai", "local_workdir": missing_monge,
                           "remote": False})
    r = reg.read("monge-ai")
    check("registry write/read round-trip", r and r["slug"] == "monge-ai", r)
    check("registry board 默认 = slug", r.get("board") == "monge-ai", r)
    check("registry remote=false 解析为布尔", r.get("remote") is False, r.get("remote"))

    reg.write("mogo-remote", {"slug": "mogo-remote", "remote": True,
                              "local_workdir": os.path.join(os.environ["OC_WORKSPACE_ROOT"], "mogo-remote"),
                              "remote_host": "windows-vps"})
    rr = reg.read("mogo-remote")
    check("registry remote=true 解析为布尔", rr.get("remote") is True, rr.get("remote"))

    # ensure 幂等:不覆盖既有 board,补缺失 note
    reg.ensure("monge-ai", board="SHOULD-NOT-OVERWRITE", note="added")
    r2 = reg.read("monge-ai")
    check("ensure 不覆盖既有键(board)", r2.get("board") == "monge-ai", r2.get("board"))
    check("ensure 补缺失键(note)", r2.get("note") == "added", r2.get("note"))

    slugs = sorted(x["slug"] for x in reg.list_all())
    check("list_all 列出全部", slugs == ["mogo-remote", "monge-ai"], slugs)

    check("slug_for_workdir 反查命中", reg.slug_for_workdir(missing_monge) == "monge-ai",
          reg.slug_for_workdir(missing_monge))
    check("slug_for_workdir 未注册 → None", reg.slug_for_workdir("/nope/x") is None,
          reg.slug_for_workdir("/nope/x"))

    # ── 1b. 声明层合并读(ADR 0069)───────────────────────────────
    check("无声明文件 → declarations() 静默降级为 {}", reg.declarations() == {}, reg.declarations())

    json.dump({"schema_version": 1, "projects": [
        {"slug": "monge-ai", "board": "monge-ai", "title": "Monge AI",
         "category": "venture", "division": "product", "exposure": "private",
         "description": "传统蒙古文方向的 AI 产品"},
        {"slug": "declared-only", "board": "declared-only", "title": "Declared Only",
         "category": "lab", "exposure": "public", "description": "声明了但本手未物化"},
    ]}, open(os.environ["OC_PROJECT_DECL"], "w", encoding="utf-8"), ensure_ascii=False)

    rm = reg.read("monge-ai")
    check("read 叠上声明字段(title/category/description)",
          rm.get("title") == "Monge AI" and rm.get("category") == "venture"
          and "蒙古文" in (rm.get("description") or ""), rm)
    check("read 仍保留物化层字段(local_workdir)",
          rm.get("local_workdir") == missing_monge, rm.get("local_workdir"))
    check("read 对未物化项目仍返回 None(projects_sync 靠它判 seed)",
          reg.read("declared-only") is None, reg.read("declared-only"))

    slugs2 = sorted(x["slug"] for x in reg.list_all())
    check("list_all = 物化 ∪ 声明(按需物化)",
          slugs2 == ["declared-only", "mogo-remote", "monge-ai"], slugs2)
    donly = [x for x in reg.list_all() if x["slug"] == "declared-only"][0]
    check("声明-only 条目带声明字段、无本地句柄",
          donly.get("exposure") == "public" and not donly.get("local_workdir"), donly)

    # ★ 单向下行:声明字段绝不回灌 project.yaml(否则两层各採一份 = 漂移复发)
    reg.ensure("monge-ai", note="roundtrip")
    raw = open(reg.yaml_path("monge-ai"), encoding="utf-8").read()
    check("ensure 后 project.yaml 不含声明字段(title/category/description/exposure)",
          all(k not in raw for k in ("title:", "category:", "description:", "exposure:")), raw)
    check("剥离后物化字段完好", ("local_workdir: %s" % missing_monge) in raw, raw)

    # ── 2. 项目记忆落到中心 memory/<slug>/memory.md(不在 projects/)──────────
    mp = mem._project_file("monge-ai")
    check("项目记忆路径 = memory/<slug>/memory.md", mp.endswith("/memory/monge-ai/memory.md"), mp)
    check("项目记忆不在 projects/ 下", "/projects/" not in mp, mp)
    w = mem.write("脑记一条:蒙文 TTS 用 X", scope="project", slug="monge-ai", title="决策")
    check("项目记忆 write ok", w.get("ok") and os.path.isfile(mp), w)
    check("write 返回的 file 名干净", w.get("file") == "monge-ai/memory.md", w.get("file"))
    rd = mem.read(scope="project", slug="monge-ai")
    check("项目记忆 read 回得到内容", "蒙文 TTS" in rd["project"]["content"], rd["project"])
    srch = mem.search("蒙文", scope="project", slug="monge-ai")
    check("项目记忆 search 命中且 source 正确",
          srch["count"] >= 1 and srch["hits"][0]["source"] == "monge-ai/memory.md", srch)
    lst = mem.list_()
    check("list_ 经 registry 列项目(含 remote 标志)",
          any(p["slug"] == "mogo-remote" and p["remote"] for p in lst["projects"]), lst["projects"])

    # ── 3. project.slug_from_path 注册表反查优先(胜过 basename)────────────
    # 一个真实临时目录,basename 与注册表 slug 故意不同 → 反查应胜出
    weird = os.path.join(tmp, "weird-dir-name")
    os.makedirs(weird, exist_ok=True)
    reg.write("canonical-proj", {"slug": "canonical-proj", "local_workdir": weird, "remote": False})
    got = P.slug_from_path(weird)
    check("slug_from_path 注册表反查胜过 basename", got == "canonical-proj", got)
    # 未注册目录 → 回退 basename
    plain = os.path.join(tmp, "plain-proj")
    os.makedirs(plain, exist_ok=True)
    check("slug_from_path 未注册 → basename 兜底", P.slug_from_path(plain) == "plain-proj",
          P.slug_from_path(plain))

    # ── 4. projects_sync:seed + 建壳 + 写全局 workspaces.json ───────────────
    # 造一个现有 workspaces.json(含 Home 根 + 一个本地项目)供 seed
    gw = sync._global_workspaces_file()
    os.makedirs(os.path.dirname(gw), exist_ok=True)
    local_real = os.path.join(os.environ["OC_WORKSPACE_ROOT"], "idea-evl")
    os.makedirs(local_real, exist_ok=True)
    json.dump([{"path": os.environ["OC_WORKSPACE_ROOT"], "name": "Home"},
               {"path": local_real, "name": "idea-evl"}],
              open(gw, "w"), ensure_ascii=False)
    seeded = sync.seed_from_workspaces(dry=False)
    check("seed 跳过 Home 根、只引导项目", [s[0] for s in seeded] == ["idea-evl"], seeded)
    check("seed 后注册表有 idea-evl(本地)", (reg.read("idea-evl") or {}).get("remote") is False,
          reg.read("idea-evl"))

    rep = sync.sync(dry=False)
    # 远程项目 mogo-remote 应建出壳 + .oc 指针
    stub = reg.read("mogo-remote")["local_workdir"]
    check("远程项目建出壳目录", os.path.isdir(stub), stub)
    # ADR 0039:统一锚 = .oc/project(一行 slug),非旧 .oc/project.yaml
    anchor = os.path.join(stub, ".oc", "project")
    check("壳内有 .oc/project 锚", os.path.isfile(anchor), anchor)
    import project_scope as proj
    check("壳锚 slug 正确(project._marker_slug)", proj._marker_slug(stub) == "mogo-remote", proj._marker_slug(stub))
    check("壳内有 REMOTE-PROJECT.md 说明", os.path.isfile(os.path.join(stub, "REMOTE-PROJECT.md")), stub)

    # 全局 workspaces.json:含 idea-evl(本地真目录)+ mogo-remote(壳),不含缺 clone 的
    final = json.load(open(gw))
    paths = {w["path"]: w["name"] for w in final}
    check("workspaces 含本地真项目 idea-evl", local_real in paths, list(paths))
    check("workspaces 含远程壳 mogo-remote", stub in paths, list(paths))
    # monge-ai 的 local_workdir 在临时环境不存在 → 应被 warn、不登记。
    # 不能用 /workspace/monge-ai:核心容器里 /workspace 可能挂着真实项目,会让测试碰外部状态。
    check("本地缺 clone 的项目不登记(monge-ai)",
          missing_monge not in paths and ("monge-ai", missing_monge) in
          [(s, p) for s, p in rep["local_missing"]], rep["local_missing"])

    # ── 5. materialize_views:registry × squad → 全局(全部)+ per-profile scoped(实文件)─────
    for pslug in ("one-creator", "idea-factory"):
        wd = os.path.join(os.environ["OC_WORKSPACE_ROOT"], pslug)
        os.makedirs(wd, exist_ok=True)
        reg.write(pslug, {"slug": pslug, "local_workdir": wd, "remote": False})

    def _wsq(slug, profiles):   # 写 squad.yaml(enabled.profiles)
        p = reg.squad_path(slug)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, "w").write("enabled:\n  profiles:\n" + "".join(f"  - {x}\n" for x in profiles))
    _wsq("one-creator", ["team-builder"])         # 元角色进 one-creator
    _wsq("idea-factory", ["ruthless-vc"])       # 项目级角色进 idea-factory

    prof_dir = os.path.join(tmp, "profiles")
    for r in ("team-builder", "ruthless-vc", "security"):
        os.makedirs(os.path.join(prof_dir, r), exist_ok=True)

    sync.materialize_views(dry=False)

    def _names(prof):
        f = os.path.join(prof_dir, prof, "webui_state", "workspaces.json")
        return [w["name"] for w in json.load(open(f))] if os.path.isfile(f) else []
    check("materialize: team-builder 视图含 one-creator(在其 squad)", "one-creator" in _names("team-builder"), _names("team-builder"))
    check("materialize: team-builder 不含 idea-factory(scope 隔离)", "idea-factory" not in _names("team-builder"), _names("team-builder"))
    check("materialize: ruthless-vc 仅 idea-factory(项目粒度 scope)",
          "idea-factory" in _names("ruthless-vc") and "one-creator" not in _names("ruthless-vc"), _names("ruthless-vc"))
    check("materialize: security(空 squad)无任何项目",
          "one-creator" not in _names("security") and "idea-factory" not in _names("security"), _names("security"))
    g2 = [w["name"] for w in json.load(open(sync._global_workspaces_file()))]
    check("materialize: 全局含全部本地项目", "one-creator" in g2 and "idea-factory" in g2, g2)
    aof = os.path.join(prof_dir, "team-builder", "webui_state", "workspaces.json")
    check("materialize: 写实文件非软链(根治跨容器 dangling)", os.path.isfile(aof) and not os.path.islink(aof), aof)

    print()
    if _fails:
        print(f"❌ {len(_fails)} 项失败")
        for d in _fails:
            print("   -", d)
        sys.exit(1)
    print("✅ 全部通过(projects 注册表 + 中心记忆 + 反查 + 建壳)")


if __name__ == "__main__":
    main()
