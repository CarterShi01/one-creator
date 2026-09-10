FROM node:24-bookworm-slim

ENV DEBIAN_FRONTEND=noninteractive \
    PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
      ca-certificates \
      chromium \
      fonts-noto-cjk \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /workspace/cockpit/web-next

# Source and credentials are mounted only when a run starts.  The reusable
# image contains the browser runtime, never repository data or E2E secrets.
ENTRYPOINT ["bash"]
