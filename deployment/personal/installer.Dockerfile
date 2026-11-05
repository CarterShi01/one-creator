# syntax=docker/dockerfile:1.7

ARG DOCKER_CLI_IMAGE=docker:29.1.2-cli@sha256:d525718bb067b852a3a33c49485e5f5ac412be1e6e76f7551bdc202d5a889f85
ARG COSIGN_IMAGE=ghcr.io/sigstore/cosign/cosign:v3.0.4@sha256:0b015a3557a64a751712da8a6395534160018eaaa2d969882a85a336de9adb70
ARG OC_APP_IMAGE=contextoctopus-personal-oc-app:local

FROM ${DOCKER_CLI_IMAGE} AS docker-cli
FROM ${COSIGN_IMAGE} AS cosign
FROM ${OC_APP_IMAGE} AS product-source
USER root
WORKDIR /selector
COPY deployment/product_sources.py deployment/product-source-manifest.json ./
RUN --mount=type=bind,source=.,target=/src,readonly \
      python product_sources.py --root /src --payload installer --destination /product
FROM ${OC_APP_IMAGE} AS runtime

ARG SOURCE_REVISION=unknown
LABEL org.opencontainers.image.title="ContextOctopus Personal installer" \
      org.opencontainers.image.description="Signed Personal lifecycle client with fixed Docker and Sigstore verifiers" \
      org.opencontainers.image.source="https://github.com/CarterShi01/one-creator" \
      org.opencontainers.image.revision="${SOURCE_REVISION}"

USER root
COPY --from=docker-cli /usr/local/bin/docker /usr/local/bin/docker
COPY --from=docker-cli /usr/local/libexec/docker/cli-plugins/docker-buildx /usr/local/libexec/docker/cli-plugins/docker-buildx
COPY --from=docker-cli /usr/local/libexec/docker/cli-plugins/docker-compose /usr/local/libexec/docker/cli-plugins/docker-compose
COPY --from=cosign /ko-app/cosign /usr/local/bin/cosign
COPY --from=product-source /product/ /opt/contextoctopus/

RUN docker --version \
 && docker compose version \
 && cosign version \
 && python -B -c "import deployment.contextoctopus, ops.recovery.cli"

USER 10001:10001
ENTRYPOINT ["python", "-B", "deployment/contextoctopus.py"]
