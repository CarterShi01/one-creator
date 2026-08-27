#!/usr/bin/env python3
"""timeline.py — M 轴单条旅程的可视化时间线(唯一给**人**看的产物,见 §2.5)。

其余所有产物(results.jsonl / steps/*.md / judge.json)都是给机器/judge 的;
这一个是给人的——扫一眼就知道:哪一步敲了什么 → 系统状态怎么变 → 判定是什么。

用法:  timeline.py <run-dir> [-o out.html]
读:    <run-dir>/results.jsonl(硬断言)+ steps/*.md(condensed transcript)+
       judge.json(可选,软判 + findings[])
"""
import glob
import html
import json
import os
import sys


def read_jsonl(p):
    rows = []
    if os.path.isfile(p):
        for ln in open(p, encoding="utf-8", errors="replace"):
            ln = ln.strip()
            if ln:
                try:
                    rows.append(json.loads(ln))
                except Exception:
                    pass
    return rows


def read_json(p):
    try:
        return json.load(open(p, encoding="utf-8", errors="replace"))
    except Exception:
        return {}


STATUS_COLOR = {"pass": "#1a7f37", "fail": "#cf222e", "skip": "#9a6700", "partial": "#9a6700"}
STATUS_LABEL = {"pass": "✓ PASS", "fail": "✗ FAIL", "skip": "⊘ SKIP", "partial": "◐ PARTIAL"}
KIND_LABEL = {"bug": "🐛 bug", "gap": "🕳 gap", "friction": "🧱 friction"}


def esc(s):
    return html.escape(str(s or ""), quote=True)


def build(run_dir):
    scen = os.path.basename(run_dir.rstrip("/"))
    steps = read_jsonl(os.path.join(run_dir, "results.jsonl"))
    judge = read_json(os.path.join(run_dir, "judge.json"))
    findings = judge.get("findings") or []
    transcripts = {}
    for md in sorted(glob.glob(os.path.join(run_dir, "steps", "*.md"))):
        name = os.path.basename(md)[:-3]
        transcripts[name] = open(md, encoding="utf-8", errors="replace").read()

    n_pass = sum(1 for s in steps if s.get("status") == "pass")
    n_fail = sum(1 for s in steps if s.get("status") == "fail")
    n_skip = sum(1 for s in steps if s.get("status") in ("skip", "partial"))

    rows = []
    for s in steps:
        step = s.get("step", "?")
        status = s.get("status", "?")
        color = STATUS_COLOR.get(status, "#57606a")
        label = STATUS_LABEL.get(status, status)
        transcript = transcripts.get(step, "")
        persona = s.get("persona") or ""
        rows.append(f"""
        <details class="step">
          <summary>
            <span class="badge" style="background:{color}">{esc(label)}</span>
            <span class="step-id">{esc(step)}</span>
            <span class="evidence">{esc(s.get('evidence',''))[:160]}</span>
            {'<span class="persona-tag">persona=' + esc(persona) + '</span>' if persona else ''}
          </summary>
          <div class="detail">
            <div class="evidence-full">{esc(s.get('evidence',''))}</div>
            {f'<pre class="transcript">{esc(transcript)}</pre>' if transcript else '<p class="muted">(无 condensed transcript —— 纯 Zone-0 步骤)</p>'}
          </div>
        </details>""")

    finding_rows = []
    for f in findings:
        kind = f.get("kind", "?")
        finding_rows.append(f"""
        <tr>
          <td>{esc(KIND_LABEL.get(kind, kind))}</td>
          <td>{esc(f.get('step',''))}</td>
          <td>{esc(f.get('what',''))}</td>
          <td class="muted">{esc(f.get('evidence',''))}</td>
        </tr>""")

    judge_block = ""
    if judge and judge.get("status") == "judged":
        judge_block = f"""
        <section class="judge">
          <h2>Judge 判定(独立 · {esc(judge.get('model',''))})</h2>
          <div class="scores">
            <span>correctness <b>{esc(judge.get('correctness','?'))}</b>/5</span>
            <span>usability <b>{esc(judge.get('usability','?'))}</b>/5</span>
            <span>as_expected <b>{esc(judge.get('as_expected','?'))}</b>/5</span>
          </div>
          <p>{esc(judge.get('verdict',''))}</p>
          <p class="muted">{esc(judge.get('notes',''))}</p>
        </section>"""

    findings_block = ""
    if finding_rows:
        findings_block = f"""
        <section class="findings">
          <h2>反馈三桶({len(finding_rows)})</h2>
          <table>
            <thead><tr><th>类型</th><th>步骤</th><th>是什么</th><th>依据</th></tr></thead>
            <tbody>{''.join(finding_rows)}</tbody>
          </table>
        </section>"""

    return f"""<!doctype html>
<html><head><meta charset="utf-8"><title>{esc(scen)} · e2e 时间线</title>
<style>
  body {{ font-family: -apple-system, "PingFang SC", sans-serif; max-width: 900px; margin: 40px auto; padding: 0 20px; color: #1f2328; background: #fff; }}
  h1 {{ font-size: 20px; }}
  .stats {{ display: flex; gap: 16px; margin: 12px 0 24px; font-size: 14px; }}
  .stats b {{ font-size: 18px; }}
  .step {{ border: 1px solid #d0d7de; border-radius: 6px; margin-bottom: 8px; }}
  .step summary {{ cursor: pointer; padding: 10px 14px; display: flex; align-items: center; gap: 10px; list-style: none; }}
  .step summary::-webkit-details-marker {{ display: none; }}
  .badge {{ color: #fff; font-size: 11px; font-weight: 600; padding: 2px 8px; border-radius: 10px; white-space: nowrap; }}
  .step-id {{ font-family: ui-monospace, monospace; font-weight: 600; }}
  .evidence {{ color: #57606a; font-size: 13px; flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }}
  .persona-tag {{ font-size: 11px; color: #6639ba; background: #f3edff; padding: 1px 6px; border-radius: 8px; }}
  .detail {{ padding: 0 14px 14px; border-top: 1px solid #eaeef2; }}
  .evidence-full {{ font-size: 13px; color: #424a53; margin: 10px 0; }}
  .transcript {{ background: #f6f8fa; padding: 12px; border-radius: 6px; font-size: 12px; white-space: pre-wrap; max-height: 400px; overflow-y: auto; }}
  .muted {{ color: #8c959f; font-size: 12px; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
  th, td {{ text-align: left; padding: 6px 10px; border-bottom: 1px solid #eaeef2; vertical-align: top; }}
  .judge {{ background: #f6f8fa; border-radius: 6px; padding: 16px; margin: 20px 0; }}
  .scores span {{ margin-right: 16px; }}
</style></head>
<body>
  <h1>{esc(scen)}</h1>
  <div class="stats">
    <span style="color:{STATUS_COLOR['pass']}"><b>{n_pass}</b> pass</span>
    <span style="color:{STATUS_COLOR['fail']}"><b>{n_fail}</b> fail</span>
    <span style="color:{STATUS_COLOR['skip']}"><b>{n_skip}</b> skip</span>
  </div>
  {findings_block}
  {judge_block}
  <h2>时间线</h2>
  {''.join(rows) if rows else '<p class="muted">(没有 results.jsonl 记录)</p>'}
</body></html>"""


def main(argv):
    if not argv:
        print("usage: timeline.py <run-dir> [-o out.html]")
        return 2
    run_dir = argv[0]
    out = None
    for i, a in enumerate(argv):
        if a == "-o":
            out = argv[i + 1]
    if not out:
        out = os.path.join(run_dir, "timeline.html")
    html_doc = build(run_dir)
    with open(out, "w", encoding="utf-8") as f:
        f.write(html_doc)
    print(f"[timeline] {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
