"""brain-mcp · native/cron/cron_runner — 「立即运行」的执行与在跑登记。

本模块单独存在,是为了把两件"脏"事关进一个盒子里,让 `cron_tools.py` 保持纯粹:

1. **它有进程内状态**(在跑登记表)。`cron_tools` 是纯函数,加一张全局表会毁掉这个性质。
2. **它会触发模型调用** —— 这是 brain-mcp 里第一个这样做的 native 模块,
   直接破了 `native/kanban/kanban_tools.py` 记的 Zone-0 成本纪律
   (「native 层只做数据操作,永不调模型」,ADR 0002)。

   为什么这次破例是对的:创始人按下「立即运行」,**模型调用就是他要的那个动作本身**,
   不是某个数据操作的隐藏副作用 —— 成本纪律防的是后者。破例被关在这一个文件里,
   于是那条纪律对 `cron_tools.py` 仍然逐字为真。

## 两个必须诚实报告的边界

**① 不投递。** 走 `cron.scheduler.run_job` 存输出、回写 last_run,但**不投递**到
飞书/Telegram 等渠道 —— 投递逻辑在上游的私有符号(`_deliver_result` / `SILENT_MARKER`)里,
按 ADR 0033 不耦合。定时触发的 run 照旧投递,只有座舱手动触发的不投。

**② 在跑登记只认本进程。** Hermes scheduler 或 webui 起的 run,这张表**看不见**。
所以对外的字段叫 `running_here` 而不是 `running`,且**永不把"没在跑"当权威** ——
把本进程的无知呈现成"它没在跑",正是这套代码到处在防的那类"确信的错"。
"""
import threading
import time

import _repo
from cron_errors import CronAlreadyRunning, CronNotFound
import cron_tools

# job_id → 起跑时刻(epoch 秒)。**进程内**,见模块 docstring ②。
_RUNNING = {}
_LOCK = threading.Lock()
_HERMES = None


def register_hermes(fn):
    global _HERMES
    _HERMES = fn


def _hermes():
    _repo.ensure_brain_mcp()
    if _HERMES is None:
        raise RuntimeError("hermes provider 未注入 —— 检查 app/wiring.py")
    return _HERMES()


def _mark_running(job_id):
    with _LOCK:
        _RUNNING[job_id] = time.time()


def _mark_done(job_id):
    with _LOCK:
        _RUNNING.pop(job_id, None)


def is_running(job_id):
    """→ `(在跑?, 已跑秒数)`。只反映本进程。"""
    with _LOCK:
        started = _RUNNING.get(job_id)
    return (True, time.time() - started) if started is not None else (False, 0.0)


def running():
    """本进程所有在跑 job → `{job_id: 已跑秒数}`。"""
    now = time.time()
    with _LOCK:
        return {job_id: round(now - started, 1) for job_id, started in _RUNNING.items()}


def _execute(job):
    """在**后台线程**里跑一次 job,并把结果落回 Hermes 的 cron store。

    落盘顺序对齐 webui `_run_cron_tracked` —— 少任何一步,都会得到一次
    "跑过了但看不出跑过"的运行(输出不落地 / `last_run_at` 不动)。
    """
    job_id = job.get("id", "")
    jobs = _hermes().cron_jobs()
    try:
        success, output, final_response, error = _hermes().cron_scheduler().run_job(job)
        try:
            jobs.save_job_output(job_id, output)
        except Exception:  # noqa: BLE001 -- 存不下输出不该让 last_run 也丢掉
            pass
        # 与定时路径同判:跑完了却没有回复,不算健康。否则一个静默失败的 job
        # 会一直显示 ok,而"我以为它在正常跑"是最贵的那类误解。
        if success and not final_response:
            success = False
            error = "Agent completed but produced empty response (model error, timeout, or misconfiguration)"
        jobs.mark_job_run(job_id, success, error)
    except Exception as caught:  # noqa: BLE001 -- 线程里任何异常都必须变成一次"失败的运行"
        try:
            jobs.mark_job_run(job_id, False, str(caught))
        except Exception:  # noqa: BLE001
            pass
    finally:
        _mark_done(job_id)


def run_now(job_id):
    """触发一次运行,**立即返回**(fire-and-forget),用 `status()` 轮询。

    ★ 调用方**绝不能**把本函数的执行体塞进 `server.py::_io`:那是 `asyncio.to_thread`
    的共享线程池,而一次 cron run 是分钟到小时级的模型调用。占住一个池 worker 那么久,
    会 head-of-line 堵死整个 MCP server 上不相干的调用 —— 正是 `_io` 的注释要防的事。
    所以这里起自己的 daemon thread。
    """
    value = cron_tools.check_job_id(job_id)
    job = cron_tools._as_dict(_hermes().cron_jobs().get_job(value))
    if job is None:
        raise CronNotFound("cron job not found")

    # 查 + 登记必须在同一把锁里,否则两次并发的「立即运行」会双双看到"没在跑"。
    with _LOCK:
        started = _RUNNING.get(value)
        if started is not None:
            raise CronAlreadyRunning("cron job is already running in this process")
        _RUNNING[value] = time.time()

    try:
        threading.Thread(target=_execute, args=(job,), daemon=True).start()
    except Exception:
        _mark_done(value)   # 线程都没起来,别留下一个永远"在跑"的幽灵条目
        raise
    return {"ok": True, "job_id": value, "status": "running"}


def status(job_id=None):
    """在跑状态。给了 job_id 就只查它;否则给本进程全表。"""
    if job_id is None:
        return {"running_here": running()}
    value = cron_tools.check_job_id(job_id)
    active, elapsed = is_running(value)
    return {"job_id": value, "running_here": active, "elapsed": round(elapsed, 1)}
