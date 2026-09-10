FROM node:24-bookworm-slim

ARG PLAYWRIGHT_VERSION=1.62.0-alpha-2026-07-19

ENV DEBIAN_FRONTEND=noninteractive \
    PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD=1

RUN sed -i \
      -e 's|deb.debian.org/debian|mirrors.cloud.tencent.com/debian|g' \
      -e 's|security.debian.org/debian-security|mirrors.cloud.tencent.com/debian-security|g' \
      /etc/apt/sources.list.d/debian.sources \
    && apt-get update \
    && apt-get install -y --no-install-recommends \
      ca-certificates \
      chromium \
      fonts-noto-cjk \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

# Playwright records video through its pinned ffmpeg build even when Chromium
# itself comes from Debian. Keep that small runtime in the image so a failed
# Full run can always retain evidence without relying on a mutable cache volume.
RUN npm exec --yes "playwright@${PLAYWRIGHT_VERSION}" install ffmpeg \
    && npm cache clean --force

WORKDIR /workspace/cockpit/web-next

# Source and credentials are mounted only when a run starts.  The reusable
# image contains the browser runtime, never repository data or E2E secrets.
ENTRYPOINT ["bash"]
