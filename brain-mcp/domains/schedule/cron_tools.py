"""brain-mcp · native/cron/cron_tools — 定时任务读写面(纯函数,无 MCP 框架)。

真相源:**hermes-agent 的 `cron.jobs`**(webui 的 `/api/crons` 读写的是同一份)。
OC 与 webui 是两个**平级消费者**,互不依赖 —— 座舱不经 webui,直接经反腐层
(`hermes_native`,ADR 0033)进程内调用同一个模块。

## 与 `app/adapters/cron_adapter.py` 的分工(别弄混)

| | `app/adapters/cron_adapter.py` | 本模块 |
|---|---|---|
| 方向 | 只读 | 读 + 写 |
| 出口 | 进快照(常驻、给所有 cockpit 消费者) | 按需(点开某个 job 才调) |
| 正文 | **永不出**(egress 只出 `has_prompt`) | **出**(改 job 得先能看见 job) |
| 闸门 | 无(快照本就是投影) | `CRON_INTENTS`,founder 座舱专属 |

正文只在**按需**路径上出,不进快照 —— 与 ADR 0083 的 `kanban_card`
(「卡正文的唯一出口」)同一条纪律。快照恒 metadata-only(ADR 0062)。

## 成本纪律(ADR 0002)

本模块全部是 **Zone 0 数据操作**:读写 `jobs.json`、读 `cron/output/*.md`,**从不调模型**。
唯一会触发模型的是 `cron_runner.py`(「立即运行」),它刻意单独成文件,好让这条规矩
在本模块里保持为真。
"""
import os
import re

import _repo
import storage_port
from ports import PortSet
from cron_errors import CronInvalid, CronNotFound
_PORTS = PortSet()


def register_cron_jobs(fn):
    _PORTS.configure(cron_jobs=fn)

# 与 webui 逐字一致(`api/routes.py::_handle_cron_history`)。job_id 是 12 位 hex,
# 但按上游可能变的假设放宽到这个形状 —— **重点不是宽窄,是它挡住了 `..`**。
_JOB_ID = re.compile(r"^[A-Za-z0-9_-][A-Za-z0-9_.-]{0,63}$")
# 运行输出文件名:`<timestamp>.md`。同样只信白名单,不做黑名单。
_FILENAME = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}\.md$")


def _jobs():
    _repo.ensure_brain_mcp()
    return _PORTS.require("cron_jobs", "cron jobs provider 未注入 —— 检查 app/wiring.py")()


def check_job_id(job_id):
    """job_id 守卫。**fail-closed**:形状不对就抛,绝不"尽力而为"地继续。

    没有这道闸,`job_id="../<别的目录>"` 能让调用方枚举 `OUTPUT_DIR` 隔壁目录的文件名。
    regex 允许 `.` 开头之外的一切,所以 `.` / `..` 还得显式排除。
    """
    value = str(job_id or "").strip()
    if not value or value in (".", "..") or not _JOB_ID.match(value):
        raise CronInvalid("invalid job_id")
    return value


def output_dir():
    """运行输出根目录。

    ★ 从 `cron.jobs.OUTPUT_DIR` 取,**不自己拼** `$HERMES_HOME/cron/output` ——
    自算等于造第二份"输出在哪"的真相,上游哪天改了 profile 钉法就会静默分叉
    (webui 读到新目录、座舱还在读旧的,而两边都不报错)。
    只有上游根本没有这个属性时才回退,且回退是**显式**的。
    """
    cron_jobs = _PORTS.get("cron_jobs")
    root = getattr(cron_jobs(), "OUTPUT_DIR", None) if cron_jobs is not None else None
    if root:
        return os.path.abspath(str(root))
    if storage_port.configured():
        return os.path.join(storage_port.provider_home("hermes"), "cron", "output")
    raise RuntimeError("cron provider did not expose OUTPUT_DIR and Storage is not configured")


def _run_path(job_id, filename):
    """`(job_id, filename)` → 绝对路径。双重 fail-closed:形状白名单 + 真实路径包含检查。

    两道都要:regex 挡掉大部分,`realpath` 之后的包含检查挡掉符号链接那一类
    ——「校验的字符串」和「实际打开的路径」不是同一个东西,这是经典的 TOCTOU 形状。
    """
    job = check_job_id(job_id)
    name = str(filename or "").strip()
    if not name or not _FILENAME.match(name):
        raise CronInvalid("invalid filename")
    root = os.path.realpath(output_dir())
    path = os.path.realpath(os.path.join(root, job, name))
    if path != root and not path.startswith(root + os.sep):
        raise CronInvalid("invalid filename")
    return path


# ── 运行输出解析(移植自 webui `api/routes.py`,行为逐条对齐)─────────────────────
# 移植而不是调用:那两个函数是 webui 的模块私有(`_` 开头),按 ADR 0033 不耦合上游私有面。
# 它们是纯 `str → dict/str`,移植成本低、可离线测,值得这份重复。

def usage_metadata(text):
    """从 cron 输出 .md 的 front-matter 解析 token/成本元数据。

    对齐 webui `_cron_output_usage_metadata`。字段全部可选 —— **解析不出就不出这个键**,
    绝不填 0:成本显示成 `$0.00` 与「这次没记成本」是两回事。
    """
    head = str(text or "").split("## Response", 1)[0].split("# Response", 1)[0]
    usage = {}

    def _intish(value):
        cleaned = re.sub(r"[^0-9]", "", value or "")
        return int(cleaned) if cleaned else None

    def _floatish(value):
        match = re.search(r"[-+]?\d+(?:\.\d+)?", (value or "").replace(",", ""))
        return float(match.group(0)) if match else None

    for raw_line in head.splitlines():
        line = raw_line.strip()
        model = re.match(r"\*\*(?:Model|Model Used):\*\*\s*(.+)$", line, re.I)
        if model:
            usage["model"] = model.group(1).strip()
            continue
        provider = re.match(r"\*\*Provider:\*\*\s*(.+)$", line, re.I)
        if provider:
            usage["provider"] = provider.group(1).strip()
            continue
        cost = re.match(r"\*\*(?:Estimated cost|Cost):\*\*\s*(.+)$", line, re.I)
        if cost:
            value = _floatish(cost.group(1))
            if value is not None:
                usage["estimated_cost_usd"] = value
            continue
        duration = re.match(r"\*\*(?:Duration|Elapsed):\*\*\s*(.+)$", line, re.I)
        if duration:
            value = _floatish(duration.group(1))
            if value is not None:
                usage["duration_seconds"] = value
            continue
        tokens = re.match(r"\*\*Tokens:\*\*\s*(.+)$", line, re.I)
        if tokens:
            value = tokens.group(1)
            got_in = re.search(r"([0-9][0-9,]*)\s*(?:input|in)\b", value, re.I)
            got_out = re.search(r"([0-9][0-9,]*)\s*(?:output|out)\b", value, re.I)
            got_total = re.search(r"([0-9][0-9,]*)\s*(?:total\s*)?tokens?\b", value, re.I)
            if got_in:
                usage["input_tokens"] = _intish(got_in.group(1))
            if got_out:
                usage["output_tokens"] = _intish(got_out.group(1))
            if got_total and "total_tokens" not in usage:
                usage["total_tokens"] = _intish(got_total.group(1))

    if "total_tokens" not in usage:
        total = sum(int(usage.get(k) or 0) for k in ("input_tokens", "output_tokens"))
        if total:
            usage["total_tokens"] = total
    return usage


def snippet(text, limit=600):
    """取 `## Response` 之后的正文做预览。对齐 webui `_cron_output_snippet`。"""
    lines = str(text or "").split("\n")
    index = -1
    for i, line in enumerate(lines):
        if line.startswith("## Response") or line.startswith("# Response"):
            index = i
            break
    body = ("\n".join(lines[index + 1:]) if index >= 0 else "\n".join(lines)).strip()
    return body[:limit] or "(empty)"


# ── 读 ────────────────────────────────────────────────────────────────────────

def _as_dict(job):
    if isinstance(job, dict):
        return job
    return dict(vars(job)) if hasattr(job, "__dict__") else None


def detail(job_id):
    """一个 job 的**按需**详情,含正文(prompt / script)。

    ★ 这是 cron 正文的唯一出口。构造式白名单 —— 不 pick 就不存在:
      · `workdir` 不出:私域宿主的绝对路径,是拓扑不是状态(同 `egress.error_text` 的判据);
      · `toast_notifications` 不出:webui 的 UI 偏好,与座舱无关。
    """
    value = check_job_id(job_id)
    raw = _as_dict(_jobs().get_job(value))
    if raw is None:
        raise CronNotFound("cron job not found")
    return shape_detail(raw)


def shape_detail(raw):
    """`dict → 详情投影`。单独成函数,好让 selftest 不装 hermes 也能喂脏 dict 验白名单。"""
    j = raw or {}
    enabled = bool(j.get("enabled", True))
    skills = [str(s)[:64] for s in (j.get("skills") or []) if str(s or "").strip()][:32]
    return {
        "id": str(j.get("id") or "")[:64],
        "name": str(j.get("name") or "")[:160],
        "schedule": str(j.get("schedule") or "")[:120],
        "schedule_display": str(j.get("schedule_display") or "")[:160] or None,
        "enabled": enabled,
        "state": str(j.get("state") or "")[:40] or None,
        "next_run_at": j.get("next_run_at") or None,
        "last_run_at": j.get("last_run_at") or None,
        "last_status": str(j.get("last_status") or "")[:40] or None,
        "last_error": str(j.get("last_error") or "")[:2000] or None,
        "profile": str(j.get("profile") or "")[:64] or None,
        "model": str(j.get("model") or "")[:64] or None,
        "provider": str(j.get("provider") or "")[:64] or None,
        "deliver": str(j.get("deliver") or "")[:64] or None,
        "skills": skills,
        "no_agent": bool(j.get("no_agent")),
        # ★ 正文。只在本按需路径上出,**永不进快照**。
        "prompt": str(j.get("prompt") or "") or None,
        "script": str(j.get("script") or "") or None,
    }


def runs(job_id, offset=0, limit=50):
    """一个 job 的运行历史(文件清单 + usage,**不含正文**)。

    正文另走 `run_output()` —— 列表页一次要渲染几十条,把每条正文都带上等于
    把一整个目录的 agent 输出塞进一次响应。
    """
    value = check_job_id(job_id)
    try:
        offset = max(0, int(offset))
        limit = max(1, min(500, int(limit)))
    except (TypeError, ValueError):
        raise CronInvalid("offset and limit must be integers")

    folder = os.path.join(output_dir(), value)
    if not os.path.isdir(folder):
        # 目录不存在 = 这个 job 还没跑过 —— 是**权威的空**,不是查不到。
        return {"job_id": value, "runs": [], "total": 0, "offset": offset}

    names = [n for n in os.listdir(folder) if n.endswith(".md")]
    entries = []
    for name in names:
        path = os.path.join(folder, name)
        try:
            entries.append((os.stat(path).st_mtime, name, path))
        except OSError:
            continue  # 列目录与 stat 之间被删掉了,跳过而不是炸掉整页
    entries.sort(key=lambda item: item[0], reverse=True)

    page = []
    for mtime, name, path in entries[offset:offset + limit]:
        try:
            size = os.path.getsize(path)
            with open(path, encoding="utf-8", errors="replace") as handle:
                usage = usage_metadata(handle.read())
        except OSError:
            continue
        page.append({"filename": name, "size": size, "modified": mtime, "usage": usage})
    return {"job_id": value, "runs": page, "total": len(entries), "offset": offset}


def run_output(job_id, filename):
    """单次运行的输出正文 + 预览 + usage。"""
    path = _run_path(job_id, filename)
    if not os.path.isfile(path):
        raise CronNotFound("run not found")
    with open(path, encoding="utf-8", errors="replace") as handle:
        content = handle.read()
    return {
        "job_id": str(job_id),
        "filename": str(filename),
        "content": content,
        "snippet": snippet(content),
        "usage": usage_metadata(content),
    }


# ── 写 ────────────────────────────────────────────────────────────────────────

def create(prompt, schedule, name=None, deliver=None, skills=None, model=None, provider=None):
    """新建 job。参数集与 webui `_handle_cron_create` 对齐(上游 `create_job` 只收这七个)。

    ⚠️ `prompt` 是自由文本,且会**定时、无人在环地**成为 agent 指令。
    这条路径因此只对 founder 座舱开放(`CRON_INTENTS` ⊂ `COCKPIT_ONLY`),
    **永不进 `PANEL_SURFACE`** —— 让 LLM 能创建定时 prompt,是把注入面变成自复制的。
    """
    if not str(prompt or "").strip():
        raise CronInvalid("prompt is required")
    if not str(schedule or "").strip():
        raise CronInvalid("schedule is required")
    job = _jobs().create_job(
        prompt=prompt,
        schedule=schedule,
        name=name or None,
        deliver=deliver or "local",
        skills=list(skills or []),
        model=model or None,
        provider=provider or None,
    )
    return shape_detail(_as_dict(job) or {})


# 可改字段闭集。**不是**"把 body 原样转发":上游 `update_job` 会收下任何键,
# 而座舱不该有能力改 `id` / `last_run_at` / `repeat.completed` 这类由调度器拥有的字段。
UPDATABLE = frozenset({
    "name", "prompt", "schedule", "deliver", "skills",
    "model", "provider", "enabled", "script", "workdir",
})


def update(job_id, updates):
    """改 job。归一化对齐 webui `_handle_cron_update`:

    · `model` / `provider` 传空串 → `None`(**这是"清除覆盖"的唯一表达**);
    · 其余键传 `None` → 直接丢掉,语义是"这个字段别动",不是"清空它"。
      区分这两者很要紧:前端表单没填的字段和显式清空的字段,不能落到同一个行为上。
    """
    value = check_job_id(job_id)
    payload = {}
    for key, raw in (updates or {}).items():
        if key not in UPDATABLE:
            continue
        if key in ("model", "provider"):
            payload[key] = raw if raw else None
        elif raw is not None:
            payload[key] = raw
    if not payload:
        raise CronInvalid("no updatable fields provided")
    job = _jobs().update_job(value, payload)
    if not job:
        raise CronNotFound("cron job not found")
    return shape_detail(_as_dict(job) or {})


def delete(job_id):
    value = check_job_id(job_id)
    if not _jobs().remove_job(value):
        raise CronNotFound("cron job not found")
    return {"ok": True, "job_id": value}


def pause(job_id, reason=None):
    value = check_job_id(job_id)
    job = _jobs().pause_job(value, reason=reason)
    if not job:
        raise CronNotFound("cron job not found")
    return shape_detail(_as_dict(job) or {})


def resume(job_id):
    value = check_job_id(job_id)
    job = _jobs().resume_job(value)
    if not job:
        raise CronNotFound("cron job not found")
    return shape_detail(_as_dict(job) or {})
