FROM one-creator/hermes-agent:cc

USER root
COPY --from=ghcr.io/astral-sh/uv:0.8.13 /uv /usr/local/bin/uv
RUN uv pip install --python /opt/hermes/.venv/bin/python --no-cache \
      prefect==3.8.3 kanboard==1.1.8

