#!/usr/bin/env python3
"""ADR 0016 — evolve the team's ROUTING SURFACE (profile descriptions) with native darwinian-evolver.

Instead of hand-tuning a router prompt, we hand optimization to Hermes's native optimizer
(`optional-skills/research/darwinian-evolver`, a thin wrapper over Imbue's darwinian_evolver, GEPA-
style). The thing being evolved = the roster of profile descriptions (the surface native
kanban_decompose routes on). Fitness = routing accuracy on our labeled probe set. The winner's
descriptions get written back to roster `does/owns` → regenerate profiles → native routing improves.

Install the upstream evolver once (no Hermes container needed — only python + the proxy). uv is
cleanest (one curl, no root):  curl -LsSf https://astral.sh/uv/install.sh | sh
    DE=~/.cache/darwinian-evolver
    mkdir -p "$DE" && cd "$DE"
    [ -d darwinian_evolver ] || git clone --depth 1 https://github.com/imbue-ai/darwinian_evolver.git
    cd darwinian_evolver && uv sync

Run (model goes through OUR cli-proxy-api — legal metered/LKEAP channel, NOT OAuth):
    OC_PROXY_BASE=http://127.0.0.1:8317/v1 EVOLVER_MODEL=tc-code OC_ROUTER_LLM_KEY=local-router-key \
      uv run --with pyyaml python <repo>/team/eval/adapters/evolve_desc.py \
        --num_iterations 5 --num_parents_per_iteration 3 --output_dir /tmp/evolve_desc
"""
from __future__ import annotations

import argparse, csv, glob, json, os, re
import urllib.request

import yaml
from openai import OpenAI

# Upstream (AGPL — invoked here as a user-owned driver per the skill's guidance).
from darwinian_evolver.evolve_problem_loop import EvolveProblemLoop
from darwinian_evolver.learning_log_view import EmptyLearningLogView
from darwinian_evolver.problem import (
    EvaluationFailureCase, EvaluationResult, Evaluator, Mutator, Organism, Problem,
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


class RouteFailure(EvaluationFailureCase):
    # base only has data_point_id + failure_type; add the context the mutator needs to fix descriptions.
    task: str
    expected: str
    actual: str


class RosterEvaluator(Evaluator):
    def evaluate(self, organism: RosterOrganism) -> EvaluationResult:
        ok, fails = 0, []
        for i, (task, gold) in enumerate(PROBES):
            got = organism.run(task)
            if got == gold:
                ok += 1
            elif not got.startswith("<LLM_ERROR"):
                fails.append(RouteFailure(data_point_id=f"p{i}", failure_type=f"{gold}->{got}",
                                          task=task, expected=gold, actual=got))
        return EvaluationResult(score=ok / len(PROBES),
                                trainable_failure_cases=fails[:24],
                                holdout_failure_cases=fails[24:36],
                                is_viable=True)


class RosterMutator(Mutator):
    def mutate(self, organism, failure_cases, learning_log_entries):
        fl = "\n".join(f"- 「{f.task}」 应:{f.expected} 实际被误判成:{f.actual}" for f in failure_cases[:12])
        prompt = ("下面是看板分派花名册(profile: 描述),分派器按描述把任务路由给角色。这些任务被【路由错了】。"
                  "重写花名册里相关角色的【描述】,把边界写得更清晰、互斥(尤其易混淆的角色对,如 gtm 那几个、"
                  "architect/researcher、dev/pm),让分派器路由对。只输出新花名册(每行一个 'profile: 描述'),别的都不要。"
                  f"\n\n当前花名册:\n{organism.roster_text}\n\n路由错的:\n{fl}")
        try:
            r = _client().chat.completions.create(model=MODEL, temperature=0.6, max_tokens=2000,
                                                  messages=[{"role": "user", "content": prompt}])
            new = (r.choices[0].message.content or "").strip()
            return [RosterOrganism(roster_text=new)] if new and ":" in new else []
        except Exception:
            return []


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--output_dir", default="/tmp/evolve_desc")
    ap.add_argument("--num_iterations", type=int, default=5)
    ap.add_argument("--num_parents_per_iteration", type=int, default=3)
    ap.add_argument("--mutator_concurrency", type=int, default=4)
    ap.add_argument("--evaluator_concurrency", type=int, default=4)
    args = ap.parse_args()
    os.makedirs(args.output_dir, exist_ok=True)

    seed = RosterOrganism(roster_text=_seed_roster())
    problem = Problem(initial_organism=seed, evaluator=RosterEvaluator(), mutators=[RosterMutator()])
    loop = EvolveProblemLoop(
        problem=problem,
        learning_log_view_type=(EmptyLearningLogView, {}),
        num_parents_per_iteration=args.num_parents_per_iteration,
        mutator_concurrency=args.mutator_concurrency,
        evaluator_concurrency=args.evaluator_concurrency,
    )
    best = None
    for snap in loop.run(num_iterations=args.num_iterations):
        org, res = snap.best_organism_result
        print(f"  iter {snap.iteration}: pop={snap.population_size}  best_score={res.score:.3f}  "
              f"(seed was {len(PROBES)} 题)")
        best = (org, res)
    if best:
        org, res = best
        out = os.path.join(args.output_dir, "best_roster.txt")
        open(out, "w", encoding="utf-8").write(org.roster_text)
        print(f"\n★ 最高分花名册 score={res.score:.3f}({round(res.score*len(PROBES))}/{len(PROBES)}) → {out}")
        print("把更互斥的描述写回 roster does/owns → 重跑 gen-profiles + install-team → 原生路由用新描述。")


if __name__ == "__main__":
    main()
