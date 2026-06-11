#!/usr/bin/env python3
"""Generate a LARGE casual-phrasing probe set labeled with OUR 23 roster roles (ADR: scale the
team eval past hand-written 20). For each real role, the brain model writes N colloquial, jargon-free
'founder just dumped a thought' tasks that should route to that role. Output: probe-200.csv.

Casual on purpose (mirror real users) but each is clearly-ownable by its role, so the label is
defensible. Native routing is then evaluated against these labels (see adapters/score_native.py).
"""
import json, os, re, urllib.request, csv, concurrent.futures as cf
import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
BASE = os.environ.get("OC_ROUTER_LLM_BASE", "http://127.0.0.1:8317/v1").rstrip("/")
MODEL = os.environ.get("OC_GEN_MODEL", "brain-model")
KEY = os.environ.get("OC_ROUTER_LLM_KEY", "local-router-key")
N = int(os.environ.get("OC_GEN_PER_ROLE", "8"))
CTX = "产品=面向内蒙古中老年用户的传统蒙文(竖排)语音/App"

roster = yaml.safe_load(open(os.path.join(HERE, "..", "roster.yaml")))
roles = [r for r in roster["roles"] if r["name"] != "cto"]   # cto = orchestrator, tested separately


def gen(role):
    does = role.get("does", "")
    owns = "/".join(role.get("owns", []) or [])
    sys_p = (f"{CTX}。你是出题人。为团队角色 '{role['name']}'(职责:{does};交付物:{owns})出 {N} 个任务。"
             "要求:① 非常口语、随意,像创始人/同事随口甩一句,别用这个角色的专业术语;② 长短不一、角度不同,"
             "别一个套路;③ 每个任务都应该明确该这个角色接。只输出一个 JSON 数组,里面 N 个中文字符串,别的都不要。")
    body = json.dumps({"model": MODEL, "temperature": 0.7, "max_tokens": 500,
                       "messages": [{"role": "system", "content": sys_p},
                                    {"role": "user", "content": f"出 {N} 个"}]}).encode()
    req = urllib.request.Request(BASE + "/chat/completions", data=body,
                                 headers={"Content-Type": "application/json", "Authorization": f"Bearer {KEY}"})
    out = json.load(urllib.request.urlopen(req, timeout=90))["choices"][0]["message"]["content"]
    m = re.search(r"\[.*\]", out, re.S)
    arr = json.loads(m.group(0)) if m else []
    return [(str(q).strip(), role["name"]) for q in arr if str(q).strip()]


def main():
    rows = []
    with cf.ThreadPoolExecutor(max_workers=8) as ex:
        for res in ex.map(gen, roles):
            rows.extend(res)
    with open(os.path.join(HERE, "probe-200.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f); w.writerow(["task", "expected_role", "level", "rationale"])
        for t, r in rows:
            w.writerow([t, r, "gen-casual", ""])
    print(f"probe-200.csv: {len(rows)} 题,覆盖角色 {len({r for _,r in rows})}/{len(roles)}(cto 另测)")


if __name__ == "__main__":
    main()
