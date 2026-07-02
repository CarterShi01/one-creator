# serve/ — bundle 分发层(ADR 0055 §2 client-server)

脑侧:把某手 `apply` 所需打成**自足、secret-free、内容哈希版本**的 bundle,经 HTTP 分发给手侧 `oc`。

## 件

- **`build_bundle.py`** — 声明 + materialize 源 → `team/.gen/bundles/<hand>.tar.gz` + `<hand>.manifest.json`。
  - version = 文件内容哈希(与 repo git SHA 解耦;制品变才变 → `oc sync` 天然 no-op)。
  - 打包时 **secret-scan**(.credentials/.env/.local.*/id_rsa/.pem/.key 命中即 abort)= secret-free 不变式。
  - bundle 根含 `apply.sh` 包装:设 `TEAM_DIR=<bundle>/team`、`OC_HARNESS_VERSION=<内容哈希>`,跑该手原生 applier。
- **`bundle_server.py`** — 独立 HTTP 端点(测试路 + brain-mcp 路由未部署时的兜底):
  - `GET /oc` → `client/oc` 脚本(`curl http://<脑>/oc | sh` 上手第一步)
  - `GET /bundle/<hand>` → tar.gz;`GET /bundle/<hand>/manifest` → manifest(sync 判 no-op)

## 生产端点 = brain-mcp 只读 GET 路由(创始人 2026-07-02 拍)

手↔脑既有信任线、零新组件;不走 agentgateway(多一跳,bundle 请求本质是手↔脑契约的一部分)。

**接线(🔴 硬门⑦ 上线部署 —— 由创始人在部署机加,非自动执行):**
把 `bundle_server.py` 的三条只读路由挂到 brain-mcp 的 HTTP app(FastMCP `@app.custom_route` /
Starlette route)。handler 逻辑照 `bundle_server.py`(读 `team/.gen/bundles/`)。要点:
- **只读 GET**、tailnet 私域(与 :8930 worker 面同信任域);不暴露公网。
- bundle 由 `build_bundle.py` 预生成(cron 或 `api.compile()` 后触发);路由只静态发。
- worker 手默认连 :8930;`/oc`、`/bundle/*` 可挂同端口或旁一只读端口。

**部署前用兜底端点验证**:`python3 serve/bundle_server.py --port 8930 --host <tailnet-ip>`,手侧 `OC_BRAIN=http://<ip>:8930 oc join`。

## 流(§1)

```
脑机:  build_bundle.py → .gen/bundles/<hand>.{tar.gz,manifest.json}
                                    │ serve(brain-mcp GET / bundle_server.py)
手机器:oc join → 检测手 → GET /bundle/<hand> → 解包 → 根 apply.sh → 原生位
        同机 fast-path:有 repo 直读,免 HTTP(client/oc _find_repo)
```

## 验收(离线可跑)

`python3 team/materialize/tests/selftest_bundle.py` — 证 bundle-apply 与 repo-apply **逐字节一致**
(排 harness-version[repo-git vs bundle-hash] + .claude.json/backups[claude CLI 自身机器态]),版本戳 = 内容哈希。
