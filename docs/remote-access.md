# 远程访问:把 enjoyapier.cloud 切到 one-creator

这台 VPS 上已有 **host nginx + Certbot(Let's Encrypt)**,域名 `enjoyapier.cloud`。切到 one-creator =
**改 nginx server block 指向 webui(127.0.0.1:8787)**,复用现有证书,DNS/80/443 已就绪。

> ⚠️ 这是把一个**能在容器内跑 shell、读写 ./hermes-home 和项目目录、烧你订阅/计量额度的 agent**对公网开放。
> 攻进 webui ≈ 该容器的 RCE。爆炸半径限于容器+挂载卷(没挂 docker socket、terminal.backend=local 不碰
> 宿主 root),但仍必须:**强口令**。

```bash
# 1) 设 webui 登录密码(强口令!)
cp .env.example .env        # 编辑 ./.env,填 HERMES_WEBUI_PASSWORD=<强口令>
export UID=$(id -u) GID=$(id -g)
docker compose up -d        # 让密码生效(webui 重建)

# 2) 切 nginx(会让 chat-graph 不再经该域名访问;chatgraph 站点文件保留可回滚)
sudo cp deploy/nginx/enjoyapier.cloud.conf /etc/nginx/sites-available/one-creator
sudo ln -sf /etc/nginx/sites-available/one-creator /etc/nginx/sites-enabled/one-creator
sudo rm -f /etc/nginx/sites-enabled/chatgraph
sudo nginx -t && sudo systemctl reload nginx

# 3) 验证
curl -I https://enjoyapier.cloud      # 应 302 到登录页
```

回滚到 chat-graph:
```bash
sudo ln -sf /etc/nginx/sites-available/chatgraph /etc/nginx/sites-enabled/chatgraph
sudo rm -f /etc/nginx/sites-enabled/one-creator && sudo nginx -t && sudo systemctl reload nginx
```

可选加固:`deploy/nginx/enjoyapier.cloud.conf` 里有 `allow <你的IP>; deny all;` 段,取消注释做 IP 白名单。

---

## notebook 编辑器(SilverBullet)→ `notebook.enjoyapier.cloud`

**子域名,不是路径**。`enjoyapier.cloud/notebook` 走不通——SilverBullet 不支持子路径部署
(静态资源不带前缀 → 404,已知限制)。所以单开子域名 `notebook.enjoyapier.cloud` 反代到 `127.0.0.1:3000`。
站点文件:`deploy/nginx/notebook.enjoyapier.cloud.conf`。

> ⚠️ 暴露的是**纯 md 知识库(大脑/手直接读的文件)+ 能跑 Space Lua 的应用**。篡改 notebook =
> 给大脑/手喂指令(**prompt injection**);Lua = 代码执行。**必须**:① 应用密码 `SB_USER`
> ② 网关闸(IP 白名单 **或** mTLS)二选一 ③ 保持 `hermes-home/config.yaml` 的 `approvals.mode: manual`。
> **只设密码、裸暴露 = 不要。**

**一键(推荐)**:先备好 ①DNS A 记录 ②`.env` 的 `SB_USER`(强口令),然后在 VPS 上:
```bash
sudo ./scripts/notebook-public-up.sh                 # 仅密码模式(最简,同 webui 的暴露姿势)
sudo ./scripts/notebook-public-up.sh <IP> [更多...]  # 想再叠加 IP 白名单才传 IP
# 封装:certbot 扩证书 + 生成网关 include + 装站点 + nginx reload + 自测。幂等可重跑。
```
基线是 `SB_USER` 应用密码(+ TLS + 限速);IP 白名单是可选叠加。想要 **mTLS**(最强,换网不受影响)
则不用脚本,走下面手动步骤 + 「网关闸二选一」的 B 段。手动分解:

```bash
# 1) DNS:加 A 记录 notebook.enjoyapier.cloud → 本机公网 IP(或 *.enjoyapier.cloud 泛解析)

# 2) 证书:把现有 enjoyapier.cloud 证书扩到子域名(同一 lineage,nginx 路径不变)
sudo certbot --expand -d enjoyapier.cloud -d notebook.enjoyapier.cloud

# 3) 设 SilverBullet 登录密码(强口令!)
#    编辑 ./.env,填 SB_USER=你的用户:强口令
export UID=$(id -u) GID=$(id -g)
docker compose up -d silverbullet      # 让 SB_USER 生效

# 4) 启用站点 —— ⚠️ 启用前先在 conf 里取消 A(IP 白名单)或 B(mTLS)之一并填好
sudo cp deploy/nginx/notebook.enjoyapier.cloud.conf /etc/nginx/sites-available/oc-notebook
sudo ln -sf /etc/nginx/sites-available/oc-notebook /etc/nginx/sites-enabled/oc-notebook
sudo nginx -t && sudo systemctl reload nginx

# 5) 验证
curl -I https://notebook.enjoyapier.cloud     # 应 401(要求 SB_USER 登录)
```

### 网关闸二选一(在 `notebook.enjoyapier.cloud.conf` 里取消注释)

- **A) IP 白名单**(最简,有固定出口 IP 就用):填 `allow <你的IP>; deny all;`。
- **B) mTLS 客户端证书**(最强,移动办公首选):没你设备证书的连 TLS 握手都进不来。一次性建 CA + 给设备签证书:
  ```bash
  sudo mkdir -p /etc/nginx/certs && cd /etc/nginx/certs
  # 自签 CA(只签你自己的设备)
  openssl req -x509 -newkey rsa:4096 -nodes -days 3650 -subj "/CN=oc-notebook-CA" \
    -keyout oc-notebook-client-ca.key -out oc-notebook-client-ca.crt
  # 给一台设备签客户端证书(p12 导进手机/浏览器)
  openssl req -newkey rsa:4096 -nodes -subj "/CN=my-laptop" -keyout client.key -out client.csr
  openssl x509 -req -in client.csr -CA oc-notebook-client-ca.crt -CAkey oc-notebook-client-ca.key \
    -CAcreateserial -days 825 -out client.crt
  openssl pkcs12 -export -inkey client.key -in client.crt -certfile oc-notebook-client-ca.crt -out my-laptop.p12
  ```
  把 `my-laptop.p12` 导进你的设备,在 conf 里启用 B 段(`ssl_client_certificate …client-ca.crt; ssl_verify_client on;`)。

停用本站点:`sudo rm -f /etc/nginx/sites-enabled/oc-notebook && sudo nginx -t && sudo systemctl reload nginx`。

---

## Hermes Studio(可视化看板 / crew 工作流编排)→ `studio.enjoyapier.cloud`

**和 webui 并存**:Studio 与现 webui **都只是 Hermes Agent 网关(`hermes-agent:8642`)的 HTTP API 客户端**,
各跑各的端口、各走各的子域名,互不冲突。Studio 当成 hermes-net 里的一个容器,**内网直连 `hermes-agent:8642`,
不新增 agent 对外暴露**(和现 webui 完全同模式);它给的是**记忆力导向图 + crew 任务流 DAG 编排器**
(注意:它那张图是**记忆 wiki-link**,不是 profile↔skill↔tool 能力图)。

> ⚠️⚠️⚠️ **爆炸半径比 notebook 更大**:Studio 是**对大脑的完全控制台**(聊天/跑工具/改 config/skills/cron)。
> 攻破 Studio = 完全控制大脑+手。**绝不能只靠密码**:① 应用密码 `HERMES_PASSWORD`(强口令)
> ② 网关闸**强烈建议直接上 mTLS**(见 notebook 段 B),至少 IP 白名单 ③ 保持 `approvals.mode: manual` 兜底。

### 落地事实(已读 Studio 源码 `vendor/hermes-studio` @ `c4382cf` 核实)
- **无现成镜像**:从源码 build,Dockerfile = `docker/workspace/Dockerfile`(内部监听 **3000**)。vendor 按 commit 钉在 README。
- **不用 Redis**:`REDIS_URL` 不设 = 文件存储,显式优雅(`gateway-capabilities` 注释:不设则完全不连)。会话用卷 `studio-sessions:/app/.runtime` 持久化。
- **agent 鉴权变量 = `HERMES_API_TOKEN`**(`gateway-capabilities.ts:72` → `Authorization: Bearer`):设成你的 `API_SERVER_KEY`,Studio 即可调你 key 保护的 `/v1`。设置里也有 "API Server Key for non-loopback Hermes instances" 一项印证。
- **UI 登录密码 = `HERMES_PASSWORD`**(`auth-middleware.ts`;SECURITY.md:v3.0.0 起所有 API 路由强制鉴权,CORS 限 localhost)。

### compose 服务块(定稿,并入 `docker-compose.yml`)
```yaml
  hermes-studio:
    build:
      context: ./vendor/hermes-studio      # vendoring:git clone JPeetz/Hermes-Studio 到 vendor/(已 gitignore)
      dockerfile: docker/workspace/Dockerfile
    image: one-creator/hermes-studio:cc
    container_name: oc-hermes-studio
    restart: unless-stopped
    depends_on: [hermes-agent]
    networks: [hermes-net]
    ports:
      - "127.0.0.1:3001:3000"              # 内部 3000 → 本机 3001(避开 SilverBullet 的 3000)
    environment:
      - HERMES_API_URL=http://hermes-agent:8642     # 内网直连,零新增 agent 暴露
      - HERMES_API_TOKEN=${API_SERVER_KEY:-}        # Bearer → 你 key 保护的 /v1
      - HERMES_PASSWORD=${HERMES_STUDIO_PASSWORD:-}  # 公网必填强口令(.env 里设)
      # REDIS_URL 故意不设 → 文件存储;会话靠下方卷持久化
    volumes:
      - studio-sessions:/app/.runtime
# 顶层 volumes: 增 studio-sessions:
```

### 暴露步骤(在 VPS 上,手动分解;站点文件:`deploy/nginx/studio.enjoyapier.cloud.conf`)
```bash
# 1) DNS:加 A 记录 studio.enjoyapier.cloud → 本机公网 IP(或 *.enjoyapier.cloud 泛解析)

# 2) 证书:扩到子域名(同一 lineage)
sudo certbot --expand -d enjoyapier.cloud -d notebook.enjoyapier.cloud -d studio.enjoyapier.cloud

# 3) 设 Studio 密码 + 起容器
#    编辑 ./.env,填 HERMES_STUDIO_PASSWORD=强口令
docker compose up -d hermes-studio      # 让密码生效;先确认 127.0.0.1:3001 本机能打开

# 4) 启用站点 —— ⚠️ 启用前先在 conf 里启用 A(IP 白名单)或 B(mTLS,Studio 推荐)之一
sudo cp deploy/nginx/studio.enjoyapier.cloud.conf /etc/nginx/sites-available/oc-studio
sudo ln -sf /etc/nginx/sites-available/oc-studio /etc/nginx/sites-enabled/oc-studio
sudo nginx -t && sudo systemctl reload nginx

# 5) 验证:从白名单 IP / 带客户端证书的设备
curl -I https://studio.enjoyapier.cloud     # 应被 HERMES_PASSWORD 拦或重定向到登录
```

网关闸(IP 白名单 / mTLS)做法同 notebook 段「网关闸二选一」,把 `oc-notebook` 换成 `oc-studio`、
CA 名换成 `oc-studio-*` 即可。停用:`sudo rm -f /etc/nginx/sites-enabled/oc-studio && sudo nginx -t && sudo systemctl reload nginx`。
