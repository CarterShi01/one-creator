FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.8.13 /uv /usr/local/bin/uv
RUN apt-get update \
  && apt-get install -y --no-install-recommends ca-certificates git \
  && rm -rf /var/lib/apt/lists/* \
  && uv pip install --system --no-cache \
       prefect==3.8.3 \
       fastapi==0.139.0 \
       sqlalchemy==2.0.52 \
       kanboard==1.1.8 \
       httpx==0.28.1 \
       httpx2==2.12.0 \
       mcp==2.1.1 \
       mcp-types==2.1.1 \
       pydantic==2.13.4 \
       'pywebpush>=2.5,<3' \
      PyYAML==6.0.3 \
      'jsonschema>=4.18,<5'

WORKDIR /one-creator
COPY automation /one-creator/automation
COPY oc_app /one-creator/oc_app
COPY hands /one-creator/hands
COPY storage /one-creator/storage
COPY substrate /one-creator/substrate
# Reuse Omnigent's official auth_tokens.json locking and refresh protocol;
# the workload adapter does not maintain a second OAuth implementation.
COPY vendor/omnigent/omnigent /one-creator/vendor/omnigent/omnigent
