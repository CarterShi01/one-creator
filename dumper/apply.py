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
    """第二道:memory 写入时 slug 必须是**已存在**的项目。

    第一道在 `intents.SLUG_RE`(挡路径穿越)—— 那是**安全边界**,永不放。

    ★ ADR 0071 重定义本道门的性质:它曾被写作「公网不许凭空建项目」—— 那是**功能限制**,
    已被推翻(公网现在能经 `target=project` 意图建项目)。保留它的真正理由变成**顺序要求**:
    先有项目再写记忆 —— 与私域完全一致(私域也是先 oc-init 再写 memory)。
    不拿掉它是因为:memory 意图带一个不存在的 slug,绝大多数是**笔误**;默许它自动建项目
    会种出一堆名字相近的垃圾项目(而建项目本身已经有显式意图了)。
    """
    slug = it.get("slug")
    if not slug:
        raise intents.Rejected("memory 写入需要 slug(项目维度记忆,scope=project)")
    _bootstrap.ensure_brain_mcp()          # 自足:不依赖调用方先引导过
    import projects_registry as reg
    known = {r.get("slug") for r in reg.list_all()}
    if slug not in known:
        raise intents.Rejected(
            f"slug 不在项目名册:{slug} —— 先提一条 target=project 的意图建项目再写记忆"
            f"(同私域:先 oc-init 再写 memory)")


# ── project:公网建/改项目声明(ADR 0071)────────────────────────────
def _project_core_dir():
    return os.path.join(_bootstrap.REPO, "project", "core")


def _valid_categories():
    import yaml
    p = os.path.join(_project_core_dir(), "labels.yaml")
    dims = (yaml.safe_load(open(p, encoding="utf-8")) or {}).get("dimensions", {}) or {}
    return set((dims.get("category", {}) or {}).get("values", []) or [])


def _valid_divisions():
    import yaml
    p = os.path.join(_bootstrap.REPO, "team", "core", "labels.yaml")
    if not os.path.isfile(p):
        return None
    dims = (yaml.safe_load(open(p, encoding="utf-8")) or {}).get("dimensions", {}) or {}
    return set((dims.get("division", {}) or {}).get("values", []) or [])


def _apply_project(it):
    """公网建/改项目 → 写**声明层** `project/core/<slug>.yaml`(ADR 0069 的真相层)。

    为什么落声明层而不是直接写 hermes-home:声明层在 git 里 —— **有 diff、有 CI、可 revert**。
    公网提交的项目因此仍在审查路径上,只是从「事前人手写」变成「事后 review + 可回滚」。
    这比旧路径(直写 hermes-home,无 diff 无 CI)**更**可审查。

    幂等 upsert:已存在则只更新 title/category/division/description,
    **保留既有 `exposure`**(单向门不能被公网意图覆写);新建一律 private。
    """
    import yaml
    slug = it["slug"]
    core = _project_core_dir()
    if not os.path.isdir(core):
        raise intents.Rejected(f"声明层目录不存在:{core}(本仓未装 ADR 0069 声明层?)")

    cats = _valid_categories()
    category = it.get("category") or "lab"
    if category not in cats:
        raise intents.Rejected(f"category 不在值域:{category}(允许 {sorted(cats)})")
    division = it.get("division") or None
    divs = _valid_divisions()
    if division and divs is not None and division not in divs:
        raise intents.Rejected(f"division 不在组织树:{division}(允许 {sorted(divs)})")

    path = os.path.join(core, f"{slug}.yaml")
    exposure, created = "private", not os.path.isfile(path)
    if not created:
        old = yaml.safe_load(open(path, encoding="utf-8")) or {}
        exposure = old.get("exposure") or "private"     # 单向门:不被公网意图动

    data = {"slug": slug,
            "title": (it.get("title") or slug)[:80],
            "category": category}
    if division:
        data["division"] = division
    data["exposure"] = exposure
    data["description"] = it["content"]

    header = (
        f"# project/core/{slug}.yaml — 声明层。本条由**公网意图**落地\n"
        f"# (ADR 0071 功能面对等;意图 id={it.get('id')} 提交于 {it.get('submitted_at') or '?'})。\n"
        f"# 它在 git 里 —— 有 diff、过 CI、可 revert;exposure 仍只能在私域改。\n"
    )
    body = yaml.safe_dump(data, allow_unicode=True, default_flow_style=False, sort_keys=False)
    with open(path, "w", encoding="utf-8") as f:
        f.write(header + body)

    # 派生视图重生(下游唯一读点;CI 有 in-sync 门,不刷会红)。
    # 直接跑脚本而非 import:模块名 `gen-projects-view` 带连字符,不是合法标识符。
    subprocess.run([sys.executable,
                    os.path.join(_bootstrap.REPO, "project", "materialize",
                                 "compile", "views", "gen-projects-view.py")],
                   capture_output=True, text=True, timeout=60)

    # 物化层身份(无 local_workdir —— 公网不知道也不该知道私域路径)
    _bootstrap.ensure_brain_mcp()
    import projects_registry as reg
    reg.ensure(slug)
    return {"ok": True, "file": path, "slug": slug,
            "created": created, "exposure": exposure}


def _apply_memory(it):
    """经 `memory_tools.write()` —— 手回流学习用的同一条既有路径(ADR 0021 / learn_deposit 底层)。"""
    _bootstrap.ensure_brain_mcp()
    import memory_tools as M
    _require_known_slug(it)
    return M.write(it["content"], scope=it["scope"], slug=it.get("slug"), title=it.get("title"))


# ── team:公网直接改团队声明(ADR 0071 §二,推翻 0064「只收推荐」)──────────────
# 落点 = team/core/ 的两个声明源。与 project 同型:写 git 内的声明层,过既有 CI 闸,可 revert。
_TEAM_FILES = {
    "resource": (os.path.join("team", "core", "resources.yaml"), "resources"),
    "role":     (os.path.join("team", "core", "roster.yaml"), "roles"),
}


def _render_team_entry(name, entry):
    """条目 dict → YAML 列表项文本(`- name: X` 打头,其余缩进 2)。"""
    import yaml
    d = {"name": name}
    d.update({k: v for k, v in entry.items() if k != "name"})
    body = yaml.safe_dump(d, allow_unicode=True, default_flow_style=False,
                          sort_keys=False).rstrip("\n")
    return "".join(("- " if i == 0 else "  ") + ln + "\n"
                   for i, ln in enumerate(body.split("\n")))


def _upsert_yaml_entry(text, list_key, name, entry):
    """在 `<list_key>:` 列表里按 `- name: <name>` upsert 一条,**保留文件其余部分的注释**。

    为什么是纯文本手术而不是 yaml round-trip:`safe_load` + `safe_dump` 会把
    resources.yaml / roster.yaml 里**上百行承载设计理由的注释全部吃掉**(labels 值域说明、
    tags 的 boundary_only 规则、各资源的取舍记录…)。那是不可接受的破坏。
    代价:被更新的**那一条**自身的行内注释会丢 —— diff 里看得见,由 review 兜。
    """
    lines = text.splitlines(keepends=True)
    start = None
    for i, ln in enumerate(lines):
        if ln.rstrip("\n") == f"{list_key}:":
            start = i + 1
            break
    if start is None:
        raise intents.Rejected(f"声明文件里找不到 `{list_key}:` 段")

    def _is_top_key(ln):
        return bool(ln.strip()) and ln[0] not in (" ", "-", "#")

    block = _render_team_entry(name, entry)
    hit, end_of_list = None, len(lines)
    for i in range(start, len(lines)):
        if _is_top_key(lines[i]):
            end_of_list = i
            break
        if lines[i].rstrip("\n") == f"- name: {name}":
            hit = i
    if hit is None:                                   # 新增:插在该列表末尾
        return "".join(lines[:end_of_list]) + block + "".join(lines[end_of_list:]), True

    stop = end_of_list                                # 既有:替换整块
    for j in range(hit + 1, end_of_list):
        if lines[j].startswith("- ") or _is_top_key(lines[j]):
            stop = j
            break
    return "".join(lines[:hit]) + block + "".join(lines[stop:]), False


def _apply_team(it):
    """公网建/改 team 声明 —— **直接写 `team/core/{resources,roster}.yaml`**(ADR 0071)。

    此前这里落 `.oc-suggestions.json` 推荐台账(ADR 0064「公网只收推荐,不做裁决」)。
    创始人裁定功能面对等后,那条被归为**功能限制**并推翻:私域怎么改 team(编辑 yaml),
    公网就怎么改。

    安全不靠"不让写",靠**既有的 as-code 闸**:
      写入 → 跑 `team/materialize/model/validate_roster.py` → **红则整文件回滚 + 拒绝意图**。
    validate_roster 查 schema / selector 键 / 资源存在 / 硬轴显式 / card↔string 同源 /
    路由无环等 8 类不变式 —— 比任何手写字段白名单都严,且它本就是 CI 用的那一把。
    """
    import yaml
    scope = it.get("scope")
    if scope not in _TEAM_FILES:
        raise intents.Rejected(f"team 意图的 scope 须是 {sorted(_TEAM_FILES)},得到:{scope!r}")
    name = it.get("slug")
    if not name:
        raise intents.Rejected("team 意图缺 slug(= 条目 name;与私域一样,名字即身份)")

    try:
        entry = yaml.safe_load(it["content"])
    except yaml.YAMLError as e:
        raise intents.Rejected(f"team content 不是合法 YAML:{str(e).splitlines()[0][:120]}")
    if not isinstance(entry, dict):
        raise intents.Rejected("team content 必须是 YAML 映射(条目体,不含 name)")
    if "name" in entry:
        raise intents.Rejected("content 里不许带 name —— 身份只从 slug 来(单一来源,防两处漂移)")
    if not entry.get("description"):
        raise intents.Rejected("team 条目缺 description(唯一路由面,派发靠它,不允许空)")

    rel, list_key = _TEAM_FILES[scope]
    path = os.path.join(_bootstrap.REPO, rel)
    if not os.path.isfile(path):
        raise intents.Rejected(f"团队声明源不存在:{path}")

    original = open(path, encoding="utf-8").read()
    new_text, created = _upsert_yaml_entry(original, list_key, name, entry)
    with open(path, "w", encoding="utf-8") as f:
        f.write(new_text)

    validator = os.path.join(_bootstrap.REPO, "team", "materialize", "model", "validate_roster.py")
    try:
        r = subprocess.run([sys.executable, validator], capture_output=True, text=True, timeout=180)
    except (OSError, subprocess.TimeoutExpired) as e:
        with open(path, "w", encoding="utf-8") as f:
            f.write(original)
        raise intents.Rejected(f"validate_roster 没跑起来,已回滚:{type(e).__name__}")
    if r.returncode != 0:
        with open(path, "w", encoding="utf-8") as f:
            f.write(original)                          # ★ 红则整文件回滚,不留半成品
        tail = "\n".join((r.stdout + r.stderr).strip().splitlines()[-4:])[:400]
        raise intents.Rejected(f"改动过不了 validate_roster,已回滚 —— {tail}")

    # 派生视图重生 —— **只刷 roster.v1.json**。
    # 刻意不刷 portal.json:它除声明外还聚合**运行态**(hermes-home 各 profile 的
    # 待晋升 skill、.oc-suggestions.json 建议台账)—— 在拿不到那些数据的机器上重生
    # 会把 candidates / pending_* **清零**(实测:18 条 candidates 直接消失)。
    # portal.json 由 install-team.sh 在宿主上刷,不归本路径管。
    g = os.path.join(_bootstrap.REPO, "team", "materialize", "compile", "views",
                     "gen-roster-view.py")
    if os.path.isfile(g):
        subprocess.run([sys.executable, g], capture_output=True, text=True, timeout=120)

    return {"ok": True, "file": path, "name": name, "scope": scope, "created": created}



APPLIERS = {"memory": _apply_memory, "team": _apply_team, "project": _apply_project}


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

            # ── ADR 0071:team 直接改声明源(替代旧的推荐台账)────────────────────
            res_path = os.path.join(_bootstrap.REPO, *_TEAM_FILES["resource"][0].split(os.sep))
            res_before = open(res_path, encoding="utf-8").read()
            new_name = "selftest-pub-skill"
            it_team = {"id": "t-1", "target": "team", "op": "upsert", "scope": "resource",
                       "slug": new_name, "title": None,
                       # tier:0 = 基础共享货架,validate_roster 的 E5 孤儿检查豁免它
                       # (否则“无任何 binding give 它”即红 —— 那正是本闸要拦的一类)
                       "content": ("labels: {kind: skill, hand: '*', project: '*', "
                                   "division: engineering, tier: 0}\n"
                                   "description: 自检用技能条目(公网提交)\n"),
                       "submitted_at": "2026-07-26T00:00:00"}
            try:
                r1 = _apply_team(it_team)
                after = open(res_path, encoding="utf-8").read()
                chk("team 条目直接写进 resources.yaml", r1["created"]
                    and f"- name: {new_name}\n" in after)
                chk("文件其余注释未被吃掉(yaml round-trip 会吃)",
                    "# team/resources.yaml" in after
                    and after.count("#") >= res_before.count("#"))

                _apply_team({**it_team, "id": "t-2",
                             "content": "labels: {kind: skill, hand: '*', project: '*', "
                                        "division: engineering, tier: 0}\n"
                                        "description: 改过的描述\n"})
                chk("幂等 upsert:同名不重复追加",
                    open(res_path, encoding="utf-8").read().count(f"- name: {new_name}\n") == 1)
                chk("描述被更新", "改过的描述" in open(res_path, encoding="utf-8").read())

                # ★ 最要紧的一条:过不了 validate_roster 就整文件回滚,不留半成品
                snapshot_txt = open(res_path, encoding="utf-8").read()
                try:
                    _apply_team({**it_team, "id": "t-3", "slug": "selftest-bad-kind",
                                 "content": "labels: {kind: NOT-A-KIND, hand: '*', "
                                            "project: '*'}\ndescription: 非法 kind\n"})
                    chk("非法条目应被 validate_roster 拒", False)
                except intents.Rejected:
                    chk("非法条目应被 validate_roster 拒", True)
                chk("拒绝后文件完整回滚(无半成品)",
                    open(res_path, encoding="utf-8").read() == snapshot_txt)

                for bad, why in [
                    ({**it_team, "id": "t-4", "content": "name: x\ndescription: y"},
                     "content 带 name 应拒"),
                    ({**it_team, "id": "t-5", "content": "labels: {kind: skill}"},
                     "缺 description 应拒"),
                ]:
                    try:
                        _apply_team(bad)
                        chk(why, False)
                    except intents.Rejected:
                        chk(why, True)
            finally:
                with open(res_path, "w", encoding="utf-8") as f:
                    f.write(res_before)              # 自检绝不留痕
                g = os.path.join(_bootstrap.REPO, "team", "materialize",
                                 "compile", "views", "gen-roster-view.py")
                if os.path.isfile(g):
                    subprocess.run([sys.executable, g], capture_output=True,
                                   text=True, timeout=120)

            # ── ADR 0071:公网建项目(功能面对等)───────────────────────
            core = _project_core_dir()
            new_slug = "selftest-new-proj"
            new_path = os.path.join(core, f"{new_slug}.yaml")
            if os.path.isfile(new_path):
                os.remove(new_path)
            it_proj = {"id": "p-1", "target": "project", "op": "upsert", "slug": new_slug,
                       "title": "Selftest New", "category": "lab", "division": "engineering",
                       "scope": "project", "content": "公网提交的路由面",
                       "submitted_at": "2026-07-26T00:00:00"}
            try:
                res = _apply_project(it_proj)
                chk("project 意图落到声明层(而非直写 hermes-home)",
                    res["created"] and os.path.isfile(new_path))
                import yaml as _y
                doc = _y.safe_load(open(new_path, encoding="utf-8"))
                chk("声明字段完整", doc["slug"] == new_slug and doc["category"] == "lab"
                    and doc["description"] == "公网提交的路由面")
                chk("新建一律 private(公网不得自己出境)", doc["exposure"] == "private")

                # ★ 单向门:私域翻 public 后,公网再改不得把它打回 private
                doc["exposure"] = "public"
                with open(new_path, "w", encoding="utf-8") as f:
                    _y.safe_dump(doc, f, allow_unicode=True, sort_keys=False)
                _apply_project({**it_proj, "id": "p-2", "content": "改了描述"})
                doc2 = _y.safe_load(open(new_path, encoding="utf-8"))
                chk("幂等 upsert:描述更新", doc2["description"] == "改了描述")
                chk("exposure 不被公网意图覆写(单向门)", doc2["exposure"] == "public")

                chk("建完项目后 memory 能写(顺序要求而非功能限制)",
                    _apply_memory({"id": "m-2", "target": "memory", "op": "upsert",
                                   "content": "新项目的记忆", "scope": "project",
                                   "slug": new_slug, "title": None,
                                   "submitted_at": None}) is not None)

                bad_cat = {**it_proj, "id": "p-3", "slug": "selftest-badcat",
                           "category": "nonexistent"}
                try:
                    _apply_project(bad_cat)
                    chk("非法 category 应拒", False)
                except intents.Rejected:
                    chk("非法 category 应拒", True)
            finally:
                for p in (new_path, os.path.join(core, "selftest-badcat.yaml")):
                    if os.path.isfile(p):
                        os.remove(p)
                subprocess.run([sys.executable,
                                os.path.join(_bootstrap.REPO, "project", "materialize",
                                             "compile", "views", "gen-projects-view.py")],
                               capture_output=True, text=True, timeout=60)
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
