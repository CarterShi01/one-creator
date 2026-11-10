# OC App owns this runtime image. It deliberately does not inherit the Hermes
# provider image: application dependencies come from the repository lock.
FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.8.13 /uv /usr/local/bin/uv
RUN apt-get update \
  && apt-get install -y --no-install-recommends ca-certificates git \
  && rm -rf /var/lib/apt/lists/* \
  && uv pip install --system --no-cache \
       mcp==2.0.0 \
       pydantic==2.13.4 \
       PyYAML==6.0.3 \
       'cryptography>=43,<51' \
       'pywebpush>=2.5,<3' \
      'jsonschema>=4.18,<5' \
       uvicorn==0.52.4 \
       'git+https://github.com/microsoft/SkillOpt.git@db46cd9ae7ce12f1dbd73c945185816aa738751d'

WORKDIR /one-creator
