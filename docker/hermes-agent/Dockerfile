# One-Creator overlay — hermes-agent + Claude Code (first "hand").
# Built on the pinned upstream base (one-creator/hermes-agent:base, built from
# vendor/ by scripts/up.sh). We never edit vendored source, so CC lives here.
ARG BASE=one-creator/hermes-agent:base
FROM ${BASE}

# Base image already ships Node 22 + npm (see vendor Dockerfile). Just add CC.
USER root
RUN npm install -g @anthropic-ai/claude-code && npm cache clean --force

# CC reads its creds/config from here. Points into the hermes-home volume so a
# one-time subscription login persists across restarts and is shared with webui.
ENV CLAUDE_CONFIG_DIR=/home/hermes/.hermes/claude-code

# ENTRYPOINT/CMD (s6 /init) inherited from base — do not override.
