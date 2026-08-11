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
# → 上溯找 brain-mcp 根 + import _paths。写法与 `offline/dispatch/oc-discuss.py` 同款(与目录深度无关;原参照的 bridge.py 已删)。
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


# ── 公民层异常 → bus 契约 ────────────────────────────────────────────────────
#
# ★ 2026-08-10:四个 bus 适配器**都**需要这一步,所以它只写一次。
#
# G6 把实现搬进公民之后,拒绝从 `ingress.Rejected` 变成了 `CitizenError` /
# `InvariantError` / `StoreError`。bus 的 apply 循环虽然 `except Exception` 兜得住
# (不会崩),但 **`rejected` 台账里的理由会从"契约拒绝"退化成一个不透明的异常名** ——
# 而那份台账正是给人看「这条意图为什么没应用」的。选测也按 `Rejected` 断言。
#
# 谁漏了这一步就静默降级,所以**收成一个函数**,四个适配器一律经它。
_CITIZEN_REJECTS = ("CitizenError", "InvariantError", "StoreError", "ConflictError")


def _as_rejected(call, *args, **kwargs):
    try:
        return call(*args, **kwargs)
    except Exception as error:                              # noqa: BLE001
        if type(error).__name__ in _CITIZEN_REJECTS:
            raise ingress.Rejected(str(error)) from error
        raise


# ── project:公网建/改项目声明(ADR 0071)────────────────────────────
def _project_core_dir():
    """Project 声明层目录 —— **转调公民的 store**,不自持第二份路径解析。

    ADR 0103 A2 之后 project 的 truth 归 `Project.__store__`,重定向与 fail-closed
    开关都在那里(`OC_PROJECT_CORE` + `OC_ALLOW_DECL_OVERRIDE`)。
    这里原本有一份同名环境变量、**不同放行开关**(`OC_ALLOW_PROJECT_CORE_OVERRIDE`)
    的实现 —— 两套开关管同一个变量,是迁移期留下的错。收成一套。
    """
    from project.model import Project
    return Project.__store__.path


def _apply_project_intent(it):
    """bus 意图 → `ProjectManager.project_upsert`。**不是第二份实现**,只是参数换形。

    provenance 头经 contextvar 传 —— bus 路径有真实意图 id 与提交时间,
    这一路要把它们带进文件头(MCP 路径没有,落缺省)。
    """
    from project.model import PROVENANCE
    from project.manager import ProjectManager
    token = PROVENANCE.set({"id": it.get("id"), "submitted_at": it.get("submitted_at")})
    try:
        return _as_rejected(
            ProjectManager().invoke,
            "project_upsert", it["slug"], it["content"], it.get("title"),
            it.get("category"), it.get("division"), it.get("area"),
            it.get("goals"), it.get("members"))
    finally:
        PROVENANCE.reset(token)


def _apply_memory(it):
    """经 `memory_tools.write()` —— 手回流学习用的同一条既有路径(ADR 0021 / learn_deposit 底层)。"""
    import memory_tools as M
    _require_known_slug(it)
    return M.write(it["content"], scope=it["scope"], slug=it.get("slug"), title=it.get("title"))


# ── team:公网直接改团队声明(ADR 0071 §二,推翻 0064「只收推荐」)──────────────
# 落点 = team/core/ 的两个声明源。与 project 同型:写 git 内的声明层,过既有 CI 闸,可 revert。
def _team_scopes():
    """`scope` → (typed 写的操作名, 公民类)。

    ★ ADR 0103 B4 · G6:这里原本是 `_TEAM_FILES`(scope → 文件路径 + 列表键),
    因为旧实现要自己开文件做文本手术。现在落盘归 `Citizen.upsert`,
    门面只需要知道**分派到哪个公民**,不该再自持一份路径解析
    —— 那正是 lane-a 013 §2 说的「凡自己解析声明路径的地方,迁完都该转调
    `<Citizen>.__store__.path`,别留第二份,它必然和 store 的重定向语义静默漂开」。
    """
    from team.model import Resource, Role
    return {"role": ("role_upsert", Role), "resource": ("resource_upsert", Resource)}


# ★ ADR 0103 B4 · G6:`_render_team_entry` / `_upsert_yaml_entry` 两个别名已删 ——
# 本模块最后一个用它们的是 `_apply_team`,而它现在转调公民。
# **落盘动作自此完全不在 appliers 里**,`declare_api` 的结构闸盯着这一点。





def _apply_team(it):
    """bus/MCP 意图 → `TeamManager` 的两个 typed 写。**不是第二份实现,只是参数换形。**

    ★ ADR 0103 B4 · G6:通用五步(锁 · 读旧值 · 文本手术落盘 · revalidate ·
    红则整文件回滚)已由 `Citizen.upsert` 承担,域规则住 `TeamManager` 的两个
    `@write` 方法体。这里只剩**传输层**该做的三件事:

      ① `scope` → 选哪个公民(这正是 008 §2 那个"一个 mutation 两个 target"
         的分派,现在它明确地留在门面层,而不是假装成一个 typed 参数);
      ② `content` 那段**自由 YAML 文本** → 结构化字段(typed 写不收文本);
      ③ 把旧路的入口校验逐条保住(见下)。

    **bus 路径与 MCP 路径仍共用这一份** —— ADR 0071/0072 的原始纪律没变。

    ⚠️ **一处有意的语义变化(不是漂移,记账在此)**:旧实现是**整条替换**
    (`entry = yaml.safe_load(content)` 直接落盘),于是**局部更新会静默丢字段**
    —— 改一句 description 就会把该角色的 `bind` 整列抹掉,那个角色随即失去全部能力。
    新路走 `Citizen.upsert` 的**合并**语义("没给 = 保留旧值")。
    同 lane-a 在 `_apply_project` 上的判定(checklist §4 坑 7):
    **旧路的数据丢失不照抄。** 对等性证明 #2 因此在"body 含全部字段"的用例上逐字节相同,
    在"局部 body"的用例上有意不同 —— 差异只会是"新路多保住了一个字段"。
    """
    import yaml
    scope = it.get("scope")
    scopes = _team_scopes()
    if scope not in scopes:
        raise ingress.Rejected(f"team 意图的 scope 须是 {sorted(scopes)},得到:{scope!r}")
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

    from team.manager import TeamManager
    operation, cls = scopes[scope]
    unknown = sorted(set(entry) - set(cls.__fields__))
    if unknown:
        # 旧路靠 validate_roster 的 additionalProperties:false 事后拦;这里提前说清楚是哪个键。
        raise ingress.Rejected(f"team {scope} 条目含未声明字段:{unknown}")
    result = _as_rejected(TeamManager().invoke, operation, name, **entry)
    return {"ok": True, "file": result["file"], "name": name, "scope": scope,
            "created": result["created"]}


# ── goal / area:实现已迁至 `goal/manager.py`(ADR 0103 G6)───────────────────
#
# `_apply_goal`(96 行)与 `_apply_area`(82 行)整段删除:通用五步(锁 · 读旧值 ·
# 文本手术落盘 · revalidate · 红则整文件回滚)现在由 `domain/citizen.py::Citizen.upsert`
# 承担,域特有规则住 `GoalManager` 的两个 `@write` 方法体。
#
# **bus 路径与 MCP 路径仍共用同一份实现** —— 那是 ADR 0071/0072 的原始纪律,
# 这次只是把"同一份"从这里换到了公民自己身上。落盘字节由对等性证明 #2 守住
# (六条用例 · goals.yaml/areas.yaml 逐字节相同)。
_GOAL_REL = os.path.join("goal", "core", "goals.yaml")
_AREA_REL = os.path.join("goal", "core", "areas.yaml")   # 领域表(0076;两表并排住同一目录)


def _valid_areas():
    """active 领域的 slug 闭集(ADR 0076)。领域层不在 → None,调用方降级为跳过。

    ⚠️ 留在这里是因为 **`_apply_project` 还要用它**(项目也归属领域)。
    goal 自己的那份闭集现在是 `Area.keys(status="active")`。
    project 迁到对象模型之后,这个函数随之消失。
    """
    import yaml
    p = os.path.join(_repo.REPO, _AREA_REL)
    if not os.path.isfile(p):
        return None
    doc = yaml.safe_load(open(p, encoding="utf-8")) or {}
    return set(a["slug"] for a in (doc.get("areas") or [])
               if (a or {}).get("slug") and (a or {}).get("status") == "active")


def _goal_manager():
    """bus 路径的 goal 适配器。惰性 import —— 裸 host 上可能没有仓根在 path 里。"""
    from goal.manager import GoalManager
    return GoalManager()


def _apply_goal_intent(it):
    """bus 意图 → `GoalManager.goal_upsert`。**不是第二份实现**,只是参数换形。"""
    from goal.model import Area
    area = it.get("area")
    resolved = Area.get(area) if area in Area.keys() else area
    return _as_rejected(
        _goal_manager().invoke,
        "goal_upsert", slug=it["slug"], why=it["content"], area=resolved,
        title=it.get("title"), horizon=it.get("horizon"), success=it.get("success"))


def _apply_area_intent(it):
    """bus 意图 → `GoalManager.area_upsert`。"""
    return _as_rejected(
        _goal_manager().invoke,
        "area_upsert", slug=it["slug"], why=it["content"], title=it.get("title"),
        standard=it.get("standard"), objects=it.get("objects"))


def _goal_rows():
    from goal.model import Goal
    Goal.__store__.invalidate()
    return Goal.rows()


def _area_rows():
    from goal.model import Area
    Area.__store__.invalidate()
    return Area.rows()


class _Rejected(tuple):
    """自检里"该被拒"的异常集合。

    bus 侧仍是 `ingress.Rejected`(入境安全边界),公民侧是 `CitizenError`
    (领域规则)。两者都算"合法地拒绝了一次非法写入",自检不该在意是哪一个。
    """

    def __new__(cls):
        from domain import CitizenError
        return super().__new__(cls, (ingress.Rejected, CitizenError))


_REJECTED = _Rejected()


APPLIERS = {"memory": _apply_memory, "team": _apply_team,
            "project": _apply_project_intent,
            "goal": _apply_goal_intent, "area": _apply_area_intent}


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
            "OC_PROJECT_CORE", "OC_ALLOW_DECL_OVERRIDE")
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
            res_mem = _apply_memory(it_mem)
            # ⚠️ 2026-08-10 修:原来断言的是 `reg.memory_path()` = 旧的
            #    `<HERMES_HOME>/projects/<slug>/memory.md`。而 M1 之后 `memory_tools.write`
            #    写的是**中心 Memory 空间** `<HERMES_HOME>/memory/<slug>/memory.md`
            #    —— `context/domain.yaml` 那条 mutation 的 note 白纸黑字写着
            #    「不再写旧 projects/<slug>/memory.md」。断言没跟着改,于是这条一直红着,
            #    而**红在没人跑的选测里就等于不存在**(它不在回归脚本里)。
            mem_path = os.path.join(tmp, "memory", res_mem["file"])
            chk("memory 落地写入(中心 Memory 空间)", os.path.isfile(mem_path)
                and "selftest 内容" in open(mem_path, encoding="utf-8").read())

            # ── ADR 0071:team 直接改声明源(替代旧的推荐台账)────────────────────
            from team.model import Resource as _Res
            res_path = _Res.__store__.path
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
                    "# team/core/catalog.yaml" in after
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
                res = _apply_project_intent(it_proj)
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
                _apply_project_intent({**it_proj, "id": "p-2", "content": "改了描述"})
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
                    _apply_project_intent(bad_cat)
                    chk("非法 category 应拒", False)
                except ingress.Rejected:
                    chk("非法 category 应拒", True)

                # ADR 0076 不变式 9:无主项目在**入口**就被挡,不留到 CI 才红
                try:
                    _apply_project_intent({**it_proj, "id": "p-4", "slug": "selftest-orphan",
                                    "area": None})
                    chk("新建项目缺 area 应拒(无主项目 = 注意力黑洞)", False)
                except ingress.Rejected:
                    chk("新建项目缺 area 应拒(无主项目 = 注意力黑洞)", True)
                try:
                    _apply_project_intent({**it_proj, "id": "p-5", "slug": "selftest-badarea",
                                    "area": "no-such-area"})
                    chk("area 不在 active 闭集应拒", False)
                except ingress.Rejected:
                    chk("area 不在 active 闭集应拒", True)
                try:
                    _apply_project_intent({**it_proj, "id": "p-6", "slug": "selftest-badgoal",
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
                    g_ok = _apply_goal_intent({"id": "g-1", "target": "goal", "op": "upsert",
                                               "slug": "selftest-goal", "area": "amplifier",
                                               "content": "自检建的目标,理由至少十个字用于过 minLength。",
                                               "title": "自检目标", "horizon": None,
                                               "success": None, "submitted_at": None})
                    chk("goal 新建落地", g_ok.get("ok") and g_ok.get("created"))
                    # 0076:归属唯一 —— 没归属的目标算不进任何领域的份额,等于隐形
                    chk("goal 归属领域落地(0076)", g_ok.get("area") == "amplifier")
                    try:
                        _apply_goal_intent({"id": "g-1b", "target": "goal", "op": "upsert",
                                            "slug": "selftest-goal-2",
                                            # ⚠️ 这条理由必须**本身合格**(≥10 字),
                                            #    否则这条断言会因为 why 太短而"通过",
                                            #    而它声称验的是 area 不在闭集 —— 那是假绿。
                                            "content": "十个字以上的理由,用于让本条只因 area 被拒。",
                                            "area": "no-such-area"})
                        chk("goal 的 area 不在闭集应拒", False)
                    except _REJECTED:
                        chk("goal 的 area 不在闭集应拒", True)

                    # ★ ADR 0103 改了这条断言的**形状**,没改它守的性质。
                    #   旧模型:多带一个 budget/status 键 → applier 纵深防御 `raise`。
                    #   新模型:`founder_only` 让这两个字段**在方法签名里根本不存在**,
                    #   多带的键连接不上参数,写入时既有值原样保留。
                    #   所以正确的断言从「应该抛」变成「值没被改动」—— 后者更强:
                    #   它直接盯住我们真正在乎的东西(值),而不是抛不抛这个中间现象。
                    for k, bad in (("budget", 99), ("status", "done")):
                        _apply_goal_intent({"id": "g-2", "target": "goal", "op": "upsert",
                                            "slug": "selftest-goal",
                                            "content": "十个字以上的理由,本条应当写入成功。", k: bad})
                        row = next((r for r in _goal_rows() if r.get("slug") == "selftest-goal"),
                                   {})
                        chk(f"goal 的 {k} 任何工具不可写(值未被改动)", row.get(k) != bad)

                    # 校验红 → 字节级回滚(horizon 格式非法,由 goal/model.py 的字段修饰拦下;
                    #  原 goals.schema.json 已于 G8-2 删除)
                    pre = open(goals_path, encoding="utf-8").read()
                    try:
                        _apply_goal_intent({"id": "g-3", "target": "goal", "op": "upsert",
                                            "slug": "selftest-goal",
                                            "content": "十个字以上的理由,自检用的合格理由。",
                                            "horizon": "not-a-date"})
                        chk("goal 校验红则整文件回滚",
                            open(goals_path, encoding="utf-8").read() == pre)
                    except _REJECTED:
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
                    a_ok = _apply_area_intent({"id": "a-1", "target": "area", "op": "upsert",
                                               "slug": "selftest-area",
                                               "content": "自检建的领域,理由至少十个字用于过 minLength。",
                                               "title": "自检领域", "standard": None,
                                               "objects": None, "submitted_at": None})
                    chk("area 新建落地", a_ok.get("ok") and a_ok.get("created"))
                    # 新建一律空壳:不占配额、不参与错配度、也接不了项目
                    chk("area 新建 budget=0(空壳,不占配额)", a_ok.get("budget") == 0)
                    chk("area 新建 status=paused(接不了项目)", a_ok.get("status") == "paused")

                    # ★ 同 goal:断言形状随 `founder_only` 改成「值未被改动」(见上)。
                    #   这是 Goodhart 防线最要紧的一条 —— budget 是 project-learner
                    #   被考核的分母。
                    for k, bad in (("budget", 99), ("status", "active")):
                        _apply_area_intent({"id": "a-2", "target": "area", "op": "upsert",
                                            "slug": "selftest-area",
                                            "content": "十个字以上的理由,自检用的合格理由。", k: bad})
                        row = next((r for r in _area_rows() if r.get("slug") == "selftest-area"),
                                   {})
                        chk(f"area 的 {k} 任何工具不可写(Goodhart · 值未被改动)",
                            row.get(k) != bad)

                    # 校验红 → 字节级回滚(objects 名非法,由 goal/model.py 的字段修饰拦下;
                    #  原 areas.schema.json 已于 G8-2 删除)
                    pre_a = open(areas_path, encoding="utf-8").read()
                    try:
                        _apply_area_intent({"id": "a-3", "target": "area", "op": "upsert",
                                            "slug": "selftest-area",
                                            "content": "十个字以上的理由,自检用的合格理由。",
                                            "objects": ["bad name"]})
                        chk("area 校验红则整文件回滚",
                            open(areas_path, encoding="utf-8").read() == pre_a)
                    except _REJECTED:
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
