#!/usr/bin/env python3
"""Score Brain Role-description routing against labeled probes.

Production planning reads roster-derived Role descriptions through ``team_surface``. This file
evaluates the same atomic-task→Role question without writing WorkItems or Cards. It is an evaluation
instrument, not a second production router.

Hermes native kanban/decompose modes were removed with the Provider's Card/DAG authority. The file
name remains only to preserve report paths; ``classify`` is the sole supported mode.

Usage:  python3 score_native.py <probe.csv>
        python3 score_native.py <probe.csv> --repeat 5
"""
import concurrent.futures as cf
import csv
import json
import os
import re
import sys
import urllib.request
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
TEAM = os.path.dirname(os.path.dirname(HERE))
PROFILE_CATALOG = os.path.join(os.path.dirname(TEAM), "agent-profile", ".gen", "release", "catalog.json")
BASE = os.environ.get("OC_ROUTER_LLM_BASE", "http://127.0.0.1:8317/v1").rstrip("/")
MODEL = os.environ.get("OC_ROUTER_LLM_MODEL", "brain-model")
KEY = os.environ.get("OC_ROUTER_LLM_KEY", "local-router-key")
DEFAULT = "cto"


def load_profiles():
    """Return roster-derived ``{role: description}``, same descriptions as team_surface."""
    release = json.load(open(PROFILE_CATALOG, encoding="utf-8"))
    return {
        profile["ref"].rsplit("/", 1)[-1]: profile["identity"].get("routing_description", "")
        for profile in release.get("profiles", [])
        if profile.get("kind") == "business" and profile.get("ref")
    }


def _llm(system, user, max_tokens):
    import time
    body = json.dumps({
        "model": MODEL,
        "temperature": 0,
        "max_tokens": max_tokens,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    }).encode()
    last = None
    for attempt in range(5):
        try:
            request = urllib.request.Request(
                BASE + "/chat/completions",
                data=body,
                headers={"Content-Type": "application/json", "Authorization": f"Bearer {KEY}"},
            )
            return json.load(urllib.request.urlopen(request, timeout=120))["choices"][0]["message"]["content"]
        except Exception as error:  # noqa: BLE001 -- tolerate transient proxy failures
            last = error
            time.sleep(1.5 * (attempt + 1))
    raise last


def _classify_sys(profiles):
    roster = "\n".join(f"- {name}: {desc}" for name, desc in profiles.items())
    return (
        "你是 Brain 规划面的 Role 匹配器。下面是当前 roster(角色: 职责描述)。"
        "把用户的原子任务匹配到最该 OWN 它的一个 Role；无合适者输出 cto(default)。"
        "只输出一个 Role 名。\n\nRoster:\n" + roster
    )


def route_classify(task, profiles, system_prompt):
    output = _llm(system_prompt, task, 12)
    prediction = re.sub(r"[^a-z-]", "", output.strip().lower())
    return prediction if prediction in profiles else DEFAULT


def _predict(rows, profiles, mode):
    if mode != "classify":
        raise ValueError("OC_SCORE_MODE 只支持 classify；Hermes native kanban/decompose 已退役")
    system_prompt = _classify_sys(profiles)
    predictions = [None] * len(rows)
    workers = int(os.environ.get("OC_ROUTE_WORKERS", "4"))
    with cf.ThreadPoolExecutor(max_workers=workers) as executor:
        futures = {
            executor.submit(route_classify, task, profiles, system_prompt): index
            for index, (task, _expected) in enumerate(rows)
        }
        for future in cf.as_completed(futures):
            predictions[futures[future]] = {future.result()}
    return predictions, (lambda gold, predicted: gold in predicted), \
        "classify:精确 1任务→1owner(描述匹配 + 混淆矩阵)", "classify"


def main():
    args = list(sys.argv[1:])
    repeat = int(os.environ.get("OC_REPEAT", "1"))
    if "--repeat" in args:
        index = args.index("--repeat")
        repeat = int(args[index + 1])
        del args[index:index + 2]
    repeat = max(1, repeat)
    probe = args[0] if args else os.path.join(HERE, "probe-200.csv")
    mode = os.environ.get("OC_SCORE_MODE", "classify")
    profiles = load_profiles()
    rows = [
        (row["task"].strip(), row["expected_role"].strip())
        for row in csv.DictReader(open(probe, encoding="utf-8"))
    ]
    if not profiles or not rows:
        raise SystemExit("需要已生成 Role profiles 与非空 probe.csv")
    unknown = sorted({expected for _, expected in rows if expected not in profiles})
    if unknown:
        sys.exit("❌ probe 含已退役/未安装的 expected_role: " + ", ".join(unknown) +
                 "。先迁移标签或重新生成 probe,不能把不可命中的标签算成路由退化。")
    n = len(rows)

    accuracies = []
    recall = defaultdict(lambda: [0, 0])
    confusion_runs = defaultdict(Counter)
    label = ""
    for _run in range(repeat):
        predictions, hit, label, mode = _predict(rows, profiles, mode)
        accuracies.append(sum(1 for (_, gold), pred in zip(rows, predictions) if hit(gold, pred)) / len(rows))
        seen = set()
        for (_, gold), predicted in zip(rows, predictions):
            recall[gold][1] += 1
            recall[gold][0] += hit(gold, predicted)
            if not hit(gold, predicted):
                seen.update((gold, item) for item in predicted)
        for gold, predicted in seen:
            confusion_runs[gold][predicted] += 1

    mean = sum(accuracies) / len(accuracies)
    std = (sum((value - mean) ** 2 for value in accuracies) / len(accuracies)) ** 0.5
    repeat_note = f" · {repeat} 轮均值±std" if repeat > 1 else ""
    spread = f" ± {100 * std:.1f}" if repeat > 1 else ""
    print(f"Brain Role 路由({label}, 模型={MODEL}{repeat_note}): {100 * mean:.1f}%{spread}")
    print("低 recall 角色(混淆对标注 稳定度=出现轮/总轮):")

    low_recall = []
    stable_confusions = []
    for role in sorted(recall, key=lambda item: recall[item][0] / recall[item][1]):
        hits, total = recall[role]
        if hits < total:
            confusions = {name: f"{count}/{repeat}" for name, count in confusion_runs[role].most_common()}
            print(f"  {role:18} recall {hits}/{total}  误判→{confusions}")
            low_recall.append({"role": role, "recall": round(hits / total, 3), "hits": hits, "total": total})
            for predicted, count in confusion_runs[role].items():
                stable_confusions.append({"gold": role, "pred": predicted, "runs": count, "of": repeat})

    result = {
        "mode": mode,
        "repeat": repeat,
        "n": len(rows),
        "acc_mean": round(mean, 4),
        "acc_std": round(std, 4),
        "acc_runs": [round(value, 4) for value in accuracies],
        "low_recall": low_recall,
        "confusions": sorted(stable_confusions, key=lambda item: -item["runs"]),
    }
    with open(os.path.join(HERE, "score_native_result.json"), "w", encoding="utf-8") as handle:
        json.dump(result, handle, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
