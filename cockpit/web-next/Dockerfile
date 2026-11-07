# syntax=docker/dockerfile:1
FROM node:24-alpine AS build
WORKDIR /src/web-next

COPY workspace/package.json workspace/package-lock.json /src/workspace/
COPY desktop/package.json desktop/package-lock.json /src/desktop/
COPY web-next/package.json web-next/package-lock.json ./
RUN cd /src/workspace && npm ci && cd /src/desktop && npm ci && cd /src/web-next && npm ci

COPY frontend-core/ /src/frontend-core/
COPY contract/ /src/contract/
COPY workspace/ /src/workspace/
COPY desktop/ /src/desktop/
COPY web-next/ ./
COPY --from=handbook / /src/handbook/
ARG VITE_APP_CHANNEL=next
ARG VITE_APP_ORIGIN=https://oc.enjoyapier.cloud
ARG VITE_APP_VERSION=dev
ARG VITE_API_BASE=/api
ARG VITE_BUILD_REVISION=unknown
ARG VITE_OMNIGENT_WORKBENCH_URL=https://studio.enjoyapier.cloud/
ARG VITE_OMNIGENT_SSO_ENABLED=1
ENV VITE_APP_CHANNEL=${VITE_APP_CHANNEL}
ENV VITE_APP_ORIGIN=${VITE_APP_ORIGIN}
ENV VITE_APP_VERSION=${VITE_APP_VERSION}
ENV VITE_API_BASE=${VITE_API_BASE}
ENV VITE_BUILD_REVISION=${VITE_BUILD_REVISION}
ENV VITE_OMNIGENT_WORKBENCH_URL=${VITE_OMNIGENT_WORKBENCH_URL}
ENV VITE_OMNIGENT_SSO_ENABLED=${VITE_OMNIGENT_SSO_ENABLED}
ENV OC_HANDBOOK_SOURCE_DIR=/src/handbook
RUN npm run build

FROM alpine:3.20
WORKDIR /dist
COPY --from=build /src/web-next/dist ./
CMD ["sh", "-c", "cp -r /dist/. /out/ && echo 'Cockpit Next dist exported' && ls -la /out"]
