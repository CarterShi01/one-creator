#!/usr/bin/env python3
"""Benchmark the OC LLM-router MECHANISM on CLINC150 (industry intent-classification standard).

Why: our cto router = "utterance -> one of N labels (+ escalate)". CLINC150 is the canonical
N-way-intent + out-of-scope benchmark, with published SOTA. Running our SAME LLM mechanism
(brain-model via cli-proxy-api) on CLINC150 tells us whether the routing ENGINE is reliable at
scale (150-way), independent of our bespoke roster labels. OOS = our "escalate to cto" analog.

NOT a test of our 23 roles (CLINC labels != our roles) — it validates the MECHANISM vs SOTA.
"""
import json, os, re, urllib.request, concurrent.futures as cf
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
BASE = os.environ.get("OC_ROUTER_LLM_BASE", "http://127.0.0.1:8317/v1").rstrip("/")
MODEL = os.environ.get("OC_BENCH_MODEL", "brain-model")
KEY = os.environ.get("OC_ROUTER_LLM_KEY", "local-router-key")
N_PER_INTENT = int(os.environ.get("OC_BENCH_PER_INTENT", "1"))
N_OOS = int(os.environ.get("OC_BENCH_OOS", "50"))

d = json.load(open(os.path.join(HERE, "clinc150_full.json")))
intents = sorted({lab for _, lab in d["test"]})
LABELS = set(intents) | {"oos"}

# stratified deterministic sample: first N per intent from test + first M oos
by_intent = defaultdict(list)
for text, lab in d["test"]:
    by_intent[lab].append(text)
sample = []
for lab in intents:
    for text in by_intent[lab][:N_PER_INTENT]:
        sample.append((text, lab))
for text, _ in d["oos_test"][:N_OOS]:
    sample.append((text, "oos"))

_PROMPTS = {
    "base": ("You are an intent classifier. Classify the user's message into EXACTLY ONE of the "
             "following 150 intent labels. If it matches NONE of them, output exactly: oos\n"
             "Output ONLY the label (snake_case), nothing else.\nLABELS: "),
    # strict = OOS-aware: only commit to a label on a CLEAR specific match; else escalate (oos).
    "strict": ("You are a strict intent router. Pick a label ONLY if the message CLEARLY and "
               "SPECIFICALLY matches that intent. If it is vague, generic, ambiguous, or only "
               "loosely related to any label — output exactly: oos . Outputting oos is BETTER "
               "than forcing a wrong/loose label. Output ONLY the label (snake_case).\nLABELS: "),
}
SYS = _PROMPTS[os.environ.get("OC_BENCH_PROMPT", "base")] + ", ".join(intents)


def classify(text):
    body = json.dumps({"model": MODEL, "temperature": 0, "max_tokens": 12,
                       "messages": [{"role": "system", "content": SYS},
                                    {"role": "user", "content": text}]}).encode()
    req = urllib.request.Request(BASE + "/chat/completions", data=body,
                                 headers={"Content-Type": "application/json",
                                          "Authorization": f"Bearer {KEY}"})
    out = json.load(urllib.request.urlopen(req, timeout=60))["choices"][0]["message"]["content"]
    pred = re.sub(r"[^a-z_]", "", out.strip().lower())
    return pred if pred in LABELS else ("oos" if "oos" in pred else pred[:40])


def main():
    print(f"模型={MODEL}  样本: {N_PER_INTENT}/intent×150 + {N_OOS} oos = {len(sample)}")
    preds = [None] * len(sample)
    with cf.ThreadPoolExecutor(max_workers=8) as ex:
        futs = {ex.submit(classify, t): i for i, (t, _) in enumerate(sample)}
        for f in cf.as_completed(futs):
            preds[futs[f]] = f.result()
    ins_ok = ins_n = oos_ok = oos_n = 0
    for (text, gold), pred in zip(sample, preds):
        if gold == "oos":
            oos_n += 1; oos_ok += (pred == "oos")
        else:
            ins_n += 1; ins_ok += (pred == gold)
    print(f"\nin-scope 准确率: {ins_ok}/{ins_n} = {100*ins_ok/ins_n:.1f}%")
    print(f"OOS 召回(该 escalate 时判 oos): {oos_ok}/{oos_n} = {100*oos_ok/oos_n:.1f}%")
    print(f"\n对标 SOTA(微调 BERT 类):in-scope ~95-97% · OOS 召回随阈值 ~40-88%")
    json.dump({"model": MODEL, "in_scope_acc": ins_ok/ins_n, "oos_recall": oos_ok/oos_n,
               "n_in": ins_n, "n_oos": oos_n},
              open(os.path.join(HERE, "clinc_result.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
