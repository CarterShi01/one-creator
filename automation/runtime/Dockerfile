ARG PYTHON_IMAGE=python:3.12.12-slim-bookworm@sha256:593bd06efe90efa80dc4eee3948be7c0fde4134606dd40d8dd8dbcade98e669c
ARG UV_IMAGE=oc.enjoyapier.cloud/contextoctopus/mirror/uv@sha256:4de5495181a281bc744845b9579acf7b221d6791f99bcc211b9ec13f417c2853
FROM ${UV_IMAGE} AS uv
FROM ${PYTHON_IMAGE} AS product-source

ARG CONTEXTURE_SOURCE=vendor/contexture/contexture
WORKDIR /selector
COPY deployment/product_sources.py deployment/product-source-manifest.json ./
RUN --mount=type=bind,source=.,target=/src,readonly \
    python product_sources.py \
      --root /src \
      --payload oc-app \
      --destination /product \
      --contexture-source /src/${CONTEXTURE_SOURCE}

FROM ${PYTHON_IMAGE}

ARG SOURCE_REVISION=unknown
LABEL org.opencontainers.image.title="ContextOctopus Personal Automation" \
      org.opencontainers.image.description="Private Prefect server and OC automation worker" \
      org.opencontainers.image.source="https://oc.enjoyapier.cloud" \
      org.opencontainers.image.revision="${SOURCE_REVISION}"
COPY --from=uv /uv /usr/local/bin/uv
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
       rfc8785==0.1.4 \
       'pywebpush>=2.5,<3' \
      PyYAML==6.0.3 \
      'jsonschema>=4.18,<5'

WORKDIR /one-creator
COPY --from=product-source /product/ /one-creator/
