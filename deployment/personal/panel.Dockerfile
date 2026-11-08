# syntax=docker/dockerfile:1.7

ARG NODE_IMAGE=node:24-alpine@sha256:8a32c8cf649a49915a66e81e7a609223c708d0adabf288ee3f4077d765542f85

FROM --platform=$BUILDPLATFORM ${NODE_IMAGE} AS build
WORKDIR /src
COPY cockpit/panel/package.json cockpit/panel/package-lock.json ./panel/
RUN cd panel && npm ci --ignore-scripts
COPY cockpit/contract ./contract
COPY cockpit/shared ./shared
COPY cockpit/panel/tsconfig.json ./panel/
COPY cockpit/panel/src ./panel/src
COPY cockpit/panel/resources/role-map ./panel/resources/role-map
RUN cd panel && npm run build

FROM ${NODE_IMAGE} AS runtime
ARG SOURCE_REVISION=unknown
LABEL org.opencontainers.image.title="ContextOctopus Personal Panel" \
      org.opencontainers.image.description="Private Cockpit API and identity handoff verifier" \
      org.opencontainers.image.source="https://oc.enjoyapier.cloud" \
      org.opencontainers.image.revision="${SOURCE_REVISION}"
WORKDIR /app
ENV NODE_ENV=production \
    OC_PANEL_HOST=0.0.0.0 \
    OC_PANEL_PORT=8787
COPY --from=build /src/panel/dist ./dist
COPY --from=build /src/panel/resources/role-map ./resources/role-map
USER node
EXPOSE 8787
HEALTHCHECK --interval=20s --timeout=4s --start-period=10s --retries=5 \
  CMD node -e "fetch('http://127.0.0.1:8787/api/health').then(r=>process.exit(r.ok?0:1)).catch(()=>process.exit(1))"
ENTRYPOINT ["node", "dist/panel/src/server.js"]
