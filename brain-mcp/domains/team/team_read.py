"""brain-mcp · domains/team/team_read — 模式 A「资源中心」的 team 只读面(原 team_api.register_read)。

team 本身是一种资源:**只读团队咨询**(team_surface / team_roster / team_resources)= **任何手可读**(ADR 0041)——
读 roster / 资源候选不在执行路径上,不违反失明(ADR 0011 护的是干卡时的收窄,不是禁读团队真相)。
薄包装 L3 适配层(team_tools / routing),**不碰 hermes_cli**(routing 内部才 import 原生)。
写 / 编排面已拆到 app/dispatch.py(cockpit-only 单写者,ADR 0009)。
"""
import routing as ROUTING
import team_tools as TEAM


def register(mcp, *, io, persona=None):
    """只读团队咨询 —— **任何手可读**(ADR 0041):路由契约 / 查团队 / 资源候选。不在执行路径,不违反失明。"""
    @mcp.tool()
    def team_surface(project: str | None = None, scope: str | None = None) -> dict:
        """路由契约只读面(Zone-0,**不跑 LLM**):返回**本项目 roster(角色名+描述)**,供 CC `/team` 用自己的
        Opus 读描述对任务做 dry-run 路由 —— 和 Hermes 落卡**同源**(同一份角色描述;改描述 → 路由随之变)。
        ADR 0033 步①:不再返回原生 `kanban_decompose` 私有 prompt;路由面 = 描述本身(ADR 0016)。
        `project` 给则按项目作用域过滤;`scope` 给则按组织树子树再收窄(roster v2 selector)。
        **只读、任何手可读**(ADR 0041);**裸客户端可直接调,不需 roots。**"""
        if scope and hasattr(TEAM, "scoped_roster"):
            roster = TEAM.scoped_roster(project, scope)
        elif hasattr(TEAM, "project_roster"):
            roster = TEAM.project_roster(project)
        else:
            roster = TEAM._load_roster()
        return ROUTING.routing_surface(roster)

    @mcp.tool()
    def team_roster(role: str | None = None, capability: str | None = None,
                    division: str | None = None, tier: str | None = None,
                    question: str | None = None, manifest: bool = False) -> dict:
        """查团队(只读,**任何手可读**,ADR 0041)。三合一:
        - 默认 / role / capability / division / tier → **roster 查询**(角色×部门;role=精确名→全记录;
          否则按 capability(关键词)/ division / tier 过滤;空=全列)。挑活该归谁。
        - `manifest=True` → **整 team 发现面投影**(ADR 0007):roles + executors(座位)+ tools(invoke:tool)。
        - `question='一句意图'` → **(降级=离线兜底)** 关键词/bigram 候选角色 + 能力缺口提示。只读不落卡。"""
        if manifest:
            return TEAM.team_manifest()
        if question:
            return TEAM.consult(question)
        return TEAM.roster_query(role=role, capability=capability, division=division, tier=tier)

    @mcp.tool()
    def team_resources(project: str | None = None, hand: str = "cc") -> dict:
        """本项目可装的**资源候选**(skill/mcp/plugin,带描述),供 `/team` 咨询面挑装备 —— 经 brain 返回,
        **任何项目手都能查**(不依赖本地 `team/`;这才让"装备咨询"在项目手里成立)。候选 = `capability/core/catalog.yaml`
        按 labels.project/hand scope 过滤(单一真相源,ADR 0036);手侧 Opus 据描述挑最小子集(只读,不 enable;
        真开走 `/team enable`)。cli/toolset 不收(ADR 0038)。**只读、任何手可读**(ADR 0041)。"""
        return TEAM.project_resource_candidates(project, hand)
