# Runner owns its execution image. It talks to Hermes through the provider API
# and therefore does not inherit the Hermes resident-agent filesystem or tools.
FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.8.13 /uv /usr/local/bin/uv
RUN apt-get update \
  && apt-get install -y --no-install-recommends ca-certificates git \
  && rm -rf /var/lib/apt/lists/* \
  && uv pip install --system --no-cache \
       prefect==3.8.3 \
       pydantic==2.13.4 \
       PyYAML==6.0.3

WORKDIR /one-creator
