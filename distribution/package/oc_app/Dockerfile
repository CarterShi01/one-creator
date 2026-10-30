# OC App owns this runtime image. It deliberately does not inherit the Hermes
# provider image: application dependencies come from the repository lock.
FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.8.13 /uv /usr/local/bin/uv
RUN apt-get update \
  && apt-get install -y --no-install-recommends ca-certificates git \
  && rm -rf /var/lib/apt/lists/* \
  && uv pip install --system --no-cache \
       kanboard==1.1.8 \
       mcp==2.0.0 \
       prefect==3.8.3 \
       fastapi==0.139.0 \
       sqlalchemy==2.0.52 \
       pydantic==2.13.4 \
       PyYAML==6.0.3 \
       'cryptography>=43,<51' \
       'pywebpush>=2.5,<3' \
      'jsonschema>=4.18,<5' \
       uvicorn==0.52.4 \
       'git+https://github.com/microsoft/SkillOpt.git@db46cd9ae7ce12f1dbd73c945185816aa738751d'

WORKDIR /one-creator

# Task Session control uses Omnigent's official auth_tokens.json
# lock/refresh implementation.  Application source remains bind-mounted, but
# this pinned provider dependency must be present before the Host starts.
COPY vendor/omnigent/omnigent /one-creator/vendor/omnigent/omnigent
