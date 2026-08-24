# One-Creator overlay — hermes-agent + Claude Code (first "hand").
# Built on the pinned upstream base (one-creator/hermes-agent:base, built from
# vendor/ by the current deployment entry). We never edit vendored source, so
# the Provider overlay lives here rather than in the upstream checkout.
ARG BASE=one-creator/hermes-agent:base
FROM ${BASE}

# Base image already ships Node 22 + npm (see vendor Dockerfile). Just add CC.
USER root
RUN npm install -g @anthropic-ai/claude-code && npm cache clean --force

# Backlog.md 是 OC App WorkExecution 的 Card 介质适配器。当前这个构建产物也被
# oc-app/cockpit-backend/otel-ingest 复用，所以必须携带该二进制。这是镜像打包复用，
# 不表示 Hermes Agent Provider 拥有 Backlog 或 OC App authority。
#
# ⚠️ **+97MB**:npm 包本体只有 44K(零依赖 launcher),真正的东西是
#    `backlog.md-<platform>-<arch>/backlog` 那个静态二进制。这是 ADR 0110 §8 记的那笔账。
#    装完不需要 Node **运行时**(launcher 只在 npm 安装期挑平台);`backlog` 直接上 PATH,
#    `backlog_backend.binary()` 经 `shutil.which` 就能找到,不必设 `OC_BACKLOG_BIN`。
# 版本钉死:解析契约归我们了(直接解析 markdown),上游改 frontmatter 形状我们会**静默读错**。
#    升级前跑 `backlog_backend.reconcile()` 对账(直接解析 vs --json 零漂移)。
RUN npm install -g backlog.md@1.50.1 && npm cache clean --force \
    && backlog --version

# GitHub CLI (`gh`) — shared runtime tooling for whichever explicitly authorized
# Hand/Brain process uses this packaging image. Presence on PATH grants no OC authority.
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

# ADR-0044: lark-oapi — required by the native Feishu platform adapter
# (vendor gateway/platforms/feishu.py: WS long-connection + im/v1). Base image
# ships it as an OPTIONAL dep that isn't installed, so the adapter logs
# "lark-oapi not installed / No adapter available for feishu" without this. Bake
# it into the venv so native Feishu survives --force-recreate (verified 2026-06-23).
RUN uv pip install --python /opt/hermes/.venv/bin/python --no-cache lark-oapi

# ADR-0044 内容抽取(信息交互官内容素材分支):
#   trafilatura = 公众号/文章正文抽取;yt-dlp = 短视频(抖音/B站)解析直链+抽音轨(ASR stage①,需 ffmpeg=base已有)。
#   云 ASR(stage②)的 key 走运行时 OC_TRANSCRIBE_CMD/transcribe.sh(创始人配),不入镜像。
RUN uv pip install --python /opt/hermes/.venv/bin/python --no-cache trafilatura yt-dlp

# OC App shares Hermes' Python environment, but its protocol and validation
# dependencies are our direct runtime contract (pyproject.toml/uv.lock).
# OC App and the separately mounted Contexture framework both use MCP 2.  The
# framework source is mounted at runtime by docker-compose (rather than being
# assumed to exist in the base image); pin the tested protocol major window in
# the OC overlay so a rebuild cannot silently drift to an unreviewed major.
RUN uv pip install --python /opt/hermes/.venv/bin/python --no-cache \
    'mcp>=2,<3' 'jsonschema>=4' \
    && /opt/hermes/.venv/bin/python -c \
       'import importlib.metadata as m; print("mcp=" + m.version("mcp"))'

# ENTRYPOINT/CMD (s6 /init) inherited from base — do not override.
