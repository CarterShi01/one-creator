# syntax=docker/dockerfile:1
FROM node:24-alpine AS build
WORKDIR /src/web-next

COPY web-next/package.json web-next/package-lock.json ./
RUN npm ci

COPY frontend-core/ /src/frontend-core/
COPY contract/ /src/contract/
COPY web-next/ ./
ARG VITE_APP_CHANNEL=next
ARG VITE_APP_ORIGIN=https://oc-next.enjoyapier.cloud
ARG VITE_LEGACY_ORIGIN=https://oc.enjoyapier.cloud
ARG VITE_API_BASE=/api
ARG VITE_BUILD_REVISION=unknown
ENV VITE_APP_CHANNEL=${VITE_APP_CHANNEL}
ENV VITE_APP_ORIGIN=${VITE_APP_ORIGIN}
ENV VITE_LEGACY_ORIGIN=${VITE_LEGACY_ORIGIN}
ENV VITE_API_BASE=${VITE_API_BASE}
ENV VITE_BUILD_REVISION=${VITE_BUILD_REVISION}
RUN npm run build

FROM alpine:3.20
WORKDIR /dist
COPY --from=build /src/web-next/dist ./
CMD ["sh", "-c", "cp -a /dist/. /out/ && echo 'Cockpit Next dist exported' && ls -la /out"]
