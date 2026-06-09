#!/usr/bin/env python3
"""selfcheck.py — the verification gate for the team eval system.

Offline & deterministic (no network, no promptfoo, no node): exercises the WHOLE
pipeline and asserts functional completeness + sanity of every piece the report
§6/§7 specified. Run from team/eval/:

    python3 selfcheck.py

Exit 0 = all green. Non-zero = something is incomplete/wrong (with a reason).
This reproduces promptfoo's one assertion (provider output == expected_role) via
run_local.py, so the gate runs anywhere python3 does.
"""
import json, os, subprocess, sys, tempfile, csv

HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)

PASS, FAIL = "PASS", "FAIL"
results = []


def check(name, cond, detail=""):
    results.append((name, bool(cond), detail))
    mark = "✅" if cond else "❌"
    line = f"{mark} {name}"
    if detail:
        line += f"  — {detail}"
    print(line)
    return cond


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


# ── 1. baseline router on golden = 17/21, and the 4 falses are exactly SOFT ──
def check_router_golden():
    out = tempfile.NamedTemporaryFile(suffix=".json", delete=False).name
    run(["python3", "run_local.py", "golden.csv", out])
    data = json.load(open(out))
    rows = data["results"]["results"]
    ok = sum(1 for r in rows if r["success"])
    check("router/baseline golden hit-rate = 17/21",
          ok == 17 and len(rows) == 21, f"{ok}/{len(rows)}")
    falses = {(r["vars"]["expected_role"], r["response"]["output"])
              for r in rows if not r["success"]}
    expected_falses = {
        ("researcher", "architect"), ("market-researcher", "mongolist"),
        ("social-media", "content-writer"), ("growth", "designer"),
    }
    check("router/the 4 known near-synonym falses are exactly as documented",
          falses == expected_falses, str(sorted(falses)))
    os.unlink(out)
    return out


# ── 2. summarize.py emits confusion/rare_recall/soft_fail + appends history ──
def check_summarize():
    res = tempfile.NamedTemporaryFile(suffix=".json", delete=False).name
    run(["python3", "run_local.py", "golden.csv", res])
    summ = tempfile.NamedTemporaryFile(suffix=".json", delete=False).name
    hist = tempfile.NamedTemporaryFile(suffix=".jsonl", delete=False).name
    os.unlink(hist)  # start empty
    env = dict(os.environ, OC_EVAL_HISTORY=hist, CLAUDE_MODEL="selfcheck-model")
    run(["python3", "summarize.py", res, summ], env=env)
    run(["python3", "summarize.py", res, summ], env=env)  # 2nd run
    s = json.load(open(summ))

    check("summarize/has confusion matrix", "confusion" in s and bool(s["confusion"]))
    # off-diagonal must contain the known overlap researcher->architect
    off = s["confusion"].get("researcher", {}).get("architect", 0)
    check("summarize/confusion off-diagonal captures researcher→architect", off == 1, f"count={off}")
    check("summarize/has rare_recall for mongolist",
          "rare_recall" in s and "mongolist" in s["rare_recall"])
    check("summarize/soft_fail has the 4 fuzzy mis-routes", len(s.get("soft_fail", [])) == 4,
          f"{len(s.get('soft_fail', []))}")
    check("summarize/total computed", s.get("total", {}).get("ok") == 17,
          str(s.get("total")))

    # eval-summary.json stays a SINGLE snapshot; history APPENDS (2 runs -> 2 lines)
    lines = [l for l in open(hist) if l.strip()]
    check("summarize/eval-history.jsonl appends (2 runs -> 2 records, not overwrite)",
          len(lines) == 2, f"{len(lines)} lines")
    rec = json.loads(lines[-1])
    check("summarize/history record stamps memory_hash + model + provider_version",
          all(k in rec for k in ("memory_hash", "model_version", "provider_version")) and
          rec["model_version"] == "selfcheck-model", str(rec))
    for p in (res, summ, hist):
        try: os.unlink(p)
        except OSError: pass


# ── 3. real-router seam: kanban mode errors w/o cmd; sentinel for unknown ──
def check_router_seam():
    # kanban mode with no OC_ROUTER_CMD must refuse (not silently fall back)
    env = dict(os.environ, OC_ROUTER_MODE="kanban")
    env.pop("OC_ROUTER_CMD", None)
    p = run(["python3", "router_provider.py", "任意任务"], env=env)
    check("router/kanban mode without OC_ROUTER_CMD refuses (no silent fallback)",
          p.returncode != 0 and "OC_ROUTER_CMD" in p.stderr, p.stderr.strip()[:60])

    # kanban mode with a fake cmd returning a KNOWN role -> that role
    env2 = dict(os.environ, OC_ROUTER_MODE="kanban", OC_ROUTER_CMD="printf dev")
    p2 = run(["python3", "router_provider.py", "实现后端"], env=env2)
    check("router/kanban mode returns the real assignee (known role)",
          p2.stdout.strip() == "dev", repr(p2.stdout))

    # kanban mode with a fake cmd returning an UNKNOWN role -> __dropped__ sentinel
    env3 = dict(os.environ, OC_ROUTER_MODE="kanban", OC_ROUTER_CMD="printf zzznotarole")
    p3 = run(["python3", "router_provider.py", "x"], env=env3)
    check("router/unknown assignee maps to __dropped__ sentinel",
          p3.stdout.strip() == "__dropped__", repr(p3.stdout))


# ── 4. anchor isolation leak-check passes (probes not in MEMORY/runlogs) ──
def check_leak():
    p = run(["bash", "leak-check.sh"])
    check("anchor/leak-check passes (no anchor probe leaked into memory/runlogs)",
          p.returncode == 0, p.stdout.strip().splitlines()[-1] if p.stdout.strip() else p.stderr.strip()[:60])

    # and it must actually DETECT a leak when one exists (positive control)
    tmpmem = tempfile.NamedTemporaryFile(suffix=".md", delete=False, mode="w", encoding="utf-8")
    first_probe = next(csv.DictReader(open("anchor/anchor.csv", encoding="utf-8")))["task"]
    tmpmem.write("noise\n" + first_probe + "\nmore noise\n"); tmpmem.close()
    env = dict(os.environ, OC_BRAIN_MEMORY=tmpmem.name, OC_RUNLOGS_DIR="/nonexistent")
    p2 = run(["bash", "leak-check.sh"], env=env)
    check("anchor/leak-check DETECTS a planted leak (positive control)",
          p2.returncode == 1 and "LEAK" in p2.stdout, p2.stdout.strip().splitlines()[-1] if p2.stdout.strip() else "")
    os.unlink(tmpmem.name)


# ── 5. all execution validators self-test green ──
def check_validators():
    for v in ["validators/dev.sh", "validators/qa.sh", "validators/security.sh"]:
        p = run(["bash", v, "--selftest"])
        check(f"validator/{os.path.basename(v)} selftest", p.returncode == 0,
              p.stdout.strip() or p.stderr.strip())
    p = run(["python3", "validators/mongolist.py", "--selftest"])
    check("validator/mongolist.py selftest", p.returncode == 0,
          p.stdout.strip() or p.stderr.strip())


# ── 6. promptfoo configs valid + reference right files ──
def check_configs():
    try:
        import yaml
        load = lambda f: yaml.safe_load(open(f, encoding="utf-8"))
        g = load("promptfooconfig.yaml"); a = load("promptfooconfig.anchor.yaml")
        check("config/golden config tests -> golden.csv",
              g["tests"] == "file://golden.csv", str(g.get("tests")))
        check("config/anchor config tests -> anchor/anchor.csv",
              a["tests"] == "file://anchor/anchor.csv", str(a.get("tests")))
        check("config/both assert type=equals (deterministic, no judge)",
              g["defaultTest"]["assert"][0]["type"] == "equals" and
              a["defaultTest"]["assert"][0]["type"] == "equals")
    except ImportError:
        # pyyaml absent: fall back to a structural text check
        g = open("promptfooconfig.yaml", encoding="utf-8").read()
        a = open("promptfooconfig.anchor.yaml", encoding="utf-8").read()
        check("config/golden config tests -> golden.csv (text)", "file://golden.csv" in g)
        check("config/anchor config tests -> anchor/anchor.csv (text)", "file://anchor/anchor.csv" in a)
        check("config/both assert type=equals (text)",
              "type: equals" in g and "type: equals" in a)


# ── 7. anchor-diff runs offline, stores score, 2nd run reports stable ──
def check_anchor_diff():
    # isolate the PREV file so we don't depend on prior runs
    prev = "eval-anchor-last.json"
    backup = None
    if os.path.exists(prev):
        backup = prev + ".selfcheck-bak"
        os.rename(prev, backup)
    try:
        p1 = run(["bash", "anchor-diff.sh"])
        check("anchor-diff/first run sets baseline", p1.returncode == 0 and os.path.exists(prev),
              p1.stdout.strip().splitlines()[-1] if p1.stdout.strip() else p1.stderr[:80])
        p2 = run(["bash", "anchor-diff.sh"])
        check("anchor-diff/second run reports stable (no drift)",
              p2.returncode == 0 and "stable" in p2.stdout,
              p2.stdout.strip().splitlines()[-2] if len(p2.stdout.strip().splitlines())>=2 else p2.stdout.strip())
    finally:
        if os.path.exists(prev): os.unlink(prev)
        if backup: os.rename(backup, prev)


# ── 8. memory-ablation runs and reports a gap (0 in keyword mode, honestly) ──
def check_ablation():
    p = run(["bash", "memory-ablation.sh"])
    has_gap = "memory gap" in p.stdout
    check("ablation/runs and reports objective memory gap", p.returncode == 0 and has_gap,
          [l for l in p.stdout.splitlines() if "gap" in l][:1])
    check("ablation/keyword mode honestly reports gap=0 expected",
          "gap=0 is EXPECTED" in p.stdout or "EXPECTED" in p.stdout)


# ── 9. install-hooks end-to-end in a throwaway repo; hook fires on MEMORY commit ──
def check_hooks_e2e():
    tmp = tempfile.mkdtemp()
    memdir = os.path.join(tmp, "memories")
    os.makedirs(memdir)
    mem = os.path.join(memdir, "MEMORY.md")
    open(mem, "w").write("v1\n")
    env = dict(os.environ, OC_BRAIN_MEMORY=mem, GIT_AUTHOR_NAME="sc",
               GIT_AUTHOR_EMAIL="sc@x", GIT_COMMITTER_NAME="sc", GIT_COMMITTER_EMAIL="sc@x")
    run(["git", "init", "-q", tmp], env=env)
    run(["git", "-C", tmp, "add", "-A"], env=env)
    run(["git", "-C", tmp, "commit", "-qm", "init"], env=env)

    # install hook into the temp repo (MEMORY.md lives there)
    pin = run(["bash", "install-hooks.sh", "--print"], env=env)
    check("hooks/install-hooks resolves MEMORY.md's repo", tmp in pin.stdout, pin.stdout.strip()[:80])
    inst = run(["bash", "install-hooks.sh"], env=env)
    hook = os.path.join(tmp, ".git", "hooks", "post-commit")
    check("hooks/post-commit installed into MEMORY.md's repo",
          os.path.exists(hook) and "oc-eval-anchor" in open(hook).read(),
          inst.stdout.strip().splitlines()[-1] if inst.stdout.strip() else inst.stderr[:80])

    # clean any prior anchor-last so the hook's diff is deterministic-ish
    if os.path.exists("eval-anchor-last.json"):
        os.rename("eval-anchor-last.json", "eval-anchor-last.json.hookbak")
    open(mem, "w").write("v2 changed\n")
    run(["git", "-C", tmp, "add", "-A"], env=env)
    fired = run(["git", "-C", tmp, "commit", "-qm", "touch MEMORY"], env=env)
    check("hooks/commit touching MEMORY.md fires anchor diff",
          "oc-eval" in (fired.stdout + fired.stderr), (fired.stdout + fired.stderr).strip()[:80])

    # cleanup
    if os.path.exists("eval-anchor-last.json"): os.unlink("eval-anchor-last.json")
    if os.path.exists("eval-anchor-last.json.hookbak"):
        os.rename("eval-anchor-last.json.hookbak", "eval-anchor-last.json")
    run(["rm", "-rf", tmp])


def main():
    print("== team eval system — selfcheck ==\n")
    check_router_golden()
    check_summarize()
    check_router_seam()
    check_leak()
    check_validators()
    check_configs()
    check_anchor_diff()
    check_ablation()
    check_hooks_e2e()

    passed = sum(1 for _, ok, _ in results if ok)
    total = len(results)
    print(f"\n== {passed}/{total} checks passed ==")
    if passed != total:
        print("FAILED:")
        for name, ok, detail in results:
            if not ok:
                print(f"  ❌ {name}  — {detail}")
        sys.exit(1)
    print("✅ ALL GREEN — eval system functionally complete & sane.")


if __name__ == "__main__":
    main()
