"""brain-mcp · notebook_api — 笔记面(写入 + Bot 侧只读补登记,L2 意图层)。

设计:`docs/design/action-plane.md` §4.1 / §4.4 / §8.2。

## 为什么写面单独一个模块,而不是并进 recall_api

`recall_api` 是 **RECALL 横切只读**,按总原则"只读 recall 可直调"。写是另一回事:
它要人工门、要 provenance、要落点隔离。混进只读模块会让"这个模块无副作用"这条
可以一眼确认的性质失效。

## 为什么还要在这里补一个 recall_notebook

Panel Bot 面(`PANEL_SURFACE`)只要**笔记这一样**,不吃整组 RECALL(记忆/看板不该给它)。
而 `server.py` 对 recall_api 的装配条件是 `RECALL_INTENTS <= surface`(整组),
Bot 面不满足 → 笔记读面会整个缺席。故这里按 `tools=` 逐个登记;
座舱面已由 recall_api 登记过 recall_notebook,server.py 会把它从这组里剔掉,不会重名。

## 这条写路的三条安全约束(实现在 notebook_tools.capture)

① **文件名由私域生成,绝不接受调用方输入** —— 公网 capture 请求里根本没有 path/slug 字段。
   这一条直接消灭 `../../` 那一类穿越(intent 那边真踩过:slug 一路流到 os.path.join 且不 sanitize,
   而那类文件正是要被注入进大脑提示词的东西)。
② **append-only:只新建、永不覆写。** 笔记是人的资产,自动化没有覆盖它的权力。
③ **落 `inbox/`,不在任何 agent 的自动读取面里** —— 只由 approvals=manual 的 notebook-manager
   归档 → prompt injection 的回路在这里物理断开。松了这条,今天随口吐槽的一句话,
   下周会变成某只手的行动依据。
"""
import notebook_tools as NB


def register(mcp, *, io, persona=None, tools=None):
    """tools=None → 全登记;传闭集则只登记其中的工具(server.py 按 surface 交集给)。"""
    want = (lambda name: True) if tools is None else (lambda name: name in tools)

    if want("notebook_capture"):
        @mcp.tool()
        async def notebook_capture(note_kind: str = "fleeting", body: str = "",
                                   title: str | None = None, source_ref: str | None = None,
                                   author: str | None = None, inbox_scope: str = "",
                                   origin: str = "cockpit",
                                   context_view: str | None = None,
                                   context_selection: str | None = None) -> dict:
            """把一条杂思/结论/idea 追加进个人笔记收件箱(只新建文件,从不修改既有笔记)。

            note_kind:
              · fleeting —— 杂思。零摩擦捕捉,不要求出处;后续由 notebook-manager 提炼。
              · deposit  —— 上浮结论。**必须**带 source_ref(receipt:// / kanban:// / workitem://),
                            没有出处的"结论"三周后就是又一条无源杂思。
              · idea     —— idea 论证判为"不做"时的存档,留下当时的判断理由。

            落点固定 `inbox/`(partner 再降一层 `inbox/partner/<id>/`),文件名由服务端按时间戳生成
            —— **不接受任何路径输入**。返回 relpath 供调用方生成 `notebook://` 引用。
            """
            return await io(NB.capture, note_kind=note_kind, body=body, title=title,
                            source_ref=source_ref, author=author, inbox_scope=inbox_scope,
                            origin=origin, context_view=context_view,
                            context_selection=context_selection)

    if want("recall_notebook"):
        @mcp.tool()
        async def recall_notebook(query: str | None = None, path: str | None = None) -> dict:
            """RECALL OC 知识 notebook(plain-md 知识库,只读)。`query` 给 → 搜跨项目沉淀的知识/教训;
            `path` 给 → 读某一篇(从 query 命中的相对路径)。两者都不给 → 提示先 query。"""
            if path:
                return await io(NB.read, path)
            if query:
                return await io(NB.search, query)
            return {"error": "missing-arg", "hint": "传 query=… 搜,或 path=… 读某篇。"}
