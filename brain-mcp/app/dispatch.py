"""brain-mcp · app/dispatch — 模式 B「控制中心」的 team 写 / 编排面(原 team_api.register_write)。

两件工具,**面已经相同了**(2026-08-11 起):
  · 落卡(team_commit)  —— **任何手可发起**(`PLAN_INTENTS` ⊂ `HAND_SURFACE`)。判据是
    「规划发生在领卡之前/之外,不在执行路径上」,与 ADR 0084 同源、作用于编排面。
    ADR 0009 单写者不破:brain-mcp 仍是唯一写者,变的是**谁能请求**。
  · 议事(team_discuss)—— **ADR 0111 起同步化并进手面**。它从"建议事卡的异步控制动作"
    变成"本次对话内跑完、只返回纪要",判据(「是否在本次对话之外占用注意力」)不再指向它。
    它现在是 `/ask` 视角维的「召集」档,不是独立命令。

打工手失明不破(ADR 0011):失明的第一半(看不见整板)由 `recall_api` 的运行时判定独立守住,
不依赖本面的成员关系。team 只读咨询面(资源中心)已拆到 domains/team/team_read.py(ADR 0041)。
薄包装 L3 适配层(plan_tools / kanban_tools),**不碰 hermes_cli**。
"""
import importlib.util as _ilu
import os as _os

import persona as PERSONA
from mcp.server.fastmcp import Context

# 注:`scope`/`project_scope`/`kanban_tools`/`json` 的导入随议事同步化一并删除(ADR 0111)——
# 它们此前只服务于"落议事卡"那个写动作(board 解析 + 可见性校验 + 卡 body 序列化)。
# 不落卡就没有"往谁的板上写"这件事,那几道闸守的东西不存在了,留着 import 只会让人以为还在守。

_DRIVER = None


def _discuss_driver():
    """惰性载入议事 driver(`offline/dispatch/oc-discuss.py`)。

    ⚠️ 文件名带连字符,`import oc-discuss` 是语法错误 —— 只能走 `importlib` 按路径载。
    惰性是必须的:载入期不该把 driver 的依赖拖进每次 server 启动
    (它 import 期不需要 hermes,但跑起来要 `hermes` bin,裸 host 上装配不该因此失败)。
    """
    global _DRIVER
    if _DRIVER is None:
        path = _os.path.join(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))),
                             "offline", "dispatch", "oc-discuss.py")
        spec = _ilu.spec_from_file_location("oc_discuss_driver", path)
        module = _ilu.module_from_spec(spec)
        spec.loader.exec_module(module)
        _DRIVER = module
    return _DRIVER


def register(mcp, *, io, persona=None, tools=None):
    """按面注册。`team_commit`(ADR 0089)与 `team_discuss`(ADR 0111)现在**都在手面**。

    `tools=` 仍然保留且仍然必须传:两件工具此刻恰好同面,但"恰好同面"不是结构性质 ——
    去掉这个参数等于把"面由调用方按闭集决定"退回成"整组同进同出",
    下一次任一件改面时就会静默把另一件带过去。这正是 ADR 0089 拆开它们时要防的形状。
    """
    allowed = set(tools if tools is not None else (PERSONA.PLAN_INTENTS | PERSONA.TEAM_INTENTS))

    def expose(name):
        return mcp.tool() if name in allowed else (lambda fn: fn)

    @expose("team_commit")
    async def team_commit(subtasks: list[dict], goal: str | None = None,
                          workitem_ref: str | None = None,
                          root_assignee: str | None = None,
                          planner_ref: str | None = None,
                          project: str | None = None, board: str | None = None,
                          ctx: Context | None = None) -> dict:
        """让**这件活的执行图存在** —— 把拆好定稿的计划落成看板卡(大脑是 board 的单写者;ADR 0008/0009)。

        `subtasks=[{title, body?, assignee?, depends_on?(0-based 下标)}]`;assignee 自动校验/改写到真 profile。
        `planner_ref` 声明**你是哪个规划者**(形如 `agent://cc-opus`),写进这件活的溯源字段。

        ★★ **上板必有 WorkItem**(使用分层 W2)。两种用法,按参数自然分流:
          · `workitem_ref=<已有的活>` → 在**那件活**的执行图上落卡(**声明式**:
            没子图就建、有子图就**追加**;终态会明确报错,不静默无操作);
          · 不传 → 用 `goal` **先建一件 WorkItem**(连带 root 卡),再在它下面拆。

        **不再有游离卡** —— 不经 WorkItem 直接落的卡在 `workitem_list` 里查不到,
        业务视图会静默少报正在进行的活。要"不上板直接干"就**别调本工具**
        (判据仍是 `work.md` 的 card-sources §0:上不上板 = 跨不跨边界)。

        **任何手都可以调**(ADR 0089:规划发生在领卡之前/之外,不在执行路径上)。"""
        import plan_work
        return await plan_work.run(io, subtasks, goal=goal, workitem_ref=workitem_ref,
                                   root_assignee=root_assignee, planner_ref=planner_ref,
                                   project=project, board=board, ctx=ctx)

    @expose("team_discuss")
    async def team_discuss(question: str, panel: list[str] | None = None,
                           chair: str = "team-discuss", rounds: int = 4,
                           mode: str = "state_machine",
                           project: str | None = None, board: str | None = None,
                           ctx: Context | None = None) -> dict:
        """召集多个 profile 就一个议题**同步辩一轮**(议事面,ADR 0032 → **0111 改判**)。
        chair 主持 + panel 里的**真 profile** 经 `hermes -p <role> chat` 轮流发言 →
        收敛出【共识 / 分歧 / 建议】纪要,**直接返回**。

        它是 `/ask` 视角维(⑤)的「召集」档,不是一条独立命令。

        ## 同步、不建卡 —— 这是 ADR 0111 的核心

        历史上它是异步的(建 `skills=[discuss]` 议事卡 → dispatcher → bridge → driver)。
        **那个异步不是议事需要的**,是当年借 Hermes worker 生命周期的代价;
        `discuss()` 本身是纯函数,自述「只产出纪要 + transcript,**不写任何 board 结构**」。
        ADR 0110 换掉看板 authority 之后那笔代价没有理由继续付 ——
        **循环一轮没少,少的只是那张卡。**

        因此它也**不再需要 board**:不落卡就没有"往谁的板上写"这件事,
        `SCOPE.check` 与 `P.resolve` 一并去掉(它们守的是落卡那个写动作)。

        ## 谁能调:手面(ADR 0111 §3)

        判据从「借别的 profile 的注意力 = 控制动作」收窄为
        **「是否在本次对话之外占用注意力」**。同步形态下,召集三个角色辩四轮与手自己
        连着想四轮,结构性影响完全相同:不写 board、不占 worker 槽位、
        预算花在人眼前且可中止。故 orchestrator 闸去掉。

        ⚠️ **成本可见但不小**:一次召集 ≈ 开场 + rounds 轮发言 + rounds 次终止判定 + 综合。
        `/ask` 的 ⑤ 明写这一步不是必做的,默认档是"自己换"。
        """
        if not (question or "").strip():
            return {"error": "empty question"}
        panel = [str(p) for p in (panel or ["architect", "security"]) if str(p or "").strip()]
        if not panel:
            return {"error": "empty panel"}
        try:
            out = await io(_discuss_driver().discuss, question.strip(), panel,
                           chair=chair, rounds=rounds, mode=mode)
        except Exception as error:  # noqa: BLE001 — 议事失败不该把整次 /ask 打断
            return {"error": "discuss failed: %s: %s" % (type(error).__name__, str(error)[:200])}
        return {"discussion": "done (sync)", "panel": panel, "chair": chair,
                "rounds_run": out.get("rounds_run"), "stop_reason": out.get("stop_reason"),
                "memo": out.get("memo"), "transcript": out.get("transcript"),
                "note": "纪要只在本次返回里,**不落卡**(/ask 零存储)。要留下走 /learn 或 /do。"}
