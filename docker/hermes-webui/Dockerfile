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

# Same volume-backed config dir as the agent (hermes-home is shared) → one login
# serves both containers.
ENV CLAUDE_CONFIG_DIR=/home/hermeswebui/.hermes/claude-code

# CMD (/hermeswebui_init.bash) inherited from base — do not override.
