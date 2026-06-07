# One-Creator overlay — hermes-webui + Node + Claude Code (first "hand").
# The webui runs the agent IN-PROCESS, and terminal-tool commands execute in
# THIS container (upstream #681) — so CC must live here too. The webui base
# (python:3.12-slim) has no Node, so we install Node 22 + CC.
ARG BASE=one-creator/hermes-webui:base
FROM ${BASE}

USER root
RUN curl -fsSL https://deb.nodesource.com/setup_22.x | bash - \
    && apt-get install -y --no-install-recommends nodejs \
    && npm install -g @anthropic-ai/claude-code \
    && npm cache clean --force \
    && apt-get clean && rm -rf /var/lib/apt/lists/*

# WorkMode shim (same as agent overlay): each Hermes profile's hand gets its own
# Claude Code config dir via CLAUDE_CONFIG_DIR=$HERMES_HOME/claude-code at exec time.
# IN-PLACE replace (real claude → claude.real, shim takes its path) so it wins under
# BOTH login and non-login shells, regardless of PATH order (see local.py:512).
RUN set -eux; REAL="$(command -v claude)"; \
    mv "$REAL" "$REAL.real"; \
    printf '#!/usr/bin/env bash\nexec env CLAUDE_CONFIG_DIR="${HERMES_HOME:-$HOME/.hermes}/claude-code" "%s.real" "$@"\n' "$REAL" > "$REAL"; \
    chmod +x "$REAL"

# Default config dir (fallback when HERMES_HOME unset; shim derives per-profile otherwise).
# Same volume-backed dir as the agent (hermes-home shared) → one login serves both.
ENV CLAUDE_CONFIG_DIR=/home/hermeswebui/.hermes/claude-code

# CMD (/hermeswebui_init.bash) inherited from base — do not override.
