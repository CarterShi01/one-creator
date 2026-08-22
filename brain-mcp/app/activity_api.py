"""brain-mcp · activity_api —— 观测面的 MCP 注册点(声明层反射,不持逻辑)。

    activity_query    谁在哪儿、在干什么、哪些目录还不是项目   只读
    activity_beat     一个席位自报在场                        机器侧
    activity_scan     一台机自报会话清单                      机器侧
    activity_dismiss  人记下「这个目录不会变成项目」            座舱

与 `architecture_api` 同款:工具的 description 就是方法 docstring,本模块**不留第二份**。
它只做无歧义加载与一次注册,模型与查询实现都在 `activity/`。

## 三个写口为什么不是 explicit-human-confirmation

它们都不改变系统对「该做什么」的判断:心跳说「我在」,扫描说「我这台机上有这些会话」,
dismiss 是**撤下**一条建议。真正需要人点头的是由候选变成 Project 的那一步 ——
而那一步根本不在本域,它走 project 自己的写口。

把心跳设成要人确认的后果是具体的:Runner 报不了自己 → 在场恒为 unknown →
派卡预过滤永远拿不到可调度节点 → 无人值守执行整条链停摆。
"""
import oc_app_bridge


ALL_TOOLS = frozenset({"activity_query", "activity_beat", "activity_scan",
                       "activity_dismiss"})


def register(mcp, *, io, persona=None, tools=None):
    """注册 Activity 的四件(ADR 无关:声明层反射)。

    `persona` 与 `io` 的用法与 work/architecture 两处一致。写口经 Brain 的
    mutation/audit 边界进入 `oc_app_bridge`；字段校验与领域不变量由 Activity
    use case 统一执行，认证身份与审计仍由 Host 保持。
    """
    del persona
    import activity_runtime
    import mutation_contract as MUTATION

    # `only=` 按面裁剪:公网 panel 只该拿只读的 `activity_query`,机器侧上报
    # 与人的 dismiss 各归各面。用交集而不是 `<=` 整块判断 —— 同 notebook/cron 那条教训:
    # 面只含子集时整块判断会**静默漏注册**。
    selected = ALL_TOOLS & frozenset(tools) if tools is not None else ALL_TOOLS

    # Ports must be bound before the first call, not on first use: a tool that
    # fails once and works afterwards is far harder to diagnose than one that
    # cannot start.
    activity_runtime.configure(query=oc_app_bridge.activity_query,
                               schedulable=oc_app_bridge.activity_schedulable,
                               beat_port=oc_app_bridge.activity_beat)
    async def _write(name, fn, *args, approval_ref=None, approval_choice=None,
                     approval_source=None, **kwargs):
        # The host remains the approval/audit boundary; the migrated use case
        # receives no caller-selected owner or timestamp.
        with MUTATION.optional_approval_context(approval_ref, approval_choice,
                                                approval_source):
            return await MUTATION.execute_async(name, io, fn, *args, **kwargs)

    registered = set()
    if "activity_query" in selected:
        @mcp.tool()
        async def activity_query(view: str | None = None, kind: str | None = None,
                                 machine: str | None = None) -> dict:
            """Query observed activity: presence, panorama, candidates, or project activity."""
            return await io(oc_app_bridge.activity_query, view=view, kind=kind,
                            machine=machine)
        registered.add("activity_query")
    if "activity_beat" in selected:
        @mcp.tool()
        async def activity_beat(node_id: str, kind: str | None = None,
                                driver: str | None = None, executor: str | None = None,
                                hand_ref: str | None = None, machine_ref: str | None = None,
                                projects: list[str] | None = None, project: str | None = None,
                                capacity: int | None = None, active: int | None = None,
                                health: str | None = None, renew_errors: int | None = None,
                                last_error: str | None = None, approval_ref: str | None = None,
                                approval_choice: str | None = None,
                                approval_source: str | None = None) -> dict:
            return await _write("activity_beat", oc_app_bridge.activity_beat, node_id,
                                kind=kind, driver=driver, executor=executor, hand_ref=hand_ref,
                                machine_ref=machine_ref, projects=projects, project=project,
                                capacity=capacity, active=active, health=health,
                                renew_errors=renew_errors, last_error=last_error,
                                approval_ref=approval_ref, approval_choice=approval_choice,
                                approval_source=approval_source)
        registered.add("activity_beat")
    if "activity_scan" in selected:
        @mcp.tool()
        async def activity_scan(machine: str, machine_ref: str | None = None,
                                sightings: list[dict] | None = None,
                                approval_ref: str | None = None,
                                approval_choice: str | None = None,
                                approval_source: str | None = None) -> dict:
            return await _write("activity_scan", oc_app_bridge.activity_scan, machine,
                                machine_ref=machine_ref, sightings=sightings,
                                approval_ref=approval_ref, approval_choice=approval_choice,
                                approval_source=approval_source)
        registered.add("activity_scan")
    if "activity_dismiss" in selected:
        @mcp.tool()
        async def activity_dismiss(machine: str, entries: list[dict],
                                   approval_ref: str | None = None,
                                   approval_choice: str | None = None,
                                   approval_source: str | None = None) -> dict:
            return await _write("activity_dismiss", oc_app_bridge.activity_dismiss,
                                machine, entries, approval_ref=approval_ref,
                                approval_choice=approval_choice,
                                approval_source=approval_source)
        registered.add("activity_dismiss")
    return registered
