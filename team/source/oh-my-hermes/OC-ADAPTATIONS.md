# oc adaptations (fork of Salomondiei08/oh-my-hermes)

Vendored from https://github.com/Salomondiei08/oh-my-hermes (MIT, `main`), `.git` removed → tracked in one-creator. Changes vs upstream:

- **Added `agents/mongolist.md`** — traditional-Mongolian-script domain reviewer (Unicode shaping / FVS-MVS / Menksoft↔Unicode / transliteration), blocks merges on encoding regressions; reports to CTO. Mirrors `security.md` shape.
- **`scripts/setup-cto.sh`** — `mongolist` added to the prereq check + profile-create loop + role-inject loop (now 7 profiles: cto/pm/dev/qa/ops/security/mongolist).
- **`scripts/verify.sh` + `scripts/uninstall.sh`** — `mongolist` added to agent/profile lists.
- **`workflows/cto-loop.md`** — Mongolist encoding-review gate inserted between Dev's PR and Security (fires only when a PR touches text/encoding/shaping/transliteration); Agents table row added.
- **`scripts/bootstrap.sh`** — python-ized: AGENTS.md (pip/ruff/pytest + Mongolian domain baseline), `.env.example` (Python, no Supabase), health endpoint → `health.py` (FastAPI `GET /health`) instead of Next.js route.

## Not yet adapted (do when you pick a platform)
- `agents/ops.md`, `skills/deploy-to-vercel.md`, `skills/connect-supabase.md`, `skills/setup-monitoring.md` are still **Vercel/Supabase-specific**. Rewrite for monge-ai's deploy target (HF Spaces / Modal / Fly / Docker) before relying on the ops/deploy lanes. The code loop (triage→dev→mongolist→security→qa→approval→merge) works without this.
- Optional: add `skills/encoding-review.md` + a `tools/validate_shaping.py` (mongol_code round-trip + HuffmanTranslit lossless assert + r12a golden diff) so the Mongolist gate runs deterministic CI checks.

## Models / safety
- No model wiring in this pack (model = each Hermes profile's default). To set per-role models, do it on the profiles after `setup-cto.sh`. **Do NOT add an OAuth/API-key shim** as an automated backend (prior account-ban incident).

## Run (once CC login / Hermes backend is ready)
```bash
bash install.sh                       # copy skills/workflows/agents → ~/.hermes/
cd /path/to/monge-ai && bash <thisdir>/scripts/bootstrap.sh   # scaffold AGENTS.md/.env/health.py
export GITHUB_TOKEN=... GITHUB_USERNAME=... GITHUB_REPO=<owner>/monge-ai
bash <thisdir>/scripts/setup-cto.sh   # create 7 profiles + kanban + cron
bash <thisdir>/scripts/verify.sh      # check everything landed
# Hermes: hermes profile use cto; /goal Manage monge-ai as CTO … never ship without YES
```
See `../../docs/hermes-team-playbook.md` for the full plan.
