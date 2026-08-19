"""brain-mcp · app/snapshot — 座舱人面投影:读 12 个源 → 聚合 → 逐源容错。

契约见 `oc-cockpit/PLAN.md` §4.1。两条不变式在这里落地:

1. **可用性不做乘法**:每个源单独跑、单独标 `ok`;任一源挂掉只影响它自己那一块,
   其余字段照常产出。裸 host 上"全挂"依然产出结构完整的快照。
2. **只能由白名单构造**:本模块不直接把任何底层对象放进快照,一律经 `egress`。
"""
import datetime
import os
import sys

# 本文件可被**直接执行**(`--selftest` / `--dry-run`),那时只有自己所在目录在 sys.path
# → 上溯找 brain-mcp 根 + import _paths。写法与 `offline/dispatch/oc-discuss.py` 同款(与目录深度无关;原参照的 bridge.py 已删)。
_R = os.path.dirname(os.path.abspath(__file__))
while _R != os.path.dirname(_R) and not os.path.isfile(os.path.join(_R, "_paths.py")):
    _R = os.path.dirname(_R)
if _R not in sys.path:
    sys.path.insert(0, _R)
import _paths  # noqa: F401,E402 — brain-mcp 全子目录入 path

import _repo  # noqa: E402
import egress as W  # noqa: E402
from adapters import focus as A_focus
from adapters import cron_adapter as A_cron
from adapters import health as A_health
from adapters import infra as A_infra
from adapters import kanban as A_kanban
from adapters import memory as A_memory
from adapters import desk as A_desk
from adapters import notebook as A_notebook
from adapters import project_intent as A_project_intent
from adapters import projects as A_projects
from adapters import records as A_records
from adapters import activity_panorama as A_activity
from adapters import runners as A_runners
from adapters import resources as A_resources
from adapters import team_projection as A_team
from adapters import usage as A_usage
from adapters import storage_health as A_storage_health
from adapters import workitems as A_workitems

SCHEMA_VERSION = 1

# ★ 跨进程再入保险(2026-07-27 fork bomb 之后加)
#
# 那次的环是:snapshot → health → doctor → `python3 cockpit_routes.py` → selftest → snapshot。
# 已经从两处断开(health 不再调 doctor、doctor 禁止自指 cmd),但那两道都是
# **对已知路径**的。这一道不看路径:只要你是某次 build 派生出的子进程,就不让你再 build。
#
# 用 PID 而不是布尔值:子进程会继承环境变量,比对 PID 才能分清
# "我继承自祖先的 build"(→ 拒)和"这是我自己设的"(→ 放行,同进程多线程不误伤)。
_REENTRY_ENV = "OC_SNAPSHOT_BUILD_PID"


class SnapshotReentry(RuntimeError):
    """在一次 snapshot 构建的子进程里又去构建 snapshot。"""


def _now():
    return datetime.datetime.now().astimezone().replace(microsecond=0).isoformat()


def probe(fn, *a, **kw):
    """跑一个只读探头,**永不抛**。返回 `(payload_or_None, meta)`。

    形状刻意与底层 `sweep()` 的逐探头容错一致——那边失败填 `__error__` 而不让整体抛,
    这边失败填 `ok:false`。同一个哲学。
    """
    t = _now()
    try:
        return fn(*a, **kw), {"ok": True, "fetched_at": t, "error": None}
    except Exception as e:
        return None, {"ok": False, "fetched_at": t,
                      "error": W.error_text(f"{type(e).__name__}: {e}")}


EMPTY_PIPELINE = {"board": None, "cursor": 0, "ready": [], "running": [],
                  "blocked": [], "recent_events": []}
EMPTY_FOCUS = {"main_thread": "", "week_top": [], "not_doing": []}


def _attn_of(table, slug):
    """项目的归属键(area 单值 + goals 多值)。声明层拿不到就一个键都不加。

    **不补空值**:`area: null` 与"这个源没接上"在前端是两件事,别混。
    """
    row = (table or {}).get(slug)
    if not row:
        return {}
    out = {"goals": list(row.get("goals") or [])}
    if row.get("area"):
        out["area"] = row["area"]
    out["status"] = row.get("status") or "active"
    return out


def build(board=None, since_event_id=0, generator="brain-projection", applied_intents=None,
          principal=None):
    """产出一份完整快照。**任何单源失败都不会让本函数抛。**

    例外:检测到跨进程再入时立即抛 `SnapshotReentry` —— 那不是"某个源挂了",
    是调用拓扑错了,必须大声报而不是静默降级。
    """
    owner, mine = os.environ.get(_REENTRY_ENV), str(os.getpid())
    if owner and owner != mine:
        raise SnapshotReentry(
            f"本进程(pid={mine})是 snapshot 构建(pid={owner})派生的子进程,拒绝再次构建。"
            " 检查是谁在 build 期间拉起了会建 snapshot 的子进程。")
    os.environ[_REENTRY_ENV] = mine
    try:
        return _build(board, since_event_id, generator, applied_intents, principal)
    finally:
        if os.environ.get(_REENTRY_ENV) == mine:
            os.environ.pop(_REENTRY_ENV, None)


# decision_queue 的 severity 输入轴(2026-08-12,接续 ADR 0112 的已知缺口)。
# 与座舱 `workItemPriority(labels) = impact*4 + urgency` 同一套权重
# (cockpit/web/src/work-item-labels.ts 的 IMPACT_RANK/URGENCY_RANK),压成三档。
_IMPACT_RANK = {"critical": 4, "high": 3, "medium": 2, "low": 1, "negligible": 0}
_URGENCY_RANK = {"immediate": 3, "soon": 2, "normal": 1, "whenever": 0}


def _severity_lookup(raw_workitems):
    """`raw_workitems`(已经在本次快照里取过一遍)→ `severity_of(board) -> str`。

    ★ 不另开一趟 WorkItem store 扫描 —— `A_workitems.read()` 这一份数据本来就要进
    快照的 `workitems` 段,这里只是多读它一遍内存里已有的结果。看板投影层
    (`egress.decision_queue`)保持"构造式白名单、零跨域依赖"不变,查表这一步
    留在有数据的这一层做。
    """
    table = {}
    for item in raw_workitems or []:
        runtime = item.get("runtime") or {}
        board_ref = str(runtime.get("board_ref") or "")
        if not board_ref.startswith("kanban://"):
            continue
        labels = item.get("labels") or {}
        impact = _IMPACT_RANK.get(labels.get("impact"))
        urgency = _URGENCY_RANK.get(labels.get("urgency"))
        if impact is None or urgency is None:
            continue          # 没分级的活:查不出,decision_queue 落它自己的默认档
        score = impact * 4 + urgency
        severity = "high" if score >= 12 else "medium" if score >= 6 else "low"
        table[board_ref[len("kanban://"):]] = severity

    def severity_of(board):
        return table.get(str(board or ""))
    return severity_of


def _owner_of_ref(ref):
    """`principal://x` / `agent://x` → `x`;别的形状 → `""`(判不出)。"""
    text = str(ref or "")
    for scheme in ("principal://", "agent://"):
        if text.startswith(scheme):
            return text[len(scheme):]
    return ""


def _visibility(principal):
    """返回 `can_see(board) -> bool`,并**带一层缓存**(一次快照要问几十次同样的板)。

    上游不可达时返回 `None` = **判不出可见性**。调用方据此选择不过滤 ——
    宁可不裁,也不要因为一次 import 失败就把人的整块看板变空
    (那会表现成"我的活全没了",是最吓人也最难反查的一种失败)。
    """
    if not principal:
        return None
    try:
        _repo.ensure_brain_mcp()
        import workitem_dispatch as DISPATCH
    except Exception:  # noqa: BLE001
        return None
    cache = {}

    def can_see(slug):
        key = str(slug or "")
        if key not in cache:
            try:
                cache[key] = bool(DISPATCH.can_see(key, principal))
            except Exception:  # noqa: BLE001 —— 单块板判不了就当可见,别整片吞掉
                cache[key] = True
        return cache[key]
    return can_see


def _scope_to_principal(snap, principal):
    """把**运行期**资源裁到这个 principal 名下。声明期的一律不动。

    分区规则一个字不改地照搬 ADR 0091 §2 与 team/core/skills/oc-user-dimension.md:

        声明期的不分区(projects / areas / goals / team / infra / health / notebook)
        运行期的归人(WorkItem / Card / Run / 待人项 / cron)

    **可见性判据复用 `workitem_dispatch.can_see`** —— 与 `work_next` / `work_pending`
    走的是同一条规则:`wi_*` 活板按 owner,项目板按声明的 `members`(没声明就是没分区 → 可见)。
    在这里另写一份判据,就会出现「手领得到但座舱看不见」这种最难查的不一致。
    """
    can_see = _visibility(principal)
    if can_see is None:
        return snap                      # 无身份 / 判不出 → 不裁(见 `_visibility`)

    who = str(principal)
    if isinstance(snap.get("workitems"), list):
        snap["workitems"] = [w for w in snap["workitems"]
                             if _owner_of_ref(w.get("created_by_ref")) == who]
    # 板维度的四块:板不可见 → 整块不出。它们都带 board,判据统一。
    if isinstance(snap.get("boards"), dict):
        snap["boards"] = {k: v for k, v in snap["boards"].items() if can_see(k)}
    for key in ("boards_detail", "board_graphs", "runs", "pending"):
        if isinstance(snap.get(key), list):
            snap[key] = [x for x in snap[key] if can_see(x.get("board"))]
    if isinstance(snap.get("decision_queue"), list):
        snap["decision_queue"] = [d for d in snap["decision_queue"] if can_see(d.get("board"))]
    # `work_pipeline` 是单板摘要 —— 那块板看不见就整块清空(不留半截计数)。
    pipe = snap.get("work_pipeline")
    if isinstance(pipe, dict) and pipe.get("board") and not can_see(pipe["board"]):
        snap["work_pipeline"] = dict(EMPTY_PIPELINE)
    return snap


def _build(board=None, since_event_id=0, generator="brain-projection", applied_intents=None,
           principal=None):
    """`principal` = 这份快照给**谁**看。**它现在真的过滤**(见 `_scope_to_principal`)。

    ## 这里曾经有一个两层互相甩锅的洞(2026-08-06 修)

    改造前本函数的注释写着「★ 它**不做过滤**……过滤放在呈现层」,而呈现层那一份
    (`panel/src/principal.ts::scopeCockpit`)已被 ADR 0091 W3 删成恒等函数,
    删它的论据恰恰是「**大脑侧快照本来就按 principal 裁**」(ADR 0091 §6.4.1)。

    **两处注释互相指认对方在过滤,实际两处都不过滤。** 后果是公网座舱对任何已认证用户
    返回全部 WorkItem / 卡 / 记录 —— partner 能看到创始人的全部活,
    直接违反 0091 §2「运行期恒有唯一 owner」与 oc-user-dimension.md 的
    「一个资源恰好一个 owner,所有权永不共享」。

    修法按 0091 的主旨:**同一份真相不留第二份实现** —— 过滤收回取数层这一处,
    并复用执行面已经在用的同一条规则(`workitem_dispatch.can_see`),不另写判据。

    `principal=None`(私域本地 stdio / 单用户)→ 不过滤,一切照旧。
    """
    sources = {}

    digest, sources["kanban"] = probe(A_kanban.digest, board=board, since_event_id=since_event_id)
    # ★ 收件箱必须**跨板**(2026-08-06)。`digest` 是单板的(给大脑每轮注入用),
    #   ADR 0087 一活一板之后,拿它派生 decision_queue = 只看得见项目板 =
    #   **手 blocked 的卡永远进不了收件箱**。同一份快照里其余源早就是全板扫的。
    blocked_all, sources["blocked"] = probe(A_kanban.blocked)
    pending_all, sources["pending"] = probe(A_kanban.pending)
    all_boards, sources["boards"] = probe(A_kanban.boards)
    active_runs, sources["runs"] = probe(A_kanban.runs)
    board_graphs, sources["board_graphs"] = probe(A_kanban.graphs)
    boards_detail, sources["boards_detail"] = probe(A_kanban.boards_detail)
    cron_jobs, sources["cron"] = probe(A_cron.jobs)
    raw_workitems, sources["workitems"] = probe(A_workitems.read)
    usage_doc, sources["usage"] = probe(A_usage.read)
    comps, sources["health"] = probe(A_health.components)
    infra_buckets, sources["infra"] = probe(A_infra.buckets)
    # 结构性问题**单独探**:它只看声明、不需要体检落盘,所以体检没跑过时
    # `buckets` 会抛而它照样出得来 —— 那时候它更该被看见,不是更不该。
    infra_findings, _ = probe(A_infra.findings)
    projects, sources["projects"] = probe(A_projects.index)
    areas, sources["areas"] = probe(A_projects.areas)
    goals, sources["goals"] = probe(A_projects.goals)
    proj_attn, _ = probe(A_projects.project_attention)
    records, sources["records"] = probe(A_records.index)
    team_view, sources["team"] = probe(A_team.view)
    mem, sources["memory"] = probe(A_memory.index, principal=principal)
    desk, sources["desk"] = probe(A_desk.index, principal=principal)
    pintents, sources["project_intents"] = probe(A_project_intent.index, principal=principal)
    storage_health, sources["storage"] = probe(A_storage_health.read)
    nb, sources["notebook"] = probe(A_notebook.index)
    resources, sources["resources"] = probe(A_resources.index)
    foc, sources["focus"] = probe(A_focus.read)
    runner_nodes, sources["runners"] = probe(A_runners.nodes, principal=principal)
    panorama, sources["activity"] = probe(A_activity.panorama, principal=principal)

    snap = {
        "schema_version": SCHEMA_VERSION,
        "generated_at": _now(),
        "generator": generator,
        "applied_intents": list(applied_intents or []),
        "sources": sources,

        # 顶条:唯一无系统源的一块;读不到就是空态,前端不许拿假数据占位
        "focus": foc or EMPTY_FOCUS,

        # 最高价值块:blocked 卡确定性派生。**跨全部活板**(见上)。
        # 源不可达时退回单板 digest —— 退回是兜底不是常态,总比整块空掉好。
        # severity 接 WorkItem 的 impact/urgency(2026-08-12,见 `_severity_lookup`);
        # `raw_workitems` 读不到时 `_severity_lookup(None)` 给一张空表,`decision_queue`
        # 自己会退到 `_DEFAULT_SEVERITY` —— 兜底路径与本改动前逐字一致。
        "decision_queue": W.decision_queue(
            blocked_all if blocked_all is not None else digest,
            severity_of=_severity_lookup(raw_workitems),
        ) if (blocked_all is not None or digest) else [],

        "work_pipeline": W.pipeline(digest) if digest else dict(EMPTY_PIPELINE),

        # 每板状态(ADR 0065 裁决 A · brief B5):work_pipeline 是**单块板**的快照,
        # 于是只有恰好等于 pipeline.board 的那个项目拿得到真数,其余全是 0 ——
        # 而 0 与"不知道"在类型上分不开。boards 给出全部板,投影侧按项目自己的 board 取。
        # ★ 不可达时是 **None 不是 {}**:空字典 = "查过了一块板都没有",与"查不了"是两回事;
        #   下游(checkup 的 S3 / 面板的 toProjectCard)靠这个区别决定是给 0 还是给 null。
        "boards": W.boards(all_boards),

        "cost": W.cost(usage_doc["results"]) if usage_doc else {},
        "health": {"components": comps or [], "summary": A_health.summary(comps or [])},

        # 产能视角(ADR 0068):与 health 同源不同投影 —— 那边按 layer 给 doctor,这边按
        # category×domain 给 cockpit 基建频道。双组织,永不合并。
        # `findings` = 声明有病(去改 YAML);`buckets[].health` = 服务有病(去重启)。
        # 两类修的地方完全不同,故并列而不混。
        "infra": {"buckets": infra_buckets or {}, "findings": infra_findings or []},

        # per-project 维度(PLAN §7 未决 5):只出身份索引,不出正文/私域路径
        # area(单值归属,ADR 0076)与 goals 引用(多对多,ADR 0073)从声明层的派生视图
        # 合进来 —— registry 是物化层,不该也不会知道"这个项目归哪个领域/服务哪些目标"
        # (那是声明,ADR 0069 三层分离)。
        "projects": [{**p, **_attn_of(proj_attn, p.get("slug"))}
                     for p in (projects or [])],
        "memory": mem,
        "desk": desk,

        # 逐 project 的意图图**索引**(ADR 0109)。正文永不在此 —— 与 notebook 同一条纪律。
        # ★ 键缺失 = 那个项目的图读不到(源不可达/未绑 $OC_PROJECT_INTENT_STORE/越权),
        #   `nodes: []` = 权威确认这个项目一条意图都没有。**两者渲染必须不同**:
        #   把"读不到"显示成"没有意图",与把未接线看板显示成 0 张卡是同一类谎。
        # ⚠️ 与 `applied_intents` / 公网写提案队列同名不同物,永不合并。
        "project_intents": pintents,
        "storage": storage_health,
        "learning": {"notebook": nb or [], "resources": resources or []},
        # Team 是对象域:完整源必须同时有浅层 roster 与资源门户。portal 缺失时源标红,
        # 不再用角色计数冒充一个可用的对象视图。
        "team": team_view or {"roster": []},

        # 裁决 A:底层无真相源 → 恒为空占位,等底层长出来。这不是 bug,是宪法。
        "opportunity": [],
    }
    if runner_nodes is not None:
        snap["runners"] = W.runner_nodes(runner_nodes)
    # 观测全景。源失败时**省略键**,与 runs/board_graphs 同一条降级纪律:
    # 空对象会被前端读成「一个席位都没有、一个候选都没有」,而那正是这块数据
    # 最不该说的谎 —— 看不见和看见了没有,是两件事。
    if panorama is not None:
        snap["activity"] = W.activity(panorama)
    # 活跃 Run 是 Backlog Card + `work.runtime-db` lease/event 的只读投影。
    # 源失败时省略键,不拿 [] 冒充“没有运行”。
    if active_runs is not None:
        snap["runs"] = W.runs(active_runs)
    # Card 执行子图(ADR 0083):metadata-only,正文走按需端点。同样是源失败省略键 ——
    # [] = “查过了一张图都没有”(前端渲染空态),缺席 = “查不了”(前端渲染源故障)。
    if board_graphs is not None:
        snap["board_graphs"] = W.card_graphs(board_graphs)
    # 六列看板(ADR 0083):与 `work_pipeline`(单板三栏摘要,给大脑注入用)**并列不合并** ——
    # 那个是摘要,这个是人要操作的板;少了 triage/todo 两列就分不出「未分诊」与「已就绪」。
    if boards_detail is not None:
        snap["boards_detail"] = W.boards_detail(boards_detail)
    # 定时任务:只读。prompt/script 正文在 egress 被构造式挡下(ADR 0082 §4 不可控面)。
    if cron_jobs is not None:
        snap["cron"] = W.cron_jobs(cron_jobs)
    if raw_workitems is not None:
        snap["workitems"] = W.workitems(raw_workitems)
    # 待人项(HITL)。源失败省略键,不拿 [] 冒充"没有要你处理的" —— 那是最坏的一种谎。
    if pending_all is not None:
        snap["pending"] = W.pending(pending_all)
    # Records 是 metadata-only 权威索引。源失败时省略键,不拿 [] 冒充“确认没有历史”。
    if records is not None:
        snap["records"] = W.records(records)
    # 领域层(ADR 0076)与目标层(ADR 0073)。★ 拿不到就**不出这个键**(不是 [])——
    # 缺席 = 该层尚未落地(座舱降级);空数组 = 你一个都没设(那是要报的)。
    if areas is not None:
        snap["areas"] = areas
    if goals is not None:
        snap["goals"] = goals
    _scope_to_principal(snap, principal)
    if usage_doc:
        # 这三个键在白名单**之后**加,与 `_probes` 同法。都是数值/布尔,不带任何字符串出境。
        # `_collected_at`/`_stale`:用量是 cron 采的,不是实时的 —— 新鲜度必须随数据一起走,
        # 否则面板会把"上次采集周期的花费"当成"现在的花费"(见 adapters/usage 的立场)。
        snap["cost"]["_probes"] = A_usage.probe_status(usage_doc["results"])
        snap["cost"]["_collected_at"] = usage_doc["at"]
        snap["cost"]["_stale"] = usage_doc["stale"]
    return snap


def selftest():
    """裸 host 上也必须全绿——这正是"可用性不做乘法"的验收。"""
    ok, fail = 0, []

    def chk(name, cond):
        nonlocal ok
        if cond:
            ok += 1
        else:
            fail.append(name)

    snap = build()
    chk("build 不抛", isinstance(snap, dict))
    chk("schema_version", snap["schema_version"] == SCHEMA_VERSION)
    # 源清单写死在断言里,是为了让"加了一个源却忘了想清楚它的降级语义"这件事变红。
    # 加源时**必须**同步改这里,并顺手确认:该源失败时顶层那个键是缺席、None、还是空容器?
    # (三者语义不同 —— boards: None=查不了 / {}=一块板都没有;
    #   areas/goals: 缺席=该层未落地(座舱降级)/ []=你一个都没设(那是要报的))
    # 2026-08-06:+blocked(收件箱跨板的源)+pending(待人项)。
    # 两者的降级语义:blocked 失败 → decision_queue 退回单板 digest(兜底,不是常态);
    # pending 失败 → 顶层 `pending` **缺席**(不是 []),因为 [] = "查过了没有要你处理的",
    # 而那是最坏的一种谎。
    expected = {"kanban", "blocked", "pending", "boards", "boards_detail", "runs",
                "board_graphs", "workitems",
                "records", "cron", "usage", "health", "infra", "projects", "areas", "goals",
                "team", "memory", "desk", "storage", "notebook", "resources", "focus", "runners",
                "project_intents", "activity"}
    # boards_detail 与 cron 是后加的源,当时漏了同步本断言(正是上面那条纪律要防的事)。
    # 补上时按纪律逐个想过降级语义,两者都取**缺席**:
    #   boards_detail 失败 → 顶层 `boards_detail` 缺席(:185 `is not None` 守着)
    #   cron 失败          → 顶层 `cron` 缺席(:188 同款守卫)
    # 都是「这一层查不了」而非「这一层是空的」,与 boards:None 同义;
    # 与 areas/goals 的 `[]`=你一个都没设 刻意不同 —— 后者要报,前者不要。
    chk(f"{len(expected)} 个源都有 ok 标记", set(snap["sources"]) == expected
        and all("ok" in v for v in snap["sources"].values()))
    chk("deprecated tasks 兼容字段已删除", "tasks" not in snap and "tasks" not in snap["sources"])
    chk("opportunity 恒空(裁决 A)", snap["opportunity"] == [])
    chk("单源失败不影响结构", all(k in snap for k in
        ("focus", "decision_queue", "work_pipeline", "cost", "health", "infra", "projects",
         "learning", "team")))

    # 白名单:构造性保证——喂脏数据进去,多余字段出不来
    dirty = {"board": "b", "cursor": 1, "ready": [], "running": [], "blocked": [
        {"id": 1, "title": "t", "assignee": "a", "status": "blocked",
         "secret": "SHOULD-NOT-LEAK", "body": "正文不许出"}],
        "recent_events": [], "text": "预渲染大段中文不许出"}
    pipe = W.pipeline(dirty)
    chk("卡只出五字段", set(pipe["blocked"][0]) == set(W.CARD_KEYS))
    chk("digest 的 text 不出", "text" not in pipe)

    dirty_portal = {
        "stats": {"roles": 1, "resources": 1, "by_kind": {"skill": 1}},
        "roles": [{"name": "dev", "division": "engineering", "hand": "claude-code",
                   "does": "实现", "resources": {"skill": ["coding"]}, "prompt": "不许出"}],
        "resources": [{"name": "coding", "kind": "skill", "does": "编码",
                       "labels": {"division": "engineering", "secret": "不许出"},
                       "consumers": ["dev"], "note": "不许出"}],
        "health": {"orphans": [], "thin_roles": [], "no_desc": [], "dup_desc": []},
        "planes": [{"does": "不许出"}], "candidates": [{"note": "不许出"}],
        "suggestions": [{"body": "不许出"}],
    }
    picked_portal = W.team_portal(dirty_portal)
    chk("Team portal 只出四镜头", set(picked_portal) == set(W.TEAM_PORTAL_KEYS))
    chk("Team role/resource 内层同为构造式白名单",
        "prompt" not in picked_portal["roles"][0]
        and "note" not in picked_portal["resources"][0]
        and "secret" not in picked_portal["resources"][0]["labels"])

    run = W.runs([{
        "board": "b", "card_id": 7, "run_id": 11, "title": "t", "assignee": "dev",
        "status": "running", "holder": "INVALID", "depends_on": [3],
        "unlocks": [8],
        "last_event": {"id": 9, "kind": "status", "created_at": "2026-07-28T01:00:00+08:00",
                       "payload": {"secret": "SHOULD-NOT-LEAK"}},
        "body": "正文不许出", "result": "结果正文不许出",
    }])[0]
    chk("run_id/card 引用保持原生类型且 holder 非闭集降 unknown",
        run["run_id"] == 11 and run["card_id"] == 7
        and run["depends_on"] == [3] and run["unlocks"] == [8]
        and run["holder"] == "unknown")
    chk("Run 只出白名单字段,event payload/正文/result 不出",
        set(run) == {"board", "card_id", "run_id", "title", "assignee", "status",
                     "holder", "depends_on", "unlocks", "last_event"}
        and set(run["last_event"]) == {"id", "kind", "created_at"})
    run_text_id = W.runs([{
        "board": "b", "card_id": "t_7", "run_id": "run_opaque", "title": "t", "assignee": "dev",
        "status": "ready", "holder": "system", "depends_on": ["t_3"],
        "unlocks": ["t_8"],
    }])[0]
    chk("Run 支持字符串 card id 与不透明 run handle",
        run_text_id["card_id"] == "t_7"
        and run_text_id["run_id"] == "run_opaque"
        and run_text_id["depends_on"] == ["t_3"]
        and run_text_id["unlocks"] == ["t_8"])

    rec = W.records([{
        "schema_version": 1, "receipt_id": "cmd-1", "type": "change",
        "timestamp": "2026-07-28T10:00:00+08:00", "actor": "cockpit",
        "target_refs": ["goal://north-star"], "outcome": "applied",
        "evidence_refs": ["intent://intent-1", "https://evil.test/?token=SHOULD-NOT-LEAK"],
        "memory_ref": "memory://project/one-creator",
        "body": "正文不许出", "result": {"secret": "SHOULD-NOT-LEAK"},
    }])[0]
    chk("Record 只出索引字段,正文/result 不出",
        set(rec) == {"schema_version", "receipt_id", "type", "timestamp", "actor",
                     "target_refs", "outcome", "evidence_refs", "memory_ref"}
        and rec["evidence_refs"] == ["intent://intent-1"])
    workitem_rec = W.records([{
        "schema_version": 1, "receipt_id": "workitem:wi_opaque:accepted", "type": "workitem",
        "timestamp": "2026-07-28T10:01:00+08:00", "actor": "principal://founder",
        "target_refs": ["workitem://one-creator/wi_opaque", "project://one-creator"],
        "outcome": "accepted",
        "evidence_refs": ["artifact://wi_opaque/release", "records://run:one-creator:7"],
        "body": "正文不许出",
    }])[0]
    chk("WorkItem Record 保留业务/Artifact/Run 引用且不出正文",
        workitem_rec["type"] == "workitem"
        and workitem_rec["target_refs"][0] == "workitem://one-creator/wi_opaque"
        and workitem_rec["evidence_refs"][-1] == "records://run:one-creator:7"
        and "body" not in workitem_rec)

    chk("成本只留数值", W.numbers_only({"a": 1, "b": "字符串不许出", "c": {"d": 2.5}})
        == {"a": 1, "c": {"d": 2.5}})
    chk("探头失败只留布尔", W.numbers_only({"p": {"__error__": "boom"}})
        == {"p": {"__failed__": True}})
    bs = W.board_state({"running": [], "blocked": [], "ready": [],
                        "last_move_at": 1785224414, "oldest_blocked_at": "bad"})
    chk("board 时间戳兼容 kanban Unix 秒并出境为 ISO",
        bs["last_move_at"] == "2026-07-28T07:40:14Z"
        and bs["oldest_blocked_at"] is None)

    dq = W.decision_queue(dirty)
    chk("blocked 卡进待裁决队列", len(dq) == 1 and dq[0]["kind"] == "blocked")
    chk("队列条目守四字段契约",
        all(k in dq[0] for k in ("summary", "evidence_ref", "action_ref", "guide")))

    # ── 归属裁剪(2026-08-06 修的那个「两层互相甩锅」的洞)────────────────────────
    #
    # 必须是**行为断言**:改造前两处注释各自声称对方在过滤,而两处都没有 —— 只读注释
    # 是看不出来的,只有喂一份混着两个人的快照进去才看得出来。
    def _scoped(principal, allow):
        snap_in = {
            "workitems": [{"id": "a", "created_by_ref": "principal://alice"},
                          {"id": "b", "created_by_ref": "principal://bob"},
                          {"id": "c"}],
            "boards": {"wi_a": {}, "wi_b": {}},
            "pending": [{"board": "wi_a", "request_id": "p1"},
                        {"board": "wi_b", "request_id": "p2"}],
            "decision_queue": [{"board": "wi_a"}, {"board": "wi_b"}],
            "runs": [{"board": "wi_a"}, {"board": "wi_b"}],
            "boards_detail": [{"board": "wi_a"}, {"board": "wi_b"}],
            "board_graphs": [{"board": "wi_a"}, {"board": "wi_b"}],
            "work_pipeline": {"board": "wi_b", "ready": [1]},
            # 声明期的几块:**绝不许被裁**
            # project_intents 也在此列(ADR 0109 的图住 durable git、authority 是
            # project-intent)。它的隔离在 adapters/project_intent.py 里由
            # projects_for_member + _guard 完成 —— 在这里再裁一次就是第二份判据,
            # 正是本函数 docstring 警告的那类不一致。
            "projects": [{"slug": "p"}], "goals": [{"slug": "g"}], "team": {"roster": [1]},
            "project_intents": {"p": {"nodes": [], "edges": []}},
        }
        orig = globals()["_visibility"]
        globals()["_visibility"] = lambda who: (lambda slug: slug in allow)
        try:
            return _scope_to_principal(snap_in, principal)
        finally:
            globals()["_visibility"] = orig

    s = _scoped("alice", {"wi_a"})
    chk("运行期:别人的 WorkItem 不出境", [w["id"] for w in s["workitems"]] == ["a"])
    chk("运行期:看不见的板整块不出(boards/pending/queue/runs/detail/graphs)",
        list(s["boards"]) == ["wi_a"]
        and [x["request_id"] for x in s["pending"]] == ["p1"]
        and [x["board"] for x in s["decision_queue"]] == ["wi_a"]
        and [x["board"] for x in s["runs"]] == ["wi_a"]
        and [x["board"] for x in s["boards_detail"]] == ["wi_a"]
        and [x["board"] for x in s["board_graphs"]] == ["wi_a"])
    chk("看不见的单板摘要整块清空,不留半截计数", s["work_pipeline"]["ready"] == [])
    chk("声明期的一律不裁(projects/goals/team/project_intents)",
        s["projects"] and s["goals"] and s["team"]["roster"]
        and s["project_intents"] == {"p": {"nodes": [], "edges": []}})

    # ── Project Intent 出境纪律(ADR 0109 + 0062)────────────────────────────────
    #
    # `body` 是节点的正文。它进快照就等于每次刷新都广播全部节点全文 ——
    # notebook 契约早已裁掉的同一种失败。这里用**行为断言**盯死,不靠读代码。
    pi = W.project_intent_snapshot({
        "project_ref": "project://demo", "fingerprint": "sha256:x",
        "nodes": [{"ref": "project-intent://demo/I-001", "kind": "intent",
                   "state": "accepted", "title": "标题",
                   "body": "这段正文绝不许出境", "revision": 3,
                   "secret_field": "也不许"}],
        "edges": [{"source": "project-intent://demo/I-001", "relation": "refined_by",
                   "target": "project-intent://demo/I-002", "extra": "不许"}],
        "root_intents": ["project-intent://demo/I-001"], "errors": [],
    })
    chk("intent 节点正文不出境", all("body" not in n for n in pi["nodes"]))
    chk("intent 节点只放行白名单字段",
        set(pi["nodes"][0]) == {"ref", "kind", "state", "title", "revision"})
    chk("intent 边只放行 source/relation/target",
        set(pi["edges"][0]) == {"source", "relation", "target"})

    orig_vis = _visibility
    globals()["_visibility"] = lambda who: None
    try:
        wide = _scope_to_principal({"workitems": [{"id": "a", "created_by_ref": "principal://bob"}]},
                                   "alice")
    finally:
        globals()["_visibility"] = orig_vis
    chk("判不出可见性 → **不裁**(宁可不裁,也不要把人的看板整片变空)",
        [w["id"] for w in wide["workitems"]] == ["a"])
    chk("无 principal(私域本地)→ 不裁",
        _scope_to_principal({"workitems": [{"id": "a"}]}, None)["workitems"])

    # 错误串也要出境:宿主绝对路径是拓扑不是状态,不能随 sources[].error 泄漏
    posix = W.error_text("FileNotFoundError: 记忆根不存在:/home/alice/oc/hermes-home/memories")
    win = W.error_text("FileNotFoundError: notebook 不存在:C:\\Users\\bob\\kexing_work\\one-creator\\notebook")
    chk("错误串抹掉 posix 绝对路径", "/home/alice" not in posix and "hermes-home/memories" in posix)
    chk("错误串抹掉 windows 绝对路径", "bob" not in win and "notebook" in win)
    chk("错误串保留诊断信息", "FileNotFoundError" in posix)

    # ── 请求路径纪律(2026-07-27)——**行为断言,不是读代码** ────────────────────────
    #
    # 两条不变式,都用打桩验:
    #   1. 构建快照**不许探测**(doctor.run_check = docker ps / docker exec / git log)。
    #      那是运维探针的成本,压在页面请求上就是 2026-07-27 fork bomb 的同一片土壤。
    #   2. 构建快照**不许有副作用**(usage 的 sweep 会推进 last-seen 游标 →
    #      面板一开就跟记账 cron 抢增量,账本少记)。
    #
    # 为什么打桩而不是扫代码里有没有那几个字符串:间接调用绕得过文本扫描,绕不过打桩。
    # 而这两条恰恰都是**经好几层间接**才踩到的(snapshot → infra → infra_view → doctor)。
    probed, swept = [], []
    _repo.ensure_usage()
    _D = _repo.infra_doctor()
    import sweep as _S
    _o_check, _o_sweep = _D.run_check, _S.sweep
    _D.run_check = lambda *a, **kw: (probed.append(a), ("ok", "stub"))[1]
    _S.sweep = lambda *a, **kw: (swept.append(a), {})[1]
    try:
        build()
    finally:
        _D.run_check, _S.sweep = _o_check, _o_sweep
    chk(f"构建快照不跑 doctor 探测(实际 {len(probed)} 次)", not probed)
    chk(f"构建快照不推进 usage 游标(实际 {len(swept)} 次)", not swept)

    # 各适配器的契约测试 —— 接进来才会跑。
    # ★ 2026-07-27:此前 `adapters/health.selftest` 调的是一个**已经被删掉的函数**,
    #   因为它从来没有被任何入口调用过,所以坏了也没人知道。
    #   **不会跑的契约测试比没有更差:它给的是假信心。**
    for name, mod in (("health", A_health), ("infra", A_infra), ("usage", A_usage), ("team", A_team)):
        try:
            chk(f"adapters/{name} 契约测试", mod.selftest() is True)
        except Exception as e:                       # noqa: BLE001
            chk(f"adapters/{name} 契约测试({type(e).__name__}: {e})", False)

    print(f"snapshot selftest: {ok} 过 · {len(fail)} 败")
    for f in fail:
        print(f"  ✗ {f}")
    return not fail


# ── CLI(2026-07-28:从已删的 `dumper/dump.py` 并进来)──────────────────────────
#
# `dump.py` 原本是「读真相源 → 写 brain/latest.json → 覆盖式推 bus」的 M1a 入口。
# bus 已于 2026-07-26 完全退出(ADR 0072 §7),推送那半边成了死码;
# 活着的只有 `--selftest` 与 `--dry-run` 两个本机诊断入口,故并进构建器自身。
# 名字也一起纠正:它从来不是 "dump",是**投影**。
#
#   python3 brain-mcp/app/snapshot.py --selftest    # 自检
#   python3 brain-mcp/app/snapshot.py --dry-run     # 打印快照(裸 host 也能跑)
#
# ⚠️ 本模块有了 `__main__` = 「裸跑会建 snapshot」的入口。
#    `infra/governance/doctor.py::SNAPSHOT_ENTRYPOINTS` 必须收录本文件路径,
#    否则 2026-07-27 那条 fork bomb 的防线对新路径失效。
def main(argv=None):
    import argparse
    import json

    ap = argparse.ArgumentParser(description="座舱人面投影(snapshot)—— 本机诊断入口")
    ap.add_argument("--board", default=None)
    ap.add_argument("--since", type=int, default=0, help="事件游标")
    ap.add_argument("--dry-run", action="store_true", help="打印快照 JSON")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)

    if a.selftest:
        return 0 if selftest() else 1

    snap = build(board=a.board, since_event_id=a.since)
    if a.dry_run:
        print(json.dumps(snap, ensure_ascii=False, indent=2))
        dead = [k for k, v in snap["sources"].items() if not v["ok"]]
        if dead:
            print(f"\n· 失联的源({len(dead)}/{len(snap['sources'])}):{', '.join(dead)}",
                  file=sys.stderr)
        return 0

    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
