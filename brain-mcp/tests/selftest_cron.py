#!/usr/bin/env python3
"""selftest_cron -- pure-function gate for the scheduled-job surface
(vendor-free, runs even on a bare CI host).

Covers the part that **can be guarded without Hermes even being
present**, which is also the part most prone to real bugs:

  1. Path traversal: allowlist gates for `job_id` / `filename` (used to
     build paths when reading run output).
  2. Constructive allowlist: the detail projection **only emits fields
     that were explicitly picked** -- `workdir` (a private-domain
     absolute path) and `toast_notifications` (a webui UI preference)
     can't leak out unless they're picked.
  3. usage parsing: a pure `str -> dict` transform, ported from the
     webui, whose behavior must stay aligned.
  4. Editable-field closed set: the cockpit must never be able to
     modify fields owned by the scheduler itself (`id`, `last_run_at`,
     etc.).
  5. Surface ownership: cron's **write surface** never reaches the Bot
     surface (only the four read-only pieces are allowed through) --
     see the reasoning in `kernel/boundary/persona.py`.

The path that actually runs a job (`cron_runner`) is **not tested
here**: that would really invoke a model, really spend money, and could
leak something into the founder's own delivery channels. That path is
instead covered by `selftest_hermes_contract`'s symbolic contract.

Run:  python3 brain-mcp/tests/selftest_cron.py
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
BRAIN = os.path.dirname(HERE)
sys.path.insert(0, BRAIN)
import _paths  # noqa: F401,E402

import cron_tools  # noqa: E402
import persona as P  # noqa: E402
from cron_errors import CronInvalid  # noqa: E402


# Provider output location is injected explicitly in this vendor-free isolated test.
class _CronJobs:
    OUTPUT_DIR = tempfile.mkdtemp(prefix="oc-cron-output-")


cron_tools.register_cron_jobs(lambda: _CronJobs)

results = []


def module_file(name):
    for dirpath, dirnames, filenames in os.walk(BRAIN):
        dirnames[:] = [d for d in dirnames if d != "__pycache__"]
        filename = name + ".py"
        if filename in filenames:
            return os.path.join(dirpath, filename)
    raise FileNotFoundError(name + ".py")


def check(name, cond, detail=""):
    results.append(bool(cond))
    print(("✅" if cond else "❌") + f" {name}" + (f"  — {detail}" if detail else ""))


def rejects(fn, *args):
    try:
        fn(*args)
    except CronInvalid:
        return True
    except Exception:
        return False
    return False


# -- 1. job_id gate --
BAD_IDS = ["", "  ", ".", "..", "../other", "..\\other", "a/b", "a\\b",
           "/abs", "%2e%2e", "x" * 65, None]
check("job_id 拒绝穿越/空/超长", all(rejects(cron_tools.check_job_id, v) for v in BAD_IDS),
      str([v for v in BAD_IDS if not rejects(cron_tools.check_job_id, v)]))
check("job_id 接受正常 12 位 hex 与常见形状",
      all(cron_tools.check_job_id(v) == v for v in
          ["a1b2c3d4e5f6", "daily-digest", "job_1.v2", "A-9"]))

# -- 2. run filename gate --
BAD_NAMES = ["", "x.txt", "../a.md", "a/b.md", ".md", "sub/../../x.md", "x" * 130 + ".md", None]
check("filename 拒绝非 .md / 穿越 / 空",
      all(rejects(cron_tools._run_path, "job1", n) for n in BAD_NAMES),
      str([n for n in BAD_NAMES if not rejects(cron_tools._run_path, "job1", n)]))
# a well-formed name should never raise (the file not existing is a separate concern; this only tests the gate itself)
try:
    path = cron_tools._run_path("job1", "2026-08-02_09-00-00.md")
    shaped = path.endswith(os.path.join("job1", "2026-08-02_09-00-00.md"))
except Exception as caught:  # noqa: BLE001
    shaped = False
    path = f"raised {caught!r}"
check("filename 接受正常 <timestamp>.md 且落在 job 目录下", shaped, str(path))

# -- 3. constructive allowlist: the detail projection --
DIRTY = {
    "id": "j1", "name": "n", "schedule": "0 9 * * *", "enabled": True,
    "prompt": "body text", "script": "/opt/x.sh",
    # v all of these must never leave the boundary
    "workdir": "/home/founder/private/secret-project",
    "toast_notifications": False,
    "repeat": {"times": None, "completed": 3},
    "internal_token": "sk-should-never-leave",
}
shape = cron_tools.shape_detail(DIRTY)
LEAK = ("workdir", "toast_notifications", "internal_token", "repeat")
check("详情投影是构造式白名单:未 pick 的字段一个都不出",
      not [k for k in LEAK if k in shape], str([k for k in LEAK if k in shape]))
check("详情投影**出**正文(prompt/script)—— 这是正文的唯一出口",
      shape.get("prompt") == "body text" and shape.get("script") == "/opt/x.sh")
check("详情投影字段集恰好等于声明的那些",
      set(shape) == {"id", "name", "schedule", "schedule_display", "enabled", "state",
                     "next_run_at", "last_run_at", "last_status", "last_error", "profile",
                     "model", "provider", "deliver", "skills", "no_agent", "prompt", "script"},
      str(sorted(shape)))
check("空 dict 不炸,且正文为 None(不是空串)",
      cron_tools.shape_detail({})["prompt"] is None)

# -- 4. editable-field closed set --
FROZEN = ("id", "last_run_at", "last_status", "next_run_at", "state", "repeat")
check("UPDATABLE 不含调度器拥有的字段",
      not [k for k in FROZEN if k in cron_tools.UPDATABLE],
      str([k for k in FROZEN if k in cron_tools.UPDATABLE]))
check("UPDATABLE 含表单实际要改的字段",
      {"name", "prompt", "schedule", "deliver", "model", "provider", "enabled"} <= cron_tools.UPDATABLE)

# -- 5. usage parsing (ported from webui, behavior kept aligned) --
SAMPLE = """**Model:** claude-opus-4
**Provider:** anthropic
**Estimated cost:** $0.0123
**Duration:** 12.5s
**Tokens:** 12,000 input / 3,400 output

## Response
真正的正文在这里。
第二行。
"""
u = cron_tools.usage_metadata(SAMPLE)
check("usage:model/provider 解析", u.get("model") == "claude-opus-4" and u.get("provider") == "anthropic", str(u))
check("usage:成本/时长解析", u.get("estimated_cost_usd") == 0.0123 and u.get("duration_seconds") == 12.5, str(u))
check("usage:token 含千分位逗号仍解析,total 由 in+out 推出",
      u.get("input_tokens") == 12000 and u.get("output_tokens") == 3400 and u.get("total_tokens") == 15400, str(u))
check("usage:解析不出就**不出这个键**(不填 0 冒充已知)",
      cron_tools.usage_metadata("没有任何 front-matter") == {})
check("usage:只读 ## Response 之前的部分(正文里的假 front-matter 不算)",
      "model" not in cron_tools.usage_metadata("## Response\n**Model:** fake-model"))

check("snippet:取 ## Response 之后的正文", cron_tools.snippet(SAMPLE).startswith("真正的正文在这里"))
check("snippet:空正文 → (empty),不是空串", cron_tools.snippet("## Response\n   \n") == "(empty)")
check("snippet:无 Response 标记则返回全文(有截断)", cron_tools.snippet("裸文本", 100) == "裸文本")
check("snippet:按 limit 截断", len(cron_tools.snippet("## Response\n" + "x" * 900)) == 600)

# -- 6. surface ownership --
# Read and write are pinned separately: the write surface must never
# reach the Bot surface (letting an LLM author a scheduled prompt would
# turn the prompt-injection surface into something self-replicating);
# only the four read-only pieces are allowed through -- the snapshot
# only exposes a `has_prompt` boolean, since otherwise the system
# couldn't even answer "what scheduled jobs are currently running,"
# and invisible automation is more dangerous than visible automation.
# The precedent for reading body content on demand is `kanban_card`.
# Split into two separate assertions so a future `| CRON_INTENTS`
# grouping change can't accidentally pull the write surface in with
# it.
check("cron 写面不进 Bot 面(LLM 不得创建/改/触发定时 prompt)",
      set(P.CRON_WRITE).isdisjoint(P.PANEL_SURFACE),
      str(sorted(set(P.CRON_WRITE) & set(P.PANEL_SURFACE))))
check("cron 只读四件在 Bot 面(公网要答得出「系统在我不看时干什么」)",
      set(P.CRON_READ) <= set(P.PANEL_SURFACE),
      str(sorted(set(P.CRON_READ) - set(P.PANEL_SURFACE))))
check("cron 一个工具都不进手面(ADR 0011 失明)",
      set(P.CRON_INTENTS).isdisjoint(P.HAND_SURFACE))
check("cron 全在座舱面", set(P.CRON_INTENTS) <= set(P.COCKPIT_SURFACE))

# -- 7. anti-corruption layer discipline --
src = open(module_file("cron_tools"), encoding="utf-8").read()
check("cron_tools.py 不直 import cron(全经 hermes_native)",
      "from cron import" not in src and "import cron." not in src)
runner_src = open(module_file("cron_runner"), encoding="utf-8").read()
check("cron_runner.py 不直 import cron(全经 hermes_native)",
      "from cron import" not in runner_src and "import cron." not in runner_src)

# -- 8. ownership gate --
#
# cron's source of truth is hermes-agent's `jobs.json` (a peer consumer
# also reads it from webui), so ownership data **cannot** be stuffed
# into that structure -- an upstream update could wipe it out at any
# time, and losing ownership silently would show up as "all my
# scheduled jobs disappeared" with no error pointing at the root cause.
# So ownership lives in OC's own side table instead.
import tempfile  # noqa: E402
import shutil  # noqa: E402

_own_tmp = tempfile.mkdtemp(prefix="oc-cron-own-")
_own_saved = os.environ.get("OC_PLATFORM_ROOT")
os.environ["OC_PLATFORM_ROOT"] = _own_tmp
try:
    import ownership as OWN  # noqa: E402

    OWN.claim("cron", "job-carter", "carter")
    check("归属旁表:claim 后读得回", OWN.owner_of("cron", "job-carter") == "carter")
    check("★未归属的 job 返回 None —— **不是**归创始人",
          OWN.owner_of("cron", "job-legacy") is None)
    check("★未归属的 job 对**谁都不属于**(回填漏掉的应该刺眼地消失,不是静默落到某人名下)",
          not OWN.owned_by("cron", "job-legacy", "carter")
          and not OWN.owned_by("cron", "job-legacy", "tseme"))
    check("别人的 job 不属于我", not OWN.owned_by("cron", "job-carter", "tseme"))

    jobs = [{"id": "job-carter"}, {"id": "job-tseme"}, {"id": "job-legacy"}]
    OWN.claim("cron", "job-tseme", "tseme")
    mine = [j["id"] for j in OWN.filter_mine("cron", jobs, "carter")]
    theirs = [j["id"] for j in OWN.filter_mine("cron", jobs, "tseme")]
    check("★两个用户的 cron 列表交集为空", not (set(mine) & set(theirs)), (mine, theirs))
    check("未归属的 job 谁的列表里都不出现",
          "job-legacy" not in mine and "job-legacy" not in theirs)
    check("无身份 → 空列表(不是全放行)", OWN.filter_mine("cron", jobs, "") == [])

    # the gate itself: every per-job_id tool in cron_api goes through `owned()`.
    api_src = open(module_file("cron_api"), encoding="utf-8").read()
    gated = api_src.count("or owned(job_id)")
    check("★cron_api 的 8 个按 job_id 的工具全部过归属闸", gated == 8, gated)
    check("cron_create 无身份时 fail-closed(不建无主的定时 agent 指令)",
          '"code": "no-principal"' in api_src)
    check("cron_delete 删完清账(不留孤儿归属)", 'OWN.release, "cron", job_id' in api_src)
    check("别人的 job 与不存在的 job 错误形状**逐字一致**(不给存在性 oracle)",
          '_NOT_FOUND = {"ok": False, "error": {"code": "not-found", "message": "cron job not found"}}'
          in api_src)
finally:
    if _own_saved is None:
        os.environ.pop("OC_PLATFORM_ROOT", None)
    else:
        os.environ["OC_PLATFORM_ROOT"] = _own_saved
    shutil.rmtree(_own_tmp, ignore_errors=True)

_ok, _n = sum(results), len(results)
print(f"\n== {_ok}/{_n} checks passed ==")
if _ok != _n:
    sys.exit(1)
print("✅ cron 面:路径穿越闸 + 构造式白名单(正文出、workdir 不出)+ usage 解析 + 面归属(永不进 Bot)。")
