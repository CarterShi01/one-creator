#!/usr/bin/env python3
"""Independent LLM scoring for the Mode B scenario layer.

Independence is the rule: the judge backend is a cross-provider model on the
metered endpoint, a different vendor, channel, and session from the actor under
test, so nobody is both player and referee. Judging is blind — it receives a
condensed transcript plus the hard-assertion facts, never the expected answer,
and evaluates as a demanding experienced user. The judge only adds the soft
signal of whether something is pleasant and expected; hard pass/fail assertions
remain authoritative.

Usage:  judge.py <scenario report dir> [--model tc-code] [--backend router|claude]
Writes: <dir>/judge.json {correctness,usability,as_expected: 1-5, verdict, notes}

An unavailable backend writes {status:"skipped"} and exits 0, so it never blocks
the hard-assertion path.
"""
import json, os, re, sys, glob, subprocess, urllib.request

RUBRIC = """你是一个**独立的、挑剔的资深用户体验评审**,受雇对 one-creator(一个一人公司 AI 操作系统)做验收。
你**不知道也不关心**系统内部实现,只能从下面这段真实黑盒交互记录判断用户体验。铁律:
- 记录里没明确体现的能力,一律当作**没有**(不脑补、不给善意分)。
- 硬断言(下面的 STEP 事实)是客观 Zone-0 结果,你不能推翻;但「好不好用」由你独立判断。
- 输出**严格 JSON**,不要任何解释性前后缀、不要 markdown 代码块。

按三维各打 1-5 分(5=优秀,3=能用有摩擦,1=不可用/未达成):
- correctness:功能是否真的做对了(以 STEP pass/fail 为主依据,transcript 佐证)。
- usability:好不好用 —— 可发现性、话术清晰、摩擦少、错误可恢复。
- as_expected:是否达成了这个场景「一个真实用户本该拿到的结果」。

输出格式(仅此一行 JSON):
{"correctness":N,"usability":N,"as_expected":N,"verdict":"一句话总评","notes":"最关键的1-3点"}"""


def load_scenario(d):
    steps = []
    results = os.path.join(d, "results.jsonl")
    if os.path.isfile(results):
        for ln in open(results, encoding="utf-8", errors="replace"):
            ln = ln.strip()
            if ln:
                try: steps.append(json.loads(ln))
                except Exception: pass
    transcripts = {}
    for md in sorted(glob.glob(os.path.join(d, "steps", "*.md"))):
        name = os.path.basename(md)[:-3]
        transcripts[name] = open(md, encoding="utf-8", errors="replace").read()[:1800]
    return steps, transcripts


def build_prompt(scen, steps, transcripts):
    lines = [RUBRIC, "", f"# 场景:{scen}", "", "## STEP 硬断言事实(Zone-0,客观)"]
    for s in steps:
        lines.append(f"- [{s.get('step')}] {s.get('status','?').upper()} — {s.get('evidence','')[:200]}"
                     + (f"  (工具:{','.join(s.get('tools') or [])[:8]}; 错{s.get('tool_errors')})" if s.get('tools') else ""))
    lines.append("\n## actor 真实交互摘要(condensed transcript)")
    for name, txt in transcripts.items():
        lines.append(f"\n### {name}\n{txt}")
    return "\n".join(lines)


def ask_router(prompt, model, base, key):
    body = json.dumps({"model": model, "messages": [{"role": "user", "content": prompt}],
                       "temperature": 0}).encode()
    req = urllib.request.Request(base.rstrip("/") + "/v1/chat/completions", data=body,
                                 headers={"Content-Type": "application/json",
                                          "Authorization": f"Bearer {key}"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.load(r)["choices"][0]["message"]["content"]


def ask_claude(prompt, model):
    # Fallback: a separate claude -p session with a blind rubric. Weaker
    # independence than cross-vendor, but still not self-assessment.
    p = subprocess.run(["claude", "-p", prompt, "--model", model, "--permission-mode", "bypassPermissions",
                        "--max-turns", "1"], capture_output=True, text=True, timeout=180)
    return p.stdout


def extract_json(txt):
    m = re.search(r"\{.*\}", txt, re.S)
    if not m: raise ValueError("no json in judge reply")
    return json.loads(m.group(0))


def main(argv):
    if not argv:
        print("usage: judge.py <scenario-report-dir> [--model M] [--backend router|claude]"); return 2
    d = argv[0]
    model = os.environ.get("OC_JUDGE_MODEL", "tc-code")
    # Preflight falls back to claude when the router is down; judge.json records
    # the model honestly, so the weaker independence stays visible.
    backend = os.environ.get("OC_JUDGE_BACKEND", "router")
    for i, a in enumerate(argv):
        if a == "--model": model = argv[i + 1]
        if a == "--backend": backend = argv[i + 1]
    scen = os.path.basename(d.rstrip("/"))
    steps, transcripts = load_scenario(d)
    out = os.path.join(d, "judge.json")
    if not steps and not transcripts:
        json.dump({"scenario": scen, "status": "skipped", "reason": "no results/transcript"},
                  open(out, "w"), ensure_ascii=False, indent=2)
        print(f"[judge] {scen}: skipped (empty)"); return 0
    prompt = build_prompt(scen, steps, transcripts)
    base = os.environ.get("OC_BRAIN_LLM_BASE_URL", "http://127.0.0.1:8317")
    key = os.environ.get("OC_BRAIN_LLM_API_KEY", "local-router-key")
    try:
        raw = ask_claude(prompt, "haiku") if backend == "claude" else ask_router(prompt, model, base, key)
        verdict = extract_json(raw)
        verdict.update({"scenario": scen, "status": "judged", "model": f"{backend}:{model}",
                        "n_steps": len(steps),
                        "hard_pass": sum(1 for s in steps if s.get("status") == "pass"),
                        "hard_fail": sum(1 for s in steps if s.get("status") == "fail"),
                        "hard_skip": sum(1 for s in steps if s.get("status") == "skip")})
        json.dump(verdict, open(out, "w"), ensure_ascii=False, indent=2)
        print(f"[judge] {scen}: correctness={verdict.get('correctness')} "
              f"usability={verdict.get('usability')} as_expected={verdict.get('as_expected')} "
              f"— {verdict.get('verdict','')[:80]}")
        return 0
    except Exception as e:
        json.dump({"scenario": scen, "status": "skipped", "reason": f"{type(e).__name__}: {str(e)[:200]}"},
                  open(out, "w"), ensure_ascii=False, indent=2)
        print(f"[judge] {scen}: skipped ({type(e).__name__}: {str(e)[:120]})"); return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
