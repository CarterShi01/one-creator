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
import _repo


ALL_TOOLS = frozenset({"activity_query", "activity_beat", "activity_scan",
                       "activity_dismiss"})


def register(mcp, *, io, persona=None, tools=None):
    """注册 Activity 的四件(ADR 无关:声明层反射)。

    `persona` 与 `io` 的用法与 work/architecture 两处一致。写口经 `citizen_reflect`
    走 `Manager.invoke()`,所以字段校验、不变量与 approval 档位全部由声明层统一执行,
    这里不重复一遍。
    """
    del persona
    import citizen_reflect as reflect
    import activity_runtime

    # `only=` 按面裁剪:公网 panel 只该拿只读的 `activity_query`,机器侧上报
    # 与人的 dismiss 各归各面。用交集而不是 `<=` 整块判断 —— 同 notebook/cron 那条教训:
    # 面只含子集时整块判断会**静默漏注册**。
    selected = ALL_TOOLS & frozenset(tools) if tools is not None else ALL_TOOLS

    # Ports must be bound before the first call, not on first use: a tool that
    # fails once and works afterwards is far harder to diagnose than one that
    # cannot start.
    activity_runtime.configure()
    return set(reflect.register_tools(mcp, _repo.activity_manager(), io=io,
                                      only=sorted(selected)))
