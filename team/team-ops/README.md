# Team mechanical operations

<!-- design-ref: team -->
> 🧭 架构/现状见 [`docs/design/1-citizens/team.md`](../../docs/design/1-citizens/team.md)。**本文只讲怎么跑。**

`team-ops/` is Team's deterministic contract boundary. It validates declarations,
schema coverage, documentation drift, and orchestration blocks; it does not decide
how the team should evolve.

```bash
python3 team/team-ops/validate.py
python3 team/team-ops/check_doc_drift.py
python3 team/team-ops/selftest_schema_coverage.py
python3 team/team-ops/validate_orchestration.py
bash team/team-ops/selftest_contracts.sh
```

Read models live in `team/views/`. Team design, routing evaluation, lifecycle tools,
and the published `team-ops-mcp` implementation live in `team/governance/`.
