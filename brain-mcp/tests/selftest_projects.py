#!/usr/bin/env python3
"""selftest: the projects registry + centralized project memory +
project.py reverse lookup + projects_sync shell creation.

Uses explicit isolated test pins throughout; never touches real
Storage or a provider Home. Runs standalone on this machine:
python3 brain-mcp/tests/selftest_projects.py
"""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # restructure: tests/ -> brain-mcp root (resolves import _paths)
import _paths  # noqa: F401,E402  (restructure: subdirectory added to sys.path)

_fails = []


def check(desc, cond, got=None):
    print(("  ✓ " if cond else "  ✗ ") + desc + ("" if cond else f"  | got: {got!r}"))
    if not cond:
        _fails.append(desc)


def main():
    tmp = tempfile.mkdtemp(prefix="oc-projtest-")
    os.environ["OC_PROJECTS_ROOT"] = os.path.join(tmp, "projects")
    os.environ["OC_MEMORY_ROOT"] = os.path.join(tmp, "memory")
    os.environ["OC_CURATED_MEMORY_ROOT"] = os.path.join(tmp, "provider-memory")
    os.environ["HERMES_WEBUI_STATE_DIR"] = os.path.join(tmp, "webui")
    os.environ["OC_WORKSPACE_ROOT"] = os.path.join(tmp, "workspace")
    os.environ["HERMES_HOME"] = tmp   # explicit provider test pin (materialize writes profiles here)
    # The declaration layer also needs isolation -- otherwise list_all() would merge in the real repo's project/.gen.
    os.environ["OC_PROJECT_DECL"] = os.path.join(tmp, "projects.v1.json")
    os.makedirs(os.environ["OC_WORKSPACE_ROOT"], exist_ok=True)

    import projects_registry as reg
    import memory_tools as mem
    import project_scope as P
    import projects_sync as sync
    mem.register_projects(root=reg.root, list_all=reg.list_all)

    # -- 1. registry write/read/ensure/list/reverse-lookup --------------------------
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

    # ensure is idempotent: never overwrites an existing board, only fills in a missing note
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

    # -- 1b. declaration-layer merged read --------------------------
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
    check("read 对未物化项目仍返回 None（声明不冒充运行记录）",
          reg.read("declared-only") is None, reg.read("declared-only"))

    slugs2 = sorted(x["slug"] for x in reg.list_all())
    check("list_all = 物化 ∪ 声明(按需物化)",
          slugs2 == ["declared-only", "mogo-remote", "monge-ai"], slugs2)
    donly = [x for x in reg.list_all() if x["slug"] == "declared-only"][0]
    check("声明-only 条目带声明字段、无本地句柄",
          donly.get("exposure") == "public" and not donly.get("local_workdir"), donly)

    # * One-way downstream flow: declared fields never flow back into project.yaml (otherwise both layers would each end up with their own copy, and drift would recur)
    reg.ensure("monge-ai", note="roundtrip")
    raw = open(reg.yaml_path("monge-ai"), encoding="utf-8").read()
    check("ensure 后 project.yaml 不含声明字段(title/category/description/exposure)",
          all(k not in raw for k in ("title:", "category:", "description:", "exposure:")), raw)
    check("剥离后物化字段完好", ("local_workdir: %s" % missing_monge) in raw, raw)

    # -- 2. project memory lands under the central memory/<slug>/memory.md (not under projects/) --------------------------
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

    # -- 3. project.slug_from_path prefers the registry reverse-lookup (over basename) --------------------------
    # A real temp directory whose basename deliberately differs from the registry slug -> the reverse lookup should win
    weird = os.path.join(tmp, "weird-dir-name")
    os.makedirs(weird, exist_ok=True)
    reg.write("canonical-proj", {"slug": "canonical-proj", "local_workdir": weird, "remote": False})
    got = P.slug_from_path(weird)
    check("slug_from_path 注册表反查胜过 basename", got == "canonical-proj", got)
    # Unregistered directory -> falls back to basename
    plain = os.path.join(tmp, "plain-proj")
    os.makedirs(plain, exist_ok=True)
    check("slug_from_path 未注册 → basename 兜底", P.slug_from_path(plain) == "plain-proj",
          P.slug_from_path(plain))

    # -- 4. projects_sync: create shells + write the Provider's native workspaces.json --------------------------
    # Construct a pre-existing workspaces.json to verify non-project Home entries are preserved.
    gw = sync._global_workspaces_file()
    os.makedirs(os.path.dirname(gw), exist_ok=True)
    local_real = os.path.join(os.environ["OC_WORKSPACE_ROOT"], "idea-evl")
    os.makedirs(local_real, exist_ok=True)
    json.dump([{"path": os.environ["OC_WORKSPACE_ROOT"], "name": "Home"},
               {"path": local_real, "name": "idea-evl"}],
              open(gw, "w"), ensure_ascii=False)
    reg.write("idea-evl", {"slug": "idea-evl", "local_workdir": local_real,
                           "remote": False})

    rep = sync.sync(dry=False)
    # The remote project mogo-remote should get a shell + .oc pointer built for it
    stub = reg.read("mogo-remote")["local_workdir"]
    check("远程项目建出壳目录", os.path.isdir(stub), stub)
    # The unified anchor is .oc/project (a single-line slug), not the old .oc/project.yaml
    anchor = os.path.join(stub, ".oc", "project")
    check("壳内有 .oc/project 锚", os.path.isfile(anchor), anchor)
    import project_scope as proj
    check("壳锚 slug 正确(project._marker_slug)", proj._marker_slug(stub) == "mogo-remote", proj._marker_slug(stub))
    check("壳内有 REMOTE-PROJECT.md 说明", os.path.isfile(os.path.join(stub, "REMOTE-PROJECT.md")), stub)

    # The global workspaces.json includes idea-evl (a real local directory) + mogo-remote (a shell), but excludes anything missing its clone
    final = json.load(open(gw))
    paths = {w["path"]: w["name"] for w in final}
    check("workspaces 含本地真项目 idea-evl", local_real in paths, list(paths))
    check("workspaces 含远程壳 mogo-remote", stub in paths, list(paths))
    # monge-ai's local_workdir doesn't exist in the temp environment ->
    # it should be warned about and not registered.
    # Can't use /workspace/monge-ai: the core container's /workspace may
    # have a real project mounted, which would let the test touch
    # external state.
    check("本地缺 clone 的项目不登记(monge-ai)",
          missing_monge not in paths and ("monge-ai", missing_monge) in
          [(s, p) for s, p in rep["local_missing"]], rep["local_missing"])

    # -- 5. materialize_views: registry x squad -> global (everything) + per-profile scoped (real files) --------------------------
    for pslug in ("one-creator", "idea-factory"):
        wd = os.path.join(os.environ["OC_WORKSPACE_ROOT"], pslug)
        os.makedirs(wd, exist_ok=True)
        reg.write(pslug, {"slug": pslug, "local_workdir": wd, "remote": False})

    def _wsq(slug, profiles):   # write squad.yaml (enabled.profiles)
        p = reg.squad_path(slug)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, "w").write("enabled:\n  profiles:\n" + "".join(f"  - {x}\n" for x in profiles))
    _wsq("one-creator", ["team-builder"])         # meta-role goes into one-creator
    _wsq("idea-factory", ["ruthless-vc"])       # project-level role goes into idea-factory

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
