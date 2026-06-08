#!/usr/bin/env bash
set -e

# bootstrap.sh — scaffolds AGENTS.md, .env.example, and a Python/FastAPI health
# endpoint into YOUR project. Adapted for monge-ai (Python text/encoding AI),
# not the upstream Next.js/Supabase/Vercel default.

PROJECT_DIR="$(pwd)"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
OMH_DIR="$(dirname "$SCRIPT_DIR")"

echo "Oh My Hermes (monge-ai) — project bootstrap"
echo "==========================================="
echo "Project: $PROJECT_DIR"
echo ""

# Guard: don't bootstrap oh-my-hermes itself
if [ "$PROJECT_DIR" = "$OMH_DIR" ]; then
  echo "[ERROR] Run bootstrap.sh from your project directory, not from oh-my-hermes."
  exit 1
fi

CREATED=0

# ── AGENTS.md ────────────────────────────────────────────────────────────────
if [ ! -f "$PROJECT_DIR/AGENTS.md" ]; then
  cat > "$PROJECT_DIR/AGENTS.md" << 'AGENTS_EOF'
# AGENTS

This file is for AI agents (Hermes, Claude Code, Codex) working in this project.

## Project Overview

TODO: Describe what this project does, who it is for, and what problem it solves.
(monge-ai: traditional-Mongolian-script text/encoding AI — Unicode shaping,
FVS/MVS, Menksoft↔Unicode, transliteration.)

## Team

Roster of Hermes role profiles working this repo (kanban assignees). One shared
brain, bound to this repo via setup-cto.sh. Roles delegate code to the hands
(Claude Code / Codex) via choose-engine.

| Role | Owns |
|---|---|
| cto | Route-only orchestrator; decides, delegates, escalates. Never writes code. |
| pm | Triages issues → kanban tickets with verifiable acceptance criteria. |
| dev | Picks top ticket → choose-engine → delegates to Claude Code/Codex → PR. |
| mongolist | Reviews text/encoding/shaping changes for Mongolian correctness; blocks on regressions. |
| security | PR security review (secrets/OWASP/deps); blocks on critical. |
| qa | Reviews PR (build/health) → plain-English founder summary. |
| ops | Deploy, monitor, notify, rollback. |

Nothing merges/deploys without explicit founder YES.

## monge-ai Product Rules (preserved from role-team)

- **传统蒙古文 ≠ 西里尔(硬门禁)**:任何供应商/模型选型,必须核实输出是**传统蒙古文**,出"样例 + 截图"才算过。见 docs/mcp-and-vendors.md。
- **形态 = 多供应商编排 + 文本规范化 + 服务端竖排渲染 + 薄 MCP,不自训模型。** 见 docs/architecture.md。竖排走服务端出图,别推前端 CSS。
- provider 接口化、可降级;规范化层是一等公民且**可测试**(对照标准蒙文语料:FVS/MVS/编码统一/位置形)。
- 输出蒙文前自查:传统(非西里尔)?标准 Unicode(非 Menksoft PUA,除非明确要求)?竖排假设清晰?
- **不碰密钥/凭证/计费/DNS/备案**;代码只读环境变量。
- 当前阶段代码**留 worktree、不 push,等创始人 review**。
- 必读:docs/architecture.md · docs/mcp-and-vendors.md · docs/roadmap-phase1.md

## Build Commands

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"      # or: pip install -r requirements.txt
ruff check .                 # lint
ruff format .                # format
pytest -q                    # tests (incl. encoding golden tests)
```

## Architecture

TODO: Describe modules, data flow, and which component owns encoding/shaping/transliteration.

## Domain Baseline (Mongolian script) — enforced by the Mongolist Agent

- Unicode Mongolian block U+1800–U+18AF (+ Supplement U+11660–U+1167F)
- Control chars: FVS1-4 (U+180B-U+180D, U+180F=FVS4), MVS U+180E; handle legacy NNBSP U+202F too
- Menksoft-PUA ↔ Unicode conversion must round-trip (document lossy cases)
- Transliteration round-trips: Traditional↔Latin (HuffmanTranslit is lossless → assert) and ↔Cyrillic
- Normalize (NFC) at I/O boundaries; never silently drop variation selectors
- Encoding golden tests must pass before merge (r12a variant-forms + WG2 N4752 + UTR#54)

## Security Baseline

- Validate all input; never trust client-provided identity/scope/permissions
- Store secrets in .env (gitignored) — never commit credentials
- No secrets in logs or error messages
- Follow OWASP Top 10

## Engine Guidance

- Complex multi-file changes, new features → Claude Code
- Quick targeted fixes, single-file changes → Codex
- Deploy, monitor, notify, schedule → Hermes
- Not sure? Tell Hermes: run choose-engine

## Monitoring

- Health endpoint: GET /health → {"status":"ok"}
- Error tracking / uptime: poll /health

## Deployment

- TODO: set your platform (HF Spaces / Modal / Fly / Docker / GPU box).
  The upstream Vercel+Supabase assumption does NOT apply — rewrite ops.md
  and the deploy/connect skills for your platform.

## Commit Conventions

- One commit per meaningful change
- Never commit .env or credentials
AGENTS_EOF
  echo "[CREATED] AGENTS.md"
  CREATED=$((CREATED + 1))
else
  echo "[SKIP]    AGENTS.md already exists"
fi

# ── .env.example ─────────────────────────────────────────────────────────────
if [ ! -f "$PROJECT_DIR/.env.example" ]; then
  cat > "$PROJECT_DIR/.env.example" << 'ENV_EOF'
# App
APP_ENV=development
APP_URL=http://localhost:8000

# Model / inference provider (fill per your sanctioned backend — do NOT use a
# subscription-OAuth shim as an automated API backend; see prior account-ban incident)
# OPENAI_API_KEY=
# ANTHROPIC_API_KEY=

# Storage / DB (set to your real stack)
# DATABASE_URL=

# Notifications (optional)
# SLACK_WEBHOOK_URL=
ENV_EOF
  echo "[CREATED] .env.example"
  CREATED=$((CREATED + 1))
else
  echo "[SKIP]    .env.example already exists"
fi

# ── Health endpoint (Python / FastAPI) ───────────────────────────────────────
HEALTH_PATH="$PROJECT_DIR/health.py"
if [ ! -f "$HEALTH_PATH" ]; then
  cat > "$HEALTH_PATH" << 'HEALTH_EOF'
"""Health endpoint for monge-ai.

Mount on your FastAPI app:  app.include_router(router)
Or run standalone:          uvicorn health:app --port 8000  ->  GET /health
"""
from datetime import datetime, timezone

from fastapi import APIRouter, FastAPI

router = APIRouter()


@router.get("/health")
def health() -> dict:
    return {"status": "ok", "timestamp": datetime.now(timezone.utc).isoformat()}


app = FastAPI()
app.include_router(router)
HEALTH_EOF
  echo "[CREATED] health.py (FastAPI GET /health)"
  CREATED=$((CREATED + 1))
else
  echo "[SKIP]    health.py already exists"
fi

# ── .gitignore guard ─────────────────────────────────────────────────────────
if [ -f "$PROJECT_DIR/.gitignore" ] && ! grep -q "^\.env$" "$PROJECT_DIR/.gitignore" 2>/dev/null; then
  printf "\n.env\n" >> "$PROJECT_DIR/.gitignore"
  echo "[UPDATED] .gitignore — added .env"
fi

echo ""
echo "Created $CREATED file(s)."
echo ""
echo "Next steps:"
echo "  1. Edit AGENTS.md — fill in Project Overview, Architecture, Deployment platform"
echo "  2. cp .env.example .env && add real values"
echo "  3. Wire health.py into your app (or run: uvicorn health:app --port 8000)"
echo "  4. Run scripts/setup-cto.sh to configure the team (creates 7 profiles + kanban + cron)"
