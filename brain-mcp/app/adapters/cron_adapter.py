"""brain-mcp · projection/adapters/cron — 定时任务只读适配器(ADR 0083 配套)。

真相源:**hermes-agent 的 `cron.jobs`**(webui 的 `/api/crons` 读的是同一份 ——
`from cron.jobs import list_jobs`)。OC 与 webui 是这份数据的两个平级消费者,互不依赖。

回答的问题是「**系统在我不看的时候自己在干什么**」:哪些 job 在排期、下次何时跑、
上次跑成什么样。这是创始人必须看得见的产能事实,却是 Cockpit 目前完全没有的一块。

★ 本模块【只读】,**永不写** —— 投影层的职责就是投影,写动作不该藏在这里。
`selftest_projection_board.py` 静态守着这条(本文件里出现 create/update/delete/run_job 即红)。

座舱的 cron 读写面在别处:`native/cron/cron_tools.py` + `intent/cockpit/cron_api.py`,
经 `CRON_INTENTS` 闸门、founder 座舱专属。正文(prompt/script)的过滤仍在
`kernel/boundary/egress.py::cron_job` 做(构造式白名单)—— **快照永远只有元数据**,
正文只从按需详情出(同 ADR 0083 的 `kanban_card`)。
"""
import _repo


def _jobs():
    _repo.ensure_brain_mcp()
    # 经反腐层(ADR 0033)取,不直 import cron —— 全 OC 只有 hermes_native 认识 Hermes 的包。
    import hermes_native
    return hermes_native.cron_jobs()


def jobs(include_disabled=True):
    """全部 cron job 原样返回(裁剪归 egress)。

    **默认带上 disabled 的**:一个被关掉的 job 恰恰是最需要被看见的 —— 「我以为它还在跑」
    是最贵的那类误解。UI 上把它标成 disabled,而不是让它从列表里消失。

    cron 不可达 → **抛**(由 `probe()` 兜成 `sources.cron.ok=false`)。刻意不返回 `[]`:
    空列表 = "查过了,一个 job 都没有",与"查不了"是两回事。
    """
    J = _jobs()
    got = J.list_jobs(include_disabled=include_disabled)
    # list_jobs 可能给 dataclass/对象;统一成 dict 再交给 egress(它只认 .get())。
    out = []
    for job in (got or []):
        if isinstance(job, dict):
            out.append(job)
        elif hasattr(job, "__dict__"):
            out.append(dict(vars(job)))
        else:
            # 认不出的形状**跳过**,不塞占位 —— 半个 job 比没有 job 更误导人。
            continue
    return out
