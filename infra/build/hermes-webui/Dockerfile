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

# GitHub CLI (`gh`) — SHARED hand (repo-ops: PR/CI/release/issue), same as agent
# overlay. One binary on PATH ⇒ every profile's CC + the brain can call it.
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

# gh WorkMode shim — SHARED (one GitHub identity): pins a FIXED config dir. Same
# hermes-home volume as the agent, so the SAME gitignored hosts.yml serves both
# containers (agent sees it at /home/hermes/.hermes/gh, webui at /home/hermeswebui/.hermes/gh).
RUN set -eux; REAL="$(command -v gh)"; \
    mv "$REAL" "$REAL.real"; \
    printf '#!/usr/bin/env bash\nexec env GH_CONFIG_DIR="${GH_CONFIG_DIR:-/home/hermeswebui/.hermes/gh}" "%s.real" "$@"\n' "$REAL" > "$REAL"; \
    chmod +x "$REAL"
ENV GH_CONFIG_DIR=/home/hermeswebui/.hermes/gh

# Cache-bust root-fix (kept LAST so it never invalidates the costly node/gh layers
# above). Static is served `?v=<WEBUI_VERSION>` with immutable 1y cache (routes.py
# _serve_static). The base image has no .git/_version.py → version detection returns
# the CONSTANT "unknown" → ?v=unknown never changes → edited team.js/style.css stay
# cached forever (the "must hard-refresh after every deploy" bug). Stamp a per-build
# version into api/_version.py (the designed fallback): this RUN re-executes whenever
# the base image changes (static changed → base rebuilt → FROM digest changes → cache
# miss → fresh timestamp), so ?v= flips and the immutable cache busts exactly when
# content changed; stays cached (same version) when nothing changed.
RUN set -eux; APIDIR="$(python3 -c 'import api,os;print(os.path.dirname(api.__file__))')"; \
    printf "__version__ = 'oc-%s'\n" "$(date +%Y%m%d%H%M%S)" > "$APIDIR/_version.py"

# CMD (/hermeswebui_init.bash) inherited from base — do not override.
