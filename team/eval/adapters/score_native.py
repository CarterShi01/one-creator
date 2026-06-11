#!/usr/bin/env python3
"""ADR 0016 — score NATIVE routing against our labeled probes.

Native Hermes routes work by matching a task against each installed profile's ``profile.yaml``
description (hermes_cli/kanban_decompose.py). We evaluate THAT mechanism with OUR generated
descriptions (team/scripts/gen-profiles.py) — no OC router involved.

⚠️ Key fact: native ``kanban_decompose`` is a DECOMPOSER (fans a task into a small graph of child
tasks, each routed), NOT a clean 1-task→1-role classifier. Our probes are 1-task→1-owner labels.
So we offer two routing questions + the heavy real path:

  · classify (DEFAULT, ★gate): "which ONE role OWNS this atomic task?" A description-matching probe
    (pick the single best role). Fast (~12 tok/probe), gives the per-role recall + CONFUSION matrix
    (off-diagonal = owns-overlap = team-design debt). This is an eval instrument, not a production
    router. ~80% on probe-200. Used by gate.py.
  · decompose (OC_SCORE_MODE=decompose, ★fidelity): runs the REAL native decompose prompt — ADR0016
    #3 imports the actual ``_SYSTEM_PROMPT`` / ``_USER_TEMPLATE`` / ``_format_roster`` /
    ``_normalize_assignee_choice`` from hermes_cli.kanban_decompose, feeds OUR descriptions, and
    scores by UNION (did the labeled owner appear ANYWHERE in the decomposition?). Measures "does
    production routing put the right specialist on the work" — ~92%. Slow (full JSON/probe). Falls
    back to classify+warning if hermes isn't importable.
  · native (OC_SCORE_MODE=native): drive real ``hermes kanban decompose --json`` via OC_DECOMPOSE_CMD
    (needs a card id; fans out). Heaviest fidelity; fails loudly.

Usage:  python3 score_native.py <probe.csv>                  # classify (gate metric + confusion)
        OC_SCORE_MODE=decompose python3 score_native.py ...  # faithful native prompt, union recall
"""
import csv, json, os, re, sys, glob, urllib.request, concurrent.futures as cf
from collections import defaultdict, Counter

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
TEAM = os.path.dirname(os.path.dirname(HERE))
GEN = os.path.join(TEAM, ".gen", "profiles")
VENDOR = os.path.abspath(os.path.join(TEAM, "..", "vendor", "hermes-agent"))
BASE = os.environ.get("OC_ROUTER_LLM_BASE", "http://127.0.0.1:8317/v1").rstrip("/")
MODEL = os.environ.get("OC_ROUTER_LLM_MODEL", "brain-model")
KEY = os.environ.get("OC_ROUTER_LLM_KEY", "local-router-key")
DEFAULT = "cto"  # orchestrator board owner = native default_assignee fallback


def load_profiles():
    """{role: description} straight from the generated native profile.yaml (the routing surface)."""
    out = {}
    for p in sorted(glob.glob(os.path.join(GEN, "*", "profile.yaml"))):
        d = yaml.safe_load(open(p, encoding="utf-8")) or {}
        if d.get("name"):
            out[d["name"]] = d.get("description", "")
    return out


def _llm(system, user, max_tokens):
    body = json.dumps({"model": MODEL, "temperature": 0, "max_tokens": max_tokens,
                       "messages": [{"role": "system", "content": system},
                                    {"role": "user", "content": user}]}).encode()
    req = urllib.request.Request(BASE + "/chat/completions", data=body,
                                 headers={"Content-Type": "application/json", "Authorization": f"Bearer {KEY}"})
    return json.load(urllib.request.urlopen(req, timeout=120))["choices"][0]["message"]["content"]


# ── classify (default, gate): "which ONE role owns this?" — confusion-rich description-match probe ──
def _classify_sys(profiles):
    roster = "\n".join(f"- {name}: {desc}" for name, desc in profiles.items())
    return ("你是 Hermes 的看板分派器。下面是已安装的 profile 花名册(角色: 职责描述)。"
            "把用户这条任务匹配到最该 OWN 它的那个 profile 名;若没有合适的,输出 cto(default)。"
            "只输出一个 profile 名,别的字都不要。\n\n花名册:\n" + roster)


def route_classify(task, profiles, sys_prompt):
    out = _llm(sys_prompt, task, 12)
    pred = re.sub(r"[^a-z-]", "", out.strip().lower())
    return pred if pred in profiles else DEFAULT


# ── decompose (fidelity): the REAL native decompose prompt (imported), scored by UNION recall ──
def _native_prompt():
    """Import the REAL native decompose prompt (ADR0016 #3). None if hermes isn't on the path."""
    try:
        if VENDOR not in sys.path:
            sys.path.insert(0, VENDOR)
        from hermes_cli.kanban_decompose import (  # noqa: E501
            _SYSTEM_PROMPT, _USER_TEMPLATE, _format_roster, _normalize_assignee_choice)
        return {"sys": _SYSTEM_PROMPT, "tmpl": _USER_TEMPLATE,
                "fmt": _format_roster, "norm": _normalize_assignee_choice}
    except Exception:  # noqa: BLE001 — bare host without hermes → caller falls back to classify
        return None


_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.MULTILINE)


def route_decompose(task, profiles, fns):
    """Feed OUR descriptions through the REAL native decompose prompt; return the full set of
    assignees it routes the work to. Native fans 'build X' into research→design→build, so the ROOT
    is often a planner — we score by UNION (was the labeled owner included anywhere?)."""
    roster = [{"name": n, "description": d or f"(no description; profile named {n!r})",
               "has_description": bool(d)} for n, d in profiles.items()]
    user = fns["tmpl"].format(task_id="probe", title=task, body="(no body)",
                              roster=fns["fmt"](roster), default_assignee=DEFAULT)
    try:
        obj = json.loads(_FENCE.sub("", _llm(fns["sys"], user, 2000)).strip())
    except Exception:  # noqa: BLE001 — unparseable → default, like native
        return {DEFAULT}
    norm = fns["norm"]; valid = set(profiles)
    if obj.get("fanout"):
        tasks = obj.get("tasks") or []
        return {norm(t.get("assignee"), default_assignee=DEFAULT, valid_names=valid) for t in tasks} or {DEFAULT}
    return {norm(obj.get("assignee"), default_assignee=DEFAULT, valid_names=valid)}


def route_real_decompose(task):
    """OC_SCORE_MODE=native: real `hermes kanban decompose` flow. OC_DECOMPOSE_CMD must print ONE
    assignee. FAILS LOUDLY — never silently returns 'cto' (that masks a broken command as 0%)."""
    import subprocess, shlex
    cmd = os.environ.get("OC_DECOMPOSE_CMD")
    if not cmd:
        sys.exit("OC_SCORE_MODE=native 需要 OC_DECOMPOSE_CMD —— 为【单个任务】打印【一个 assignee】的真实配方。"
                 "注意 `hermes kanban decompose` 吃已存在卡 id 且 fanout。→ 日常用 classify;保真用 OC_SCORE_MODE=decompose。")
    full = cmd.replace("{task}", shlex.quote(task))
    r = subprocess.run(full, shell=True, capture_output=True, text=True)
    out = (r.stdout or "").strip()
    if r.returncode != 0 or not out:
        sys.exit(f"❌ OC_DECOMPOSE_CMD 没跑通(exit={r.returncode}):{full}\n  stderr:{(r.stderr or '').strip()[:400]}")
    return re.sub(r"[^a-z-]", "", out.splitlines()[-1].strip().lower()) or DEFAULT


def main():
    probe = sys.argv[1] if len(sys.argv) > 1 else os.path.join(TEAM, "eval", "probe-200.csv")
    mode = os.environ.get("OC_SCORE_MODE", "classify")
    profiles = load_profiles()
    rows = [(r["task"].strip(), r["expected_role"].strip()) for r in csv.DictReader(open(probe, encoding="utf-8"))]

    if mode == "native":
        label = "native(真 hermes kanban decompose)"
        preds = [({route_real_decompose(t)}) for t, _ in rows]
        hit = lambda g, p: g in p  # noqa: E731
    elif mode == "decompose":
        fns = _native_prompt()
        if not fns:
            print("⚠ 没 import 到原生 hermes_cli.kanban_decompose(hermes 不在 path)→ 回退 classify。容器里跑可消除。",
                  file=sys.stderr)
            mode = "classify"
        else:
            label = "decompose:原生 _SYSTEM_PROMPT(import,#3)· UNION 召回(右专家是否被纳入分解)"
            preds = [None] * len(rows)
            with cf.ThreadPoolExecutor(max_workers=10) as ex:
                futs = {ex.submit(route_decompose, t, profiles, fns): i for i, (t, _) in enumerate(rows)}
                for f in cf.as_completed(futs):
                    preds[futs[f]] = f.result()
            hit = lambda g, p: g in p  # noqa: E731

    if mode == "classify":
        label = "classify:精确 1任务→1owner(描述匹配探针 + 混淆矩阵)"
        sysp = _classify_sys(profiles)
        preds = [None] * len(rows)
        with cf.ThreadPoolExecutor(max_workers=10) as ex:
            futs = {ex.submit(route_classify, t, profiles, sysp): i for i, (t, _) in enumerate(rows)}
            for f in cf.as_completed(futs):
                preds[futs[f]] = {f.result()}
        hit = lambda g, p: g in p  # noqa: E731

    ok = sum(1 for (_, g), p in zip(rows, preds) if hit(g, p))
    print(f"native-style 路由({label}, 模型={MODEL}): {ok}/{len(rows)} = {100*ok/len(rows):.1f}%")
    rec = defaultdict(lambda: [0, 0]); conf = defaultdict(Counter)
    for (_, g), p in zip(rows, preds):
        rec[g][1] += 1; rec[g][0] += hit(g, p)
        if not hit(g, p):
            for x in p:
                conf[g][x] += 1
    print("低 recall 角色(描述待 sharpen):")
    for r in sorted(rec, key=lambda r: rec[r][0] / rec[r][1]):
        if rec[r][0] < rec[r][1]:
            print(f"  {r:18} {rec[r][0]}/{rec[r][1]}  误判→{dict(conf[r])}")
    json.dump({"acc": ok / len(rows), "n": len(rows), "mode": mode},
              open(os.path.join(HERE, "score_native_result.json"), "w"))


if __name__ == "__main__":
    main()
