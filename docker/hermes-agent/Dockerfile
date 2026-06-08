# One-Creator overlay — hermes-agent + Claude Code (first "hand").
# Built on the pinned upstream base (one-creator/hermes-agent:base, built from
# vendor/ by scripts/up.sh). We never edit vendored source, so CC lives here.
ARG BASE=one-creator/hermes-agent:base
FROM ${BASE}

# Base image already ships Node 22 + npm (see vendor Dockerfile). Just add CC.
USER root
RUN npm install -g @anthropic-ai/claude-code && npm cache clean --force

# GitHub CLI (`gh`) — a SHARED hand: repo-ops (PR/CI/release/issue) for whoever
# drives it (CC finishing its own loop, or the brain for cross-repo triage). One
# binary on PATH ⇒ every profile's CC + the brain can call it. Official apt repo.
RUN set -eux; \
    apt-get update; \
    apt-get install -y --no-install-recommends curl ca-certificates; \
    mkdir -p -m 755 /etc/apt/keyrings; \
    curl -fsSL https://cli.github.com/packages/githubcli-archive-keyring.gpg \
        -o /etc/apt/keyrings/githubcli-archive-keyring.gpg; \
    chmod go+r /etc/apt/keyrings/githubcli-archive-keyring.gpg; \
    echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/githubcli-archive-keyring.gpg] https://cli.github.com/packages stable main" \
        > /etc/apt/sources.list.d/github-cli.list; \
    apt-get update; \
    apt-get install -y --no-install-recommends gh; \
    apt-get clean; rm -rf /var/lib/apt/lists/*

# WorkMode shim: each Hermes profile's hand gets its OWN Claude Code config dir.
# Sets CLAUDE_CONFIG_DIR=$HERMES_HOME/claude-code at exec time; HERMES_HOME is
# per-profile (workers run `hermes -p <name>`), so architect/backend/qa/… each use
# profiles/<name>/claude-code (own plugins/.claude.json), sharing .credentials.json
# via symlink. Industry pattern (per-CLAUDE_CONFIG_DIR isolation), committed in image.
# IN-PLACE replace (real claude → claude.real, shim takes its path) so it wins under
# BOTH login and non-login shells, regardless of PATH order (Hermes terminal can use
# `bash -l -c`, which resets PATH — see tools/environments/local.py:512).
RUN set -eux; REAL="$(command -v claude)"; \
    mv "$REAL" "$REAL.real"; \
    printf '#!/usr/bin/env bash\nexec env CLAUDE_CONFIG_DIR="${HERMES_HOME:-$HOME/.hermes}/claude-code" "%s.real" "$@"\n' "$REAL" > "$REAL"; \
    chmod +x "$REAL"

# Default config dir (fallback when HERMES_HOME unset; shim derives per-profile otherwise).
# Points into the hermes-home volume so a one-time login persists and is shared with webui.
ENV CLAUDE_CONFIG_DIR=/home/hermes/.hermes/claude-code

# gh WorkMode shim — INVERSE of claude's: gh is SHARED (one GitHub identity), so it
# pins a FIXED config dir (not per-profile HERMES_HOME). All profiles' gh read the
# same gitignored hosts.yml in the hermes-home volume ⇒ one credential, never backed
# up. In-place replace so it wins under login + non-login shells (see local.py:512).
RUN set -eux; REAL="$(command -v gh)"; \
    mv "$REAL" "$REAL.real"; \
    printf '#!/usr/bin/env bash\nexec env GH_CONFIG_DIR="${GH_CONFIG_DIR:-/home/hermes/.hermes/gh}" "%s.real" "$@"\n' "$REAL" > "$REAL"; \
    chmod +x "$REAL"
ENV GH_CONFIG_DIR=/home/hermes/.hermes/gh

# ENTRYPOINT/CMD (s6 /init) inherited from base — do not override.
