#!/usr/bin/env python3
"""Benchmark the OC LLM-router MECHANISM on MASSIVE zh-CN (Amazon, 60 intents, CHINESE).

Why over CLINC150: our users type CASUAL CHINESE. MASSIVE zh-CN is the standard 60-way intent
benchmark in Chinese, so it tests our routing ENGINE on the actual input language. Rows pulled
live from the HuggingFace datasets-server (no big download). Not our roles — validates mechanism.
"""
import json, os, re, urllib.request, concurrent.futures as cf
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
BASE = os.environ.get("OC_ROUTER_LLM_BASE", "http://127.0.0.1:8317/v1").rstrip("/")
MODEL = os.environ.get("OC_BENCH_MODEL", "brain-model")
KEY = os.environ.get("OC_ROUTER_LLM_KEY", "local-router-key")
PER_INTENT = int(os.environ.get("OC_BENCH_PER_INTENT", "2"))
DS = "https://datasets-server.huggingface.co/rows?dataset=AmazonScience/massive&config=zh-CN&split=test"


def _get(url):
    return json.load(urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "oc"}), timeout=40))


def fetch_sample():
    names = json.load(open(os.path.join(HERE, "massive_zh_intents.json")))
    by_intent = defaultdict(list)
    for off in range(0, 800, 100):                       # 8 pages = 800 rows pool
        for row in _get(f"{DS}&offset={off}&length=100")["rows"]:
            r = row["row"]
            by_intent[names[r["intent"]]].append(r["utt"])
    sample = []
    for intent, utts in by_intent.items():
        for u in utts[:PER_INTENT]:
            sample.append((u, intent))
    return names, sample


def main():
    intents, sample = fetch_sample()
    SYS = ("你是意图分类器。把用户这句中文,归到下面 60 个意图标签里 EXACTLY 一个。"
           "只输出那个标签(snake_case),别的字都不要。\n标签:" + ", ".join(intents))

    def classify(text):
        body = json.dumps({"model": MODEL, "temperature": 0, "max_tokens": 12,
                           "messages": [{"role": "system", "content": SYS},
                                        {"role": "user", "content": text}]}).encode()
        req = urllib.request.Request(BASE + "/chat/completions", data=body,
                                     headers={"Content-Type": "application/json", "Authorization": f"Bearer {KEY}"})
        out = json.load(urllib.request.urlopen(req, timeout=60))["choices"][0]["message"]["content"]
        return re.sub(r"[^a-z_]", "", out.strip().lower())

    print(f"模型={MODEL}  中文样本: {PER_INTENT}/intent = {len(sample)} 条(覆盖 {len({i for _,i in sample})}/60 意图)")
    preds = [None] * len(sample)
    with cf.ThreadPoolExecutor(max_workers=8) as ex:
        futs = {ex.submit(classify, t): i for i, (t, _) in enumerate(sample)}
        for f in cf.as_completed(futs):
            preds[futs[f]] = f.result()
    ok = sum(1 for (_, g), p in zip(sample, preds) if p == g)
    print(f"\n中文 60 路 in-scope 准确率: {ok}/{len(sample)} = {100*ok/len(sample):.1f}%")
    print("对标:MASSIVE zh-CN 微调 SOTA(XLM-R/mT5 类)~85-88% intent acc;LLM 零样本通常略低")
    json.dump({"model": MODEL, "zh_acc": ok/len(sample), "n": len(sample)},
              open(os.path.join(HERE, "massive_zh_result.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
