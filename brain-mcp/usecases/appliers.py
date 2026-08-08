#!/usr/bin/env python3
"""brain-mcp · usecases/appliers — M1b:pull bus 的 `cockpit` 分支 → 白名单校验 → 经既有写入路径应用 → 记 ack。

用法:
    python3 brain-mcp/usecases/appliers.py --dry-run          # 只看会应用什么,不写
    python3 brain-mcp/usecases/appliers.py --selftest
    python3 brain-mcp/usecases/appliers.py --bus <path>       # 真应用

流向(ADR 0063):

    公网面板 ──写意图──▶ bus:cockpit/pending.json
                            │ 本脚本 pull
                            ▼
                  白名单校验(ingress.py)──▶ 经【既有】写入路径应用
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

# 本文件可被**直接执行**(`--selftest`),那时只有自己所在目录在 sys.path
# → 上溯找 brain-mcp 根 + import _paths。写法照抄 `bridge/dispatch/bridge.py`(与目录深度无关)。
_R = os.path.dirname(os.path.abspath(__file__))
while _R != os.path.dirname(_R) and not os.path.isfile(os.path.join(_R, "_paths.py")):
    _R = os.path.dirname(_R)
if _R not in sys.path:
    sys.path.insert(0, _R)
import _paths  # noqa: F401,E402 — brain-mcp 全子目录入 path

import _repo  # noqa: E402
import ingress  # noqa: E402
import atomic_file  # noqa: E402 — ADR 0097 W6:原子写 + 跨进程锁,与 workitem_store 同一把工具

BRANCH = "cockpit"
RELPATH = os.path.join("cockpit", "pending.json")
STATE = os.path.join(_repo.HERE, ".state", "applied.json")
DEFAULT_BUS = os.path.join(os.path.dirname(_repo.REPO), "oc-work-bus")


def _target_lock(path):
    """公网并发写同一份声明文件时的互斥闸(ADR 0097 W6)。

    `_apply_project`/`_apply_team`/`_apply_goal`/`_apply_area` 都是"读旧值→算新值→
    (可能还要跑校验脚本→回滚)才落盘",这段窗口暴露给并发请求:两个人几乎同时改
    同一个 slug(或同一份共享声明文件),后写的会拿着一份已经过期的 `old`/`original`
    覆盖前一个人刚落的字段 —— 不报错,只是静默丢更新。

    按**目标文件路径**分闸,不是全局一把锁:`_apply_project` 是逐 slug 各一个文件,
    互不阻塞;`_apply_team`/`_apply_goal`/`_apply_area` 各自的声明文件是全 scope 共享的
    一份,天然需要整体互斥。锁文件本身(`<path>.lock`)不进版本控制。
    """
    return atomic_file.file_lock(path + ".lock")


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
    # ADR 0097 W6:原子写(temp+fsync+rename)。这个文件此前是裸截断写 ——
    # 崩在 dump 中途会留下半截 JSON,下次 load_state() 直接 JSONDecodeError,
    # 而它记的是「哪些意图已应用过」,读不出来的后果是重复应用或漏应用,不是空数据。
    atomic_file.write_text(STATE, json.dumps(st, ensure_ascii=False, indent=2) + "\n")


# ── 应用:只走【既有】写入路径 ────────────────────────────────────────────────
def _require_known_slug(it):
    """第二道:memory 写入时 slug 必须是**已存在**的项目。

    第一道在 `ingress.SLUG_RE`(挡路径穿越)—— 那是**安全边界**,永不放。

    ★ ADR 0071 重定义本道门的性质:它曾被写作「公网不许凭空建项目」—— 那是**功能限制**,
    已被推翻(公网现在能经 `target=project` 意图建项目)。保留它的真正理由变成**顺序要求**:
    先有项目再写记忆 —— 与私域完全一致(私域也是先 oc-init 再写 memory)。
    不拿掉它是因为:memory 意图带一个不存在的 slug,绝大多数是**笔误**;默许它自动建项目
    会种出一堆名字相近的垃圾项目(而建项目本身已经有显式意图了)。
    """
    slug = it.get("slug")
    if not slug:
        raise ingress.Rejected("memory 写入需要 slug(项目维度记忆,scope=project)")
    import projects_registry as reg
    known = {r.get("slug") for r in reg.list_all()}
    if slug not in known:
        raise ingress.Rejected(
            f"slug 不在项目名册:{slug} —— 先提一条 target=project 的意图建项目再写记忆"
            f"(同私域:先 oc-init 再写 memory)")


# ── project:公网建/改项目声明(ADR 0071)────────────────────────────
def _project_core_dir():
    """Project declaration core.

    `OC_PROJECT_CORE` exists only for hermetic selftests that need to exercise
    `_apply_project` without touching the real repo truth source. It is
    fail-closed behind `OC_ALLOW_PROJECT_CORE_OVERRIDE=1` so a production
    environment typo cannot silently redirect declaration writes.
    """
    override = os.environ.get("OC_PROJECT_CORE")
    if override:
        if os.environ.get("OC_ALLOW_PROJECT_CORE_OVERRIDE") != "1":
            raise RuntimeError("OC_PROJECT_CORE requires OC_ALLOW_PROJECT_CORE_OVERRIDE=1")
        return os.path.abspath(os.path.expanduser(override))
    return os.path.join(_repo.REPO, "project", "core")


def _valid_categories():
    import yaml
    p = os.path.join(_project_core_dir(), "labels.yaml")
    dims = (yaml.safe_load(open(p, encoding="utf-8")) or {}).get("dimensions", {}) or {}
    return set((dims.get("category", {}) or {}).get("values", []) or [])


def _valid_divisions():
    import yaml
    p = os.path.join(_repo.REPO, "team", "core", "labels.yaml")
    if not os.path.isfile(p):
        return None
    dims = (yaml.safe_load(open(p, encoding="utf-8")) or {}).get("dimensions", {}) or {}
    return set((dims.get("division", {}) or {}).get("values", []) or [])


def _valid_goals():
    """active 目标的 slug 闭集(ADR 0073)。goal 层不在 → None,调用方降级为跳过。"""
    import yaml
    p = os.path.join(_repo.REPO, "goal", "core", "goals.yaml")
    if not os.path.isfile(p):
        return None
    doc = yaml.safe_load(open(p, encoding="utf-8")) or {}
    return set(g["slug"] for g in (doc.get("goals") or [])
               if (g or {}).get("slug") and g.get("status") == "active")


def _apply_project(it):
    """公网建/改项目 → 写**声明层** `project/core/<slug>.yaml`(ADR 0069 的真相层)。

    为什么落声明层而不是直接写 hermes-home:声明层在 git 里 —— **有 diff、有 CI、可 revert**。
    公网提交的项目因此仍在审查路径上,只是从「事前人手写」变成「事后 review + 可回滚」。
    这比旧路径(直写 hermes-home,无 diff 无 CI)**更**可审查。

    幂等 upsert:已存在则只更新 title/category/area/division/description/goals,
    **保留既有 `exposure`**(单向门不能被公网意图覆写);新建一律 private。

    ★ ADR 0073/0076:**新建项目必须归属一个 active 领域**(`area`,单值)。
      这不是额外的繁文缛节,是不变式 9(无主项目 = 注意力黑洞)的直接推论 ——
      如果这里放行无主项目,下一次 `validate_projects.py` 就会红,而红的时候
      人已经不知道那个项目是谁建的、该挂哪。**在入口挡,比在 CI 里挡便宜。**
      既有项目不给 area 时保留原值(与 exposure 同待遇:不主动清空)。
      `goals`(服务于哪些目标)**是可选的** —— 维护型项目只挂 area 不挂 goals。
    """
    import yaml
    slug = it["slug"]
    core = _project_core_dir()
    if not os.path.isdir(core):
        raise ingress.Rejected(f"声明层目录不存在:{core}(本仓未装 ADR 0069 声明层?)")

    cats = _valid_categories()
    category = it.get("category") or "lab"
    if category not in cats:
        raise ingress.Rejected(f"category 不在值域:{category}(允许 {sorted(cats)})")
    division = it.get("division") or None
    divs = _valid_divisions()
    if division and divs is not None and division not in divs:
        raise ingress.Rejected(f"division 不在组织树:{division}(允许 {sorted(divs)})")

    path = os.path.join(core, f"{slug}.yaml")
    # ADR 0097 W6:读旧值→算新值→落盘这段窗口锁起来 —— 两个公网请求几乎同时改
    # 同一个 slug 时,后写的此前会拿着一份已经过期的 `old` 覆盖前一个人刚落的字段
    # (静默丢更新,不报错)。`_target_lock` 是与 `projects_registry`/`workitem_store`
    # 同一把 flock 工具,按目标文件路径分闸 —— 不同 slug 互不阻塞。
    with _target_lock(path):
        exposure, created = "private", not os.path.isfile(path)
        old = {}
        if not created:
            old = yaml.safe_load(open(path, encoding="utf-8")) or {}
            exposure = old.get("exposure") or "private"     # 单向门:不被公网意图动

        # 归属领域(ADR 0076 不变式 9)。领域层不在(裸 checkout)→ 整段跳过,不阻断。
        areas = _valid_areas()
        area = it.get("area") or old.get("area")
        if areas is not None:
            if not area:
                raise ingress.Rejected(
                    f"project 意图缺 area —— 每个项目必须归属一个 active 领域"
                    f"(无主项目 = 注意力黑洞,ADR 0076 不变式 9)。可选:{sorted(areas)}")
            if area not in areas:
                raise ingress.Rejected(
                    f"area 不在 active 领域闭集:{area}(允许 {sorted(areas)})")

        # 服务于哪些目标(可选,可跨领域)。给了就必须在 active 目标闭集内。
        active = _valid_goals()
        goals = list(it.get("goals") or old.get("goals") or [])
        if active is not None and goals:
            bad = [g for g in goals if g not in active]
            if bad:
                raise ingress.Rejected(
                    f"goals 不在 active 目标闭集:{bad}(允许 {sorted(active)})")

        data = {"slug": slug,
                "title": (it.get("title") or slug)[:80],
                "category": category}
        if area:
            data["area"] = area
        if division:
            data["division"] = division
        data["exposure"] = exposure
        if goals:
            data["goals"] = goals
        # ★ M4:可见性名单。**`is not None` 而不是真值判断** —— 空数组是「显式分区给零个人」,
        #   与「没声明」(未分区、所有人可见)是两件事,用真值判断会把前者静默变成后者。
        members = it.get("members")
        if members is None:
            members = old.get("members")
        if members is not None:
            data["members"] = list(members)
        data["description"] = it["content"]

        header = (
            f"# project/core/{slug}.yaml — 声明层。本条由**公网意图**落地\n"
            f"# (ADR 0071 功能面对等;意图 id={it.get('id')} 提交于 {it.get('submitted_at') or '?'})。\n"
            f"# 它在 git 里 —— 有 diff、过 CI、可 revert;exposure 仍只能在私域改。\n"
        )
        body = yaml.safe_dump(data, allow_unicode=True, default_flow_style=False, sort_keys=False)
        atomic_file.write_text(path, header + body)

    # 派生视图重生(下游唯一读点;CI 有 in-sync 门,不刷会红)。
    # 直接跑脚本而非 import:模块名 `gen-projects-view` 带连字符,不是合法标识符。
    subprocess.run([sys.executable,
                    os.path.join(_repo.REPO, "project", "materialize",
                                 "compile", "views", "gen-projects-view.py")],
                   capture_output=True, text=True, timeout=60)

    # 物化层身份(无 local_workdir —— 公网不知道也不该知道私域路径)
    import projects_registry as reg
    reg.ensure(slug)
    return {"ok": True, "file": path, "slug": slug,
            "created": created, "exposure": exposure}


def _apply_memory(it):
    """经 `memory_tools.write()` —— 手回流学习用的同一条既有路径(ADR 0021 / learn_deposit 底层)。"""
    import memory_tools as M
    _require_known_slug(it)
    return M.write(it["content"], scope=it["scope"], slug=it.get("slug"), title=it.get("title"))


# ── team:公网直接改团队声明(ADR 0071 §二,推翻 0064「只收推荐」)──────────────
# 落点 = team/core/ 的两个声明源。与 project 同型:写 git 内的声明层,过既有 CI 闸,可 revert。
_TEAM_FILES = {
    "resource": (os.path.join("capability", "core", "catalog.yaml"), "resources"),
    "role":     (os.path.join("team", "core", "roster.yaml"), "roles"),
}


def _render_team_entry(name, entry, id_key="name"):
    """条目 dict → YAML 列表项文本(`- <id_key>: X` 打头,其余缩进 2)。

    `id_key` 让同一段文本手术能服务两张表:team 的 roster/resources 用 `name`,
    goal 的 goals.yaml 用 `slug`(ADR 0073)。默认值保持 team 侧调用零改动。
    """
    import yaml
    d = {id_key: name}
    d.update({k: v for k, v in entry.items() if k != id_key})
    body = yaml.safe_dump(d, allow_unicode=True, default_flow_style=False,
                          sort_keys=False).rstrip("\n")
    return "".join(("- " if i == 0 else "  ") + ln + "\n"
                   for i, ln in enumerate(body.split("\n")))


def _upsert_yaml_entry(text, list_key, name, entry, id_key="name"):
    """在 `<list_key>:` 列表里按 `- <id_key>: <name>` upsert 一条,**保留文件其余部分的注释**。

    为什么是纯文本手术而不是 yaml round-trip:`safe_load` + `safe_dump` 会把
    capability catalog / roster.yaml 里**上百行承载设计理由的注释全部吃掉**(labels 值域说明、
    tags 的 boundary_only 规则、各资源的取舍记录…)。那是不可接受的破坏。
    代价:被更新的**那一条**自身的行内注释会丢 —— diff 里看得见,由 review 兜。

    ⚠️ 列表项必须**零缩进**(`- name:` / `- slug:` 顶格)。goal/core/goals.yaml 因此
    与 roster.yaml 同格式 —— 缩进了这里就 upsert 不到(会被当成新增,重复一条)。
    """
    lines = text.splitlines(keepends=True)
    start = None
    for i, ln in enumerate(lines):
        if ln.rstrip("\n") == f"{list_key}:":
            start = i + 1
            break
    if start is None:
        raise ingress.Rejected(f"声明文件里找不到 `{list_key}:` 段")

    def _is_top_key(ln):
        return bool(ln.strip()) and ln[0] not in (" ", "-", "#")

    block = _render_team_entry(name, entry, id_key)
    hit, end_of_list = None, len(lines)
    for i in range(start, len(lines)):
        if _is_top_key(lines[i]):
            end_of_list = i
            break
        if lines[i].rstrip("\n") == f"- {id_key}: {name}":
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
        raise ingress.Rejected(f"team 意图的 scope 须是 {sorted(_TEAM_FILES)},得到:{scope!r}")
    name = it.get("slug")
    if not name:
        raise ingress.Rejected("team 意图缺 slug(= 条目 name;与私域一样,名字即身份)")

    try:
        entry = yaml.safe_load(it["content"])
    except yaml.YAMLError as e:
        raise ingress.Rejected(f"team content 不是合法 YAML:{str(e).splitlines()[0][:120]}")
    if not isinstance(entry, dict):
        raise ingress.Rejected("team content 必须是 YAML 映射(条目体,不含 name)")
    if "name" in entry:
        raise ingress.Rejected("content 里不许带 name —— 身份只从 slug 来(单一来源,防两处漂移)")
    if not entry.get("description"):
        raise ingress.Rejected("team 条目缺 description(唯一路由面,派发靠它,不允许空)")

    rel, list_key = _TEAM_FILES[scope]
    path = os.path.join(_repo.REPO, rel)
    if not os.path.isfile(path):
        raise ingress.Rejected(f"团队声明源不存在:{path}")

    # ADR 0097 W6:这个文件是**所有** team 条目共享的一份(不是按 slug 分文件),
    # 读旧文本→文本手术→(可能)回滚这段必须整体互斥 —— 否则并发的两个团队编辑
    # 请求会各自基于同一份 `original` 手术,后写的回滚分支还可能把先写的那份也冲掉。
    with _target_lock(path):
        original = open(path, encoding="utf-8").read()
        new_text, created = _upsert_yaml_entry(original, list_key, name, entry)
        atomic_file.write_text(path, new_text)

        validator = os.path.join(_repo.REPO, "team", "materialize", "model", "validate_roster.py")
        try:
            r = subprocess.run([sys.executable, validator], capture_output=True, text=True, timeout=180)
        except (OSError, subprocess.TimeoutExpired) as e:
            atomic_file.write_text(path, original)
            raise ingress.Rejected(f"validate_roster 没跑起来,已回滚:{type(e).__name__}")
        if r.returncode != 0:
            atomic_file.write_text(path, original)      # ★ 红则整文件回滚,不留半成品
            tail = "\n".join((r.stdout + r.stderr).strip().splitlines()[-4:])[:400]
            raise ingress.Rejected(f"改动过不了 validate_roster,已回滚 —— {tail}")

        # 派生视图重生 —— **只刷 roster.v1.json**。
        # 刻意不刷 portal.json:它除声明外还聚合**运行态**(hermes-home 各 profile 的
        # 待晋升 skill、.oc-suggestions.json 建议台账)—— 在拿不到那些数据的机器上重生
        # 会把 candidates / pending_* **清零**(实测:18 条 candidates 直接消失)。
        # portal.json 由 install-team.sh 在宿主上刷,不归本路径管。
        g = os.path.join(_repo.REPO, "team", "materialize", "compile", "views",
                         "gen-roster-view.py")
        if os.path.isfile(g):
            subprocess.run([sys.executable, g], capture_output=True, text=True, timeout=120)

    return {"ok": True, "file": path, "name": name, "scope": scope, "created": created}


# ── goal:目标表(ADR 0073 建,0076 拆两海拔后只管「有终点」那一层)──────────────────
_GOAL_REL = os.path.join("goal", "core", "goals.yaml")
_AREA_REL = os.path.join("goal", "core", "areas.yaml")   # 领域表(0076;两表并排住同一目录)

# 本 applier **只许**动这五个字段。status 不在其中;budget 已不再是 goal 的字段(搬去了 area)。
_GOAL_WRITABLE = ("title", "why", "area", "horizon", "success")


def _valid_areas():
    """active 领域的 slug 闭集(ADR 0076)。领域层不在 → None,调用方降级为跳过。"""
    import yaml
    p = os.path.join(_repo.REPO, _AREA_REL)
    if not os.path.isfile(p):
        return None
    doc = yaml.safe_load(open(p, encoding="utf-8")) or {}
    return set(a["slug"] for a in (doc.get("areas") or [])
               if (a or {}).get("slug") and (a or {}).get("status") == "active")


def _apply_goal(it):
    """公网建/改**目标**声明 → 写 `goal/core/goals.yaml`(有终点的那一层)。

    与 `_apply_team` 同型:文本手术(保注释)→ 跑校验 → **红则整文件回滚** → 刷派生视图。

    ★ **ADR 0076 后目标不再持 budget** —— 配额搬到了领域(给有终点的东西配额没意义)。
      Goodhart 防御随之搬到 `_apply_area`。本函数仍拒 `budget`/`status`:
      前者因为它已不是本表的字段(写进去会被 schema 拦,但要早失败),
      后者因为目标的完成/放弃是创始人的判断,不该由公网意图翻。

    新建条目必须带 `area` 且 ∈ active 领域闭集 —— 归属唯一是 0076 的根:
    没有归属的目标算不进任何领域的份额,等于隐形。
    """
    import yaml
    slug = it["slug"]

    # 纵深防御:构造式白名单(ingress.validate)本就不 pick 这两个键,走到这里必然没有。
    # 但直调 `_apply_goal` 的未来调用方可能绕过 validate —— 这两行让那种绕过当场失败,
    # 而不是悄悄写进去。
    for k in ("budget", "status"):
        if k in it:
            raise ingress.Rejected(
                f"goal 的 `{k}` 任何工具不可写"
                f"(budget 已搬至 {_AREA_REL};status 是创始人的完成判断)")

    path = os.path.join(_repo.REPO, _GOAL_REL)
    if not os.path.isfile(path):
        raise ingress.Rejected(f"目标声明源不存在:{path}(本仓未装 ADR 0073 目标层?)")

    # ADR 0097 W6:同 `_apply_team` —— 一份共享文件,读→手术→(可能)回滚整体互斥。
    with _target_lock(path):
        original = open(path, encoding="utf-8").read()
        doc = yaml.safe_load(original) or {}
        old = next((g for g in (doc.get("goals") or []) if (g or {}).get("slug") == slug), None)
        created = old is None

        entry = dict(old or {})
        entry.pop("slug", None)
        entry["title"] = (it.get("title") or (old or {}).get("title") or slug)[:30]
        entry["why"] = it["content"]

        # 归属领域:新建必填且必须在 active 闭集内;改旧条目不给则保留原值。
        area = it.get("area") or (old or {}).get("area")
        valid = _valid_areas()
        if valid is not None:
            if not area:
                raise ingress.Rejected(
                    f"goal 意图缺 area —— 目标必须归属一个领域(active:{sorted(valid)})")
            if area not in valid:
                raise ingress.Rejected(
                    f"goal 的 area '{area}' 不在 active 领域闭集(允许 {sorted(valid)})")
        if area:
            entry["area"] = area

        if it.get("horizon"):
            entry["horizon"] = it["horizon"]
        if it.get("success"):
            entry["success"] = list(it["success"])

        # 新建:补齐 schema 必填。status 新建为 active —— 0076 后目标不持配额,
        # 新建一条 active 目标扰动不了任何配额计算(那是领域的事),故无需再留"空壳"后门。
        entry.setdefault("horizon", "2099-Q4")
        entry.setdefault("success", ["TODO(创始人):这个目标怎样算成功"])
        entry["status"] = (old or {}).get("status", "active")   # ★ 既有值原样保留

        # 字段顺序对齐 schema 的可读顺序(area/title/why/horizon/success/status)
        ordered = {k: entry[k] for k in ("area", "title", "why", "horizon", "success", "status")
                   if k in entry}
        ordered.update({k: v for k, v in entry.items() if k not in ordered})

        new_text, _ = _upsert_yaml_entry(original, "goals", slug, ordered, id_key="slug")
        atomic_file.write_text(path, new_text)

        # 两道闸都要过:goal 自身形校验 + project 侧的 9-12 条跨表对账(引用/配平/归档)。
        for rel in (os.path.join("goal", "goal-ops", "validate_goals.py"),
                    os.path.join("project", "materialize", "model", "validate_projects.py")):
            v = os.path.join(_repo.REPO, *rel.split(os.sep))
            if not os.path.isfile(v):
                continue
            try:
                r = subprocess.run([sys.executable, v], capture_output=True, text=True, timeout=120)
            except (OSError, subprocess.TimeoutExpired) as e:
                atomic_file.write_text(path, original)
                raise ingress.Rejected(f"{os.path.basename(v)} 没跑起来,已回滚:{type(e).__name__}")
            if r.returncode != 0:
                atomic_file.write_text(path, original)  # ★ 红则整文件回滚,不留半成品
                tail = "\n".join((r.stdout + r.stderr).strip().splitlines()[-4:])[:400]
                raise ingress.Rejected(f"改动过不了 {os.path.basename(v)},已回滚 —— {tail}")

        # 派生视图重生(goals 并进 projects.v1.json,下游唯一读点)
        subprocess.run([sys.executable,
                        os.path.join(_repo.REPO, "project", "materialize",
                                     "compile", "views", "gen-projects-view.py")],
                       capture_output=True, text=True, timeout=60)

    return {"ok": True, "file": path, "slug": slug, "created": created,
            "area": ordered.get("area"), "status": ordered["status"]}


# ── area:领域表(ADR 0076 —— 永不结束、持配额的那一层)─────────────────────
# 本 applier **只许**动这四个字段。budget / status 不在其中 —— 见 _apply_area 的 docstring。
_AREA_WRITABLE = ("title", "why", "standard", "objects")


def _apply_area(it):
    """公网建/改**领域**声明 → 写 `goal/core/areas.yaml`(注意力配额的真相源)。

    形状照抄 `_apply_goal`(**不重写实现**):文本手术(保注释)→ 跑两道闸
    → **红则整文件回滚** → 刷派生视图。

    ★ **budget 与 status 任何工具不可写。**(ADR 0073 裁决 D,0076 把它的作用对象从 goal 换到 area)
      理由(Goodhart):`project-learner` 被考核的核心产出是「错配度 = |实际份额 − budget|」。
      如果 agent 能改 budget,它就能通过调配额让错配自动消失 ——
      **指标不能被被测者修改**。status 同理:把高错配领域改成 archived 也能让告警消失。
      这与 `_apply_project` 不许设 `exposure`(单向门)是同一条纪律:
      **它们都是控制器,不是数据**。

    新建条目一律 `budget: 0` / `status: paused` —— 公网建的领域是个**空壳**:
    不占任何配额、不参与错配度、也接不了项目(validate 第 9 条要求归属领域是 active)。
    创始人不点头它就只是一条声明。
    """
    import yaml
    slug = it["slug"]

    # 纵深防御:同 `_apply_goal` —— 构造式白名单本就不 pick,这里拦的是绕过 validate 的直调。
    for k in ("budget", "status"):
        if k in it:
            raise ingress.Rejected(
                f"area 的 `{k}` 任何工具不可写(Goodhart:指标不能被被测者修改)——"
                f" 只能创始人手改 {_AREA_REL}")

    path = os.path.join(_repo.REPO, _AREA_REL)
    if not os.path.isfile(path):
        raise ingress.Rejected(f"领域声明源不存在:{path}(本仓未装 ADR 0076 领域层?)")

    # ADR 0097 W6:同 `_apply_team`/`_apply_goal` —— 一份共享文件,整体互斥。
    with _target_lock(path):
        original = open(path, encoding="utf-8").read()
        doc = yaml.safe_load(original) or {}
        old = next((a for a in (doc.get("areas") or []) if (a or {}).get("slug") == slug), None)
        created = old is None

        entry = dict(old or {})
        entry.pop("slug", None)
        entry["title"] = (it.get("title") or (old or {}).get("title") or slug)[:30]
        entry["why"] = it["content"]
        if it.get("standard"):
            entry["standard"] = it["standard"]
        if it.get("objects"):
            entry["objects"] = list(it["objects"])

        entry.setdefault("standard", "TODO(创始人):这个域什么算健康")
        entry.setdefault("objects", ["Note"])              # schema 要求 ≥1 项;中性占位
        entry["budget"] = (old or {}).get("budget", 0)         # ★ 既有值原样保留,新建为 0
        entry["status"] = (old or {}).get("status", "paused")  # ★ 既有值原样保留,新建为 paused

        ordered = {k: entry[k] for k in
                   ("title", "why", "budget", "standard", "status", "objects") if k in entry}
        ordered.update({k: v for k, v in entry.items() if k not in ordered})

        new_text, _ = _upsert_yaml_entry(original, "areas", slug, ordered, id_key="slug")
        atomic_file.write_text(path, new_text)

        # 两道闸都要过:领域/目标自身形校验 + project 侧的 9-12 条跨表对账。
        for rel in (os.path.join("goal", "goal-ops", "validate_goals.py"),
                    os.path.join("project", "materialize", "model", "validate_projects.py")):
            v = os.path.join(_repo.REPO, *rel.split(os.sep))
            if not os.path.isfile(v):
                continue
            try:
                r = subprocess.run([sys.executable, v], capture_output=True, text=True, timeout=120)
            except (OSError, subprocess.TimeoutExpired) as e:
                atomic_file.write_text(path, original)
                raise ingress.Rejected(f"{os.path.basename(v)} 没跑起来,已回滚:{type(e).__name__}")
            if r.returncode != 0:
                atomic_file.write_text(path, original)  # ★ 红则整文件回滚,不留半成品
                tail = "\n".join((r.stdout + r.stderr).strip().splitlines()[-4:])[:400]
                raise ingress.Rejected(f"改动过不了 {os.path.basename(v)},已回滚 —— {tail}")

        subprocess.run([sys.executable,
                        os.path.join(_repo.REPO, "project", "materialize",
                                     "compile", "views", "gen-projects-view.py")],
                       capture_output=True, text=True, timeout=60)

    return {"ok": True, "file": path, "slug": slug, "created": created,
            "budget": ordered["budget"], "status": ordered["status"]}


APPLIERS = {"memory": _apply_memory, "team": _apply_team,
            "project": _apply_project, "goal": _apply_goal, "area": _apply_area}


def run(bus, dry_run=False):
    pending = fetch_pending(bus)
    passed, rejected = ingress.partition(pending)
    # ADR 0097 W6:load→(应用)→save 整体互斥。本函数是批处理入口,正常只有一个
    # cron 实例在跑,但调度器偶发重叠触发(同类事故 docs/TODO.md 里已经记过一次
    # "cron 停摆又重叠"的教训)时,两个并发的 run() 会各自基于同一份 `already`
    # 判断"要不要应用",都应用一遍不是灾难(APPLIERS 本身幂等),但**谁的 save_state
    # 后写谁赢**会丢掉另一个的 rejected 记录 —— 那是静默的审计缺失,锁住即可避免。
    with _target_lock(STATE):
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
    """离线验证 APPLIERS **实际落地行为**(`ingress.selftest()` 只测校验,不测执行)。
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

    keys = ("HERMES_HOME", "OC_HERMES_HOME", "OC_PROJECTS_ROOT", "OC_MEMORY_ROOT",
            "OC_PROJECT_CORE", "OC_ALLOW_PROJECT_CORE_OVERRIDE")
    saved = {k: os.environ.get(k) for k in keys}
    with tempfile.TemporaryDirectory() as tmp:
        for k in keys:
            os.environ.pop(k, None)
        os.environ["HERMES_HOME"] = tmp
        try:
            import projects_registry as reg
            reg.write("selftest-proj", {})

            it_mem = {"id": "m-1", "target": "memory", "op": "upsert", "content": "selftest 内容",
                      "scope": "project", "slug": "selftest-proj", "title": None, "submitted_at": None}
            _apply_memory(it_mem)
            mem_path = reg.memory_path("selftest-proj")
            chk("memory 落地写入", os.path.isfile(mem_path)
                and "selftest 内容" in open(mem_path, encoding="utf-8").read())

            # ── ADR 0071:team 直接改声明源(替代旧的推荐台账)────────────────────
            res_path = os.path.join(_repo.REPO, *_TEAM_FILES["resource"][0].split(os.sep))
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
                chk("team resource 条目直接写进 capability catalog", r1["created"]
                    and f"- name: {new_name}\n" in after)
                chk("文件其余注释未被吃掉(yaml round-trip 会吃)",
                    "# capability/core/catalog.yaml" in after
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
                except ingress.Rejected:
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
                    except ingress.Rejected:
                        chk(why, True)
            finally:
                with open(res_path, "w", encoding="utf-8") as f:
                    f.write(res_before)              # 自检绝不留痕
                g = os.path.join(_repo.REPO, "team", "materialize",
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
                       # ADR 0076 不变式 9:新建项目必须归属一个 active 领域(无主项目 = 注意力黑洞)
                       "area": "amplifier",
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
                except ingress.Rejected:
                    chk("非法 category 应拒", True)

                # ADR 0076 不变式 9:无主项目在**入口**就被挡,不留到 CI 才红
                try:
                    _apply_project({**it_proj, "id": "p-4", "slug": "selftest-orphan",
                                    "area": None})
                    chk("新建项目缺 area 应拒(无主项目 = 注意力黑洞)", False)
                except ingress.Rejected:
                    chk("新建项目缺 area 应拒(无主项目 = 注意力黑洞)", True)
                try:
                    _apply_project({**it_proj, "id": "p-5", "slug": "selftest-badarea",
                                    "area": "no-such-area"})
                    chk("area 不在 active 闭集应拒", False)
                except ingress.Rejected:
                    chk("area 不在 active 闭集应拒", True)
                try:
                    _apply_project({**it_proj, "id": "p-6", "slug": "selftest-badgoal",
                                    "goals": ["no-such-goal"]})
                    chk("goals 不在 active 闭集应拒", False)
                except ingress.Rejected:
                    chk("goals 不在 active 闭集应拒", True)
            finally:
                for p in (new_path,
                          os.path.join(core, "selftest-badcat.yaml"),
                          os.path.join(core, "selftest-orphan.yaml"),
                          os.path.join(core, "selftest-badarea.yaml"),
                          os.path.join(core, "selftest-badgoal.yaml")):
                    if os.path.isfile(p):
                        os.remove(p)
                subprocess.run([sys.executable,
                                os.path.join(_repo.REPO, "project", "materialize",
                                             "compile", "views", "gen-projects-view.py")],
                               capture_output=True, text=True, timeout=60)

            # ── ADR 0073:goal 是第三张声明表 ──────────────────────────────────
            # 本组用例守两件**安全性质**,不是功能:
            #   ① budget/status 任何工具不可写(Goodhart:指标不能被被测者修改)
            #   ② 校验红 → 整文件**字节级**回滚,不留半成品
            goals_path = os.path.join(_repo.REPO, _GOAL_REL)
            if os.path.isfile(goals_path):
                goals_before = open(goals_path, encoding="utf-8").read()
                try:
                    g_ok = _apply_goal({"id": "g-1", "target": "goal", "op": "upsert",
                                        "slug": "selftest-goal", "area": "amplifier",
                                        "content": "自检建的目标,理由至少十个字用于过 minLength。",
                                        "title": "自检目标", "horizon": None, "success": None,
                                        "submitted_at": None})
                    chk("goal 新建落地", g_ok.get("ok") and g_ok.get("created"))
                    # 0076:归属唯一 —— 没归属的目标算不进任何领域的份额,等于隐形
                    chk("goal 归属领域落地(0076)", g_ok.get("area") == "amplifier")
                    try:
                        _apply_goal({"id": "g-1b", "target": "goal", "op": "upsert",
                                     "slug": "selftest-goal-2", "content": "十个字以上的理由。",
                                     "area": "no-such-area"})
                        chk("goal 的 area 不在闭集应拒", False)
                    except ingress.Rejected:
                        chk("goal 的 area 不在闭集应拒", True)

                    for k, bad in (("budget", 99), ("status", "done")):
                        try:
                            _apply_goal({"id": "g-2", "target": "goal", "op": "upsert",
                                         "slug": "selftest-goal", "content": "十个字以上的理由。",
                                         k: bad})
                            chk(f"goal 的 {k} 任何工具不可写", False)
                        except ingress.Rejected:
                            chk(f"goal 的 {k} 任何工具不可写", True)

                    # 校验红 → 字节级回滚(horizon 格式非法,由 goals.schema.json 拦下)
                    pre = open(goals_path, encoding="utf-8").read()
                    try:
                        _apply_goal({"id": "g-3", "target": "goal", "op": "upsert",
                                     "slug": "selftest-goal", "content": "十个字以上的理由。",
                                     "horizon": "not-a-date"})
                        chk("goal 校验红则整文件回滚", False)
                    except ingress.Rejected:
                        chk("goal 校验红则整文件回滚",
                            open(goals_path, encoding="utf-8").read() == pre)
                finally:
                    with open(goals_path, "w", encoding="utf-8") as f:
                        f.write(goals_before)          # 自检不留痕
                    subprocess.run([sys.executable,
                                    os.path.join(_repo.REPO, "project", "materialize",
                                                 "compile", "views", "gen-projects-view.py")],
                                   capture_output=True, text=True, timeout=60)
                chk("goal 自检后 goals.yaml 字节级还原",
                    open(goals_path, encoding="utf-8").read() == goals_before)

            # ── ADR 0076:area 是配额的真相源 —— Goodhart 防御从 goal 搬到这里 ──────
            areas_path = os.path.join(_repo.REPO, _AREA_REL)
            if os.path.isfile(areas_path):
                areas_before = open(areas_path, encoding="utf-8").read()
                try:
                    a_ok = _apply_area({"id": "a-1", "target": "area", "op": "upsert",
                                        "slug": "selftest-area",
                                        "content": "自检建的领域,理由至少十个字用于过 minLength。",
                                        "title": "自检领域", "standard": None, "objects": None,
                                        "submitted_at": None})
                    chk("area 新建落地", a_ok.get("ok") and a_ok.get("created"))
                    # 新建一律空壳:不占配额、不参与错配度、也接不了项目
                    chk("area 新建 budget=0(空壳,不占配额)", a_ok.get("budget") == 0)
                    chk("area 新建 status=paused(接不了项目)", a_ok.get("status") == "paused")

                    for k, bad in (("budget", 99), ("status", "active")):
                        try:
                            _apply_area({"id": "a-2", "target": "area", "op": "upsert",
                                         "slug": "selftest-area", "content": "十个字以上的理由。",
                                         k: bad})
                            chk(f"area 的 {k} 任何工具不可写(Goodhart)", False)
                        except ingress.Rejected:
                            chk(f"area 的 {k} 任何工具不可写(Goodhart)", True)

                    # 校验红 → 字节级回滚(objects 名非法,由 areas.schema.json 拦下)
                    pre_a = open(areas_path, encoding="utf-8").read()
                    try:
                        _apply_area({"id": "a-3", "target": "area", "op": "upsert",
                                     "slug": "selftest-area", "content": "十个字以上的理由。",
                                     "objects": ["bad name"]})
                        chk("area 校验红则整文件回滚", False)
                    except ingress.Rejected:
                        chk("area 校验红则整文件回滚",
                            open(areas_path, encoding="utf-8").read() == pre_a)
                finally:
                    with open(areas_path, "w", encoding="utf-8") as f:
                        f.write(areas_before)          # 自检不留痕
                    subprocess.run([sys.executable,
                                    os.path.join(_repo.REPO, "project", "materialize",
                                                 "compile", "views", "gen-projects-view.py")],
                                   capture_output=True, text=True, timeout=60)
                chk("area 自检后 areas.yaml 字节级还原",
                    open(areas_path, encoding="utf-8").read() == areas_before)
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
        return 0 if (ingress.selftest() and selftest_appliers()) else 1

    res = run(a.bus, dry_run=a.dry_run)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    if res["rejected"]:
        print(f"\n⚠ {len(res['rejected'])} 条被拒(已留痕到 {STATE})", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
