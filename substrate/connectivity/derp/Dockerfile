# 自建 Tailscale DERP 中继(derper)—— 从源码 build,钉 tailscale 同版(1.98.4),不引第三方镜像。
# 用途:中国手机/Mac 经它中继打通到本机 tailnet(墙内官方 DERP 不稳的兜底),relay/app 全留私域。
# 安全:-verify-clients 只为【本 tailnet 节点】中继 → 陌生人白嫖不了;只见加密 WireGuard 包,看不到内容。
FROM golang:1.26-alpine AS build
ENV CGO_ENABLED=0
ENV GOTOOLCHAIN=auto
# 钉版本(no-drift):与宿主 tailscale 1.98.4 同系列(tailscale 1.98 需 go ≥1.26.3,auto 会自动取)
RUN go install tailscale.com/cmd/derper@v1.98.4

FROM alpine:3.20
RUN apk add --no-cache ca-certificates
COPY --from=build /go/bin/derper /usr/local/bin/derper
COPY docker-entrypoint.sh /usr/local/bin/docker-entrypoint.sh
RUN chmod +x /usr/local/bin/docker-entrypoint.sh
ENTRYPOINT ["/usr/local/bin/docker-entrypoint.sh"]
