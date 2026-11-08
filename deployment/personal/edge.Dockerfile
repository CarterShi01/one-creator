# syntax=docker/dockerfile:1.7

ARG NODE_IMAGE=node:24-alpine@sha256:8a32c8cf649a49915a66e81e7a609223c708d0adabf288ee3f4077d765542f85
ARG EDGE_IMAGE=nginxinc/nginx-unprivileged:1.29.4-alpine@sha256:a6c4f61f456b85b8fdf7ec7ab28cc3e299440e6fb4a9dea520e5fd8fd440025e

FROM --platform=$BUILDPLATFORM ${NODE_IMAGE} AS workspace-dependencies
WORKDIR /src/workspace
COPY cockpit/workspace/package.json cockpit/workspace/package-lock.json ./
RUN npm ci --ignore-scripts
COPY cockpit/workspace/tsconfig.json ./
COPY cockpit/workspace/src ./src

FROM --platform=$BUILDPLATFORM ${NODE_IMAGE} AS desktop-build
WORKDIR /src/desktop
COPY --from=workspace-dependencies /src/workspace /src/workspace
COPY cockpit/desktop/package.json cockpit/desktop/package-lock.json ./
RUN npm ci --ignore-scripts
COPY cockpit/frontend-core /src/frontend-core
COPY cockpit/contract /src/contract
COPY cockpit/desktop/index.html cockpit/desktop/tsconfig.json cockpit/desktop/tsconfig.app.json cockpit/desktop/tsconfig.node.json cockpit/desktop/vite.config.ts ./
COPY cockpit/desktop/src ./src
COPY cockpit/desktop/scripts/check-bundle.mjs ./scripts/check-bundle.mjs
ARG SOURCE_REVISION=unknown
ENV VITE_APP_CHANNEL=personal \
    VITE_APP_ORIGIN= \
    VITE_APP_VERSION=personal \
    VITE_API_BASE=/api \
    VITE_BUILD_REVISION=${SOURCE_REVISION} \
    VITE_OMNIGENT_WORKBENCH_URL= \
    VITE_OMNIGENT_SSO_ENABLED=0
RUN npm run build

FROM --platform=$BUILDPLATFORM ${NODE_IMAGE} AS build
WORKDIR /src/web-next
COPY cockpit/web-next/package.json cockpit/web-next/package-lock.json ./
RUN npm ci --ignore-scripts
COPY cockpit/frontend-core /src/frontend-core
COPY cockpit/contract /src/contract
COPY --from=workspace-dependencies /src/workspace /src/workspace
COPY --from=desktop-build /src/desktop /src/desktop
COPY cockpit/web-next/index.html cockpit/web-next/tsconfig.json cockpit/web-next/tsconfig.app.json cockpit/web-next/tsconfig.node.json cockpit/web-next/vite.config.ts ./
COPY cockpit/web-next/src ./src
COPY cockpit/web-next/public ./public
COPY cockpit/web-next/scripts/build-handbook.mjs ./scripts/build-handbook.mjs
COPY cockpit/gateway/src/public-surface.generated.ts /src/public-surface.generated.ts
COPY deployment/personal/generate-machine-routes.mjs /src/generate-machine-routes.mjs
RUN node /src/generate-machine-routes.mjs \
    --surface /src/public-surface.generated.ts --output /src/oc-machine-routes.conf
COPY docs/handbook /src/handbook
ARG SOURCE_REVISION=unknown
ENV VITE_APP_CHANNEL=personal \
    VITE_APP_ORIGIN= \
    VITE_APP_VERSION=personal \
    VITE_API_BASE=/api \
    VITE_BUILD_REVISION=${SOURCE_REVISION} \
    VITE_OMNIGENT_WORKBENCH_URL= \
    VITE_OMNIGENT_SSO_ENABLED=0 \
    OC_HANDBOOK_SOURCE_DIR=/src/handbook
RUN npm run build

FROM scratch AS desktop-artifact
COPY --from=desktop-build /src/desktop/dist /

FROM ${EDGE_IMAGE} AS runtime
ARG SOURCE_REVISION=unknown
LABEL org.opencontainers.image.title="ContextOctopus Personal Edge" \
      org.opencontainers.image.description="One private Cockpit web and API entry" \
      org.opencontainers.image.source="https://oc.enjoyapier.cloud" \
      org.opencontainers.image.revision="${SOURCE_REVISION}"
ENV NGINX_ENVSUBST_FILTER=^(OC_OFFICIAL_HOME_ORIGIN|OC_OMNIGENT_PUBLIC_ORIGIN)$
COPY --from=build /src/web-next/dist /usr/share/nginx/html
COPY --from=desktop-build /src/desktop/dist /usr/share/nginx/html/_oc_desktop
COPY --from=build /src/oc-machine-routes.conf /etc/nginx/oc-machine-routes.conf
COPY deployment/personal/oc-app-proxy.conf /etc/nginx/oc-app-proxy.conf
COPY deployment/personal/nginx.conf.template /etc/nginx/templates/default.conf.template
USER 101:101
EXPOSE 8080
HEALTHCHECK --interval=20s --timeout=4s --start-period=10s --retries=5 \
  CMD wget -q -T 3 -O /dev/null http://127.0.0.1:8080/healthz || exit 1
