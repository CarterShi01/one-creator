#!/usr/bin/env python3
"""ADR 0016 — evolve the team's ROUTING SURFACE (profile descriptions) with native darwinian-evolver.

Instead of hand-tuning a router prompt, we hand optimization to Hermes's native optimizer
(`optional-skills/research/darwinian-evolver`, a thin wrapper over Imbue's darwinian_evolver, GEPA-
style). The thing being evolved = the roster of profile descriptions (the surface native
kanban_decompose routes on). Fitness = routing accuracy on our labeled probe set. The winner's
descriptions get written back to roster `does/owns` → regenerate profiles → native routing improves.

Install the upstream evolver once (no Hermes container needed — only python/uv/git + the proxy).
HERMES_HOME is now one-creator/hermes-home (cache lives under it; any writable dir also works):
    DE=${HERMES_HOME:-~/.hermes}/cache/darwinian-evolver
    mkdir -p "$DE" && cd "$DE"
    [ -d darwinian_evolver ] || git clone --depth 1 https://github.com/imbue-ai/darwinian_evolver.git
    cd darwinian_evolver && uv sync

Run (model goes through OUR cli-proxy-api — legal metered/LKEAP channel, NOT OAuth):
    cd "${HERMES_HOME:-~/.hermes}/cache/darwinian-evolver/darwinian_evolver"
    OPENROUTER_API_KEY=local-router-key \
    OC_PROXY_BASE=http://127.0.0.1:8317/v1 EVOLVER_MODEL=brain-model \
    uv run --with openai python /one-creator/team/eval/adapters/evolve_desc.py \
        --num_iterations 10 --num_parents_per_iteration 3 --output_dir /tmp/evolve_desc
"""
from __future__ import annotations

import csv, json, os, re, sys, glob
import urllib.request

import yaml
from openai import OpenAI

# Upstream (AGPL — invoked here as a user-owned driver per the skill's guidance).
from darwinian_evolver.cli_common import (
    build_hyperparameter_config_from_args, register_hyperparameter_args,
    parse_learning_log_view_type,
)
from darwinian_evolver.evolve_problem_loop import EvolveProblemLoop
from darwinian_evolver.problem import (
    EvaluationResult, EvaluationFailureCase, Evaluator, Mutator, Organism, Problem,
)

TEAM = "/one-creator/team" if os.path.isdir("/one-creator/team") else \
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
GEN = os.path.join(TEAM, ".gen", "profiles")
PROBE = os.environ.get("OC_PROBE", os.path.join(TEAM, "eval", "probe-200.csv"))
PROXY = os.environ.get("OC_PROXY_BASE", "http://127.0.0.1:8317/v1").rstrip("/")
MODEL = os.environ.get("EVOLVER_MODEL", "brain-model")
KEY = os.environ.get("OC_ROUTER_LLM_KEY", "local-router-key")

PROBES = [(r["task"].strip(), r["expected_role"].strip())
          for r in csv.DictReader(open(PROBE, encoding="utf-8")) if r.get("task", "").strip()]


def _seed_roster():
    """Initial organism = current generated profile descriptions, as one editable roster text."""
    lines = []
    for p in sorted(glob.glob(os.path.join(GEN, "*", "profile.yaml"))):
        d = yaml.safe_load(open(p, encoding="utf-8")) or {}
        if d.get("name"):
            lines.append(f"{d['name']}: {d.get('description', '')}")
    return "\n".join(lines)


def _client():
    return OpenAI(api_key=KEY, base_url=PROXY)


def _route(task, roster_text):
    sysp = ("你是 Hermes 看板分派器。把任务匹配到最该 OWN 它的 profile 名,没合适的输出 cto。"
            "只输出一个 profile 名。\n\n花名册:\n" + roster_text)
    try:
        r = _client().chat.completions.create(model=MODEL, temperature=0, max_tokens=12,
                                              messages=[{"role": "system", "content": sysp},
                                                        {"role": "user", "content": task}])
        return re.sub(r"[^a-z-]", "", (r.choices[0].message.content or "").strip().lower()) or "cto"
    except Exception as e:
        return f"<LLM_ERROR:{e}>"


class RosterOrganism(Organism):
    roster_text: str

    def run(self, task):  # noqa: D401
        return _route(task, self.roster_text)


class RosterEvaluator(Evaluator):
    def evaluate(self, organism: RosterOrganism) -> EvaluationResult:
        ok, fails = 0, []
        for task, gold in PROBES:
            got = organism.run(task)
            if got == gold:
                ok += 1
            elif not got.startswith("<LLM_ERROR"):
                fails.append(EvaluationFailureCase(
                    input=task, expected=gold, actual=got,
                    note=f"应路由到 {gold},实际 {got}"))
        # split visible/holdout to detect overfitting
        return EvaluationResult(score=ok / len(PROBES),
                                trainable_failure_cases=fails[:20],
                                holdout_failure_cases=fails[20:30],
                                is_viable=True)


class RosterMutator(Mutator):
    def mutate(self, organism, failure_cases, learning_log_entries):
        fl = "\n".join(f"- 「{f.input}」 应:{f.expected} 实际:{f.actual}" for f in failure_cases[:12])
        prompt = ("下面是一个看板分派花名册(profile: 描述),分派器按描述把任务路由给角色。"
                  "这些任务被【路由错了】。请重写花名册里相关角色的【描述】,把边界写更清晰、"
                  "互斥(尤其易混淆的角色对),让分派器能路由对。只输出新花名册(同样 profile: 描述 每行一个),"
                  f"别的字都不要。\n\n当前花名册:\n{organism.roster_text}\n\n路由错的:\n{fl}")
        try:
            r = _client().chat.completions.create(model=MODEL, temperature=0.6, max_tokens=2000,
                                                  messages=[{"role": "user", "content": prompt}])
            new = (r.choices[0].message.content or "").strip()
            return [RosterOrganism(roster_text=new)] if new and ":" in new else []
        except Exception:
            return []


def main():
    ap = __import__("argparse").ArgumentParser()
    ap.add_argument("--output_dir", default="/tmp/evolve_desc")
    ap.add_argument("--num_iterations", type=int, default=5)   # ← 不是 hyperparam,传给 loop.run()
    register_hyperparameter_args(ap)
    args = ap.parse_args()
    hp = build_hyperparameter_config_from_args(args)
    seed = RosterOrganism(roster_text=_seed_roster())
    problem = Problem(initial_organism=seed, evaluator=RosterEvaluator(), mutators=[RosterMutator()])
    loop = EvolveProblemLoop(problem=problem, hyperparameter_config=hp, output_dir=args.output_dir)
    best = None
    for snap in loop.run(num_iterations=args.num_iterations):
        best = snap
    print(f"进化完成 → {args.output_dir}/snapshots/。用 show_snapshot.py 看最高分花名册,"
          f"把胜出的描述写回 roster does/owns → 重跑 gen-profiles → 原生路由即用新描述。")


if __name__ == "__main__":
    main()
