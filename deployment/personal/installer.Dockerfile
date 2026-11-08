# syntax=docker/dockerfile:1.7

ARG DOCKER_CLI_IMAGE=docker:29.1.2-cli@sha256:d525718bb067b852a3a33c49485e5f5ac412be1e6e76f7551bdc202d5a889f85
ARG OC_APP_IMAGE=contextoctopus-personal-oc-app:local

FROM ${DOCKER_CLI_IMAGE} AS docker-cli
FROM ${OC_APP_IMAGE} AS product-source
USER root
WORKDIR /selector
COPY deployment/product_sources.py deployment/product-source-manifest.json ./
RUN --mount=type=bind,source=.,target=/src,readonly \
      python product_sources.py --root /src --payload installer --destination /product
FROM ${OC_APP_IMAGE} AS runtime

ARG SOURCE_REVISION=unknown
LABEL org.opencontainers.image.title="ContextOctopus Personal installer" \
      org.opencontainers.image.description="Signed Personal lifecycle client with the pinned ContextOctopus release key" \
      org.opencontainers.image.source="https://oc.enjoyapier.cloud" \
      org.opencontainers.image.revision="${SOURCE_REVISION}"

USER root
COPY --from=docker-cli /usr/local/bin/docker /usr/local/bin/docker
COPY --from=docker-cli /usr/local/libexec/docker/cli-plugins/docker-buildx /usr/local/libexec/docker/cli-plugins/docker-buildx
COPY --from=docker-cli /usr/local/libexec/docker/cli-plugins/docker-compose /usr/local/libexec/docker/cli-plugins/docker-compose
# Existing-server installs intentionally use /opt/contextoctopus as the host
# instance root. Keep the lifecycle client at a distinct immutable path so the
# required bind mount cannot hide its own entrypoint and imported modules.
COPY --from=product-source /opt/contextoctopus/ /opt/contextoctopus-installer/
COPY --from=product-source /product/ /opt/contextoctopus-installer/

ENV PYTHONPATH=/opt/python/lib/python3.12/site-packages:/opt/contextoctopus-installer
WORKDIR /opt/contextoctopus-installer

RUN docker --version \
 && docker compose version \
 && python -B -c "import deployment.contextoctopus, ops.recovery.cli"

USER 10001:10001
ENTRYPOINT ["python", "-B", "/opt/contextoctopus-installer/deployment/contextoctopus.py"]
