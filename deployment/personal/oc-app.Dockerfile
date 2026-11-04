# syntax=docker/dockerfile:1.7

# The Personal artifact is intentionally separate from the operator/dev image.
# The tag is retained for human review and the digest is the actual authority.
ARG PYTHON_IMAGE=python:3.12.12-slim-bookworm@sha256:593bd06efe90efa80dc4eee3948be7c0fde4134606dd40d8dd8dbcade98e669c

FROM ${PYTHON_IMAGE} AS dependencies
ARG PIP_INDEX_URL=https://pypi.org/simple
COPY deployment/personal/requirements.lock /tmp/requirements.lock
RUN python -m pip install \
      --disable-pip-version-check \
      --no-cache-dir \
      --only-binary=:all: \
      --require-hashes \
      --prefix=/opt/python \
      --requirement /tmp/requirements.lock

FROM ${PYTHON_IMAGE} AS runtime
ARG CONTEXTURE_SOURCE=.gen/build-sources/contexture-34bd615ca967969a
ARG SOURCE_REVISION=unknown

LABEL org.opencontainers.image.title="ContextOctopus Personal OC App" \
      org.opencontainers.image.description="Private Project, Work, Experts and MCP authority" \
      org.opencontainers.image.source="https://github.com/CarterShi01/one-creator" \
      org.opencontainers.image.revision="${SOURCE_REVISION}"

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/opt/python/lib/python3.12/site-packages:/opt/contextoctopus \
    OC_RUNTIME_PROFILE=personal \
    OC_APP_HOST=0.0.0.0 \
    OC_APP_PORT=8932 \
    OC_STORAGE_ROOT=/var/lib/contextoctopus/storage \
    CONTEXTOCTOPUS_INSTANCE_ROOT=/var/lib/contextoctopus \
    CONTEXTOCTOPUS_CONFIG_ROOT=/var/lib/contextoctopus/config

COPY --from=dependencies /opt/python /opt/python
WORKDIR /opt/contextoctopus

# Reviewed OC-owned runtime roots.  No repository bind mount and no Hermes,
# Prefect, Omnigent SDK or SkillOpt SDK source enters this artifact.
COPY oc_app ./oc_app
COPY automation ./automation
COPY hands ./hands
COPY storage ./storage
COPY substrate ./substrate
COPY deployment/__init__.py ./deployment/__init__.py
COPY deployment/*.py ./deployment/
COPY distribution/__init__.py ./distribution/__init__.py
COPY distribution/bundle ./distribution/bundle
COPY distribution/cli ./distribution/cli
COPY docs/reference/team-sources/sources.yaml ./docs/reference/team-sources/sources.yaml
COPY ${CONTEXTURE_SOURCE}/contexture ./contexture

RUN addgroup --gid 10001 contextoctopus \
 && adduser --uid 10001 --gid 10001 --disabled-password --gecos "" contextoctopus \
 && install -d -o 10001 -g 10001 -m 0755 /var/lib/contextoctopus \
 && install -d -o 10001 -g 10001 -m 0700 \
      /var/lib/contextoctopus/config \
      /var/lib/contextoctopus/storage

USER 10001:10001
EXPOSE 8932
HEALTHCHECK --interval=20s --timeout=4s --start-period=15s --retries=5 \
  CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8932/health/live', timeout=3).read()"]
ENTRYPOINT ["python", "-m", "oc_app.hosts.service.main"]
