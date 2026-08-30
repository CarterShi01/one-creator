# Omnigent Hands provider

Omnigent 是 OC 的 Agent Host/Harness/Session authority 和统一 Workbench，不拥有 Goal、Project、
Project Task、Team、Prefect flow 或 Kanboard 数据。当前 owner 边界由 ADR 0125 固定，
Kanboard Task → Omnigent Hand → Prefect Attempt 的新工作主链由 ADR 0126 固定。

本仓不 vendor 上游源码；本地 checkout 位于 gitignored `vendor/omnigent`，必须精确等于
[`source.lock.yaml`](source.lock.yaml) 的 commit。验证：

```bash
python3 hands/providers/omnigent/verify_source.py
```

开发/Canary 启动使用可选 Compose profile，不会随默认栈自动启动：

```bash
cp .env.example .env
# 填 OC_OMNIGENT_* secret
./hands/providers/omnigent/operations/omnigent-up.sh
```

Server 只发布到宿主 localhost；生产由 Omnigent 专用 HTTPS origin/ingress 对外开放
Workbench，浏览器从 Cockpit iframe 直连该 origin。Cockpit Gateway/Panel 和 OC App 不增加
Omnigent HTTP/WS 反代。不得把 6767 裸端口暴露公网。Postgres 与 artifact/config 分别落 Storage Catalog 的
`provider.omnigent.postgres`、`provider.omnigent.data`，OC App 不读取这些目录。
