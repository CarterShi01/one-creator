---
doc: runbook
title: "北京 Dify 部署 runbook(公网产品实例 · 2c/4G · pgvector)"
status: current
summary: "北京 Dify 部署 runbook(公网产品实例 · 2c/4G · pgvector)"
last_reconciled: "2026-07-03"
---

# 北京 Dify 部署 runbook(公网产品实例 · 2c/4G · pgvector)

> **跨机协作**:本文档 CC(新加坡核心机)产出,**北京暴露机照做**。架构/取舍见 [`design/dify-integration.md`](design/dify-integration.md);
> 安全分区见 memory `core-exposed-security-zoning`。
> **本实例 = 公网产品实例(暴露区)。** OC 核心运行时**绝不**调它(no-straddle);私域实例 deferred。
> 机器:2 核 / **4G** / 40G SSD / 3Mbps。模型后端 = `claude -p`(创始人决定,fork 改的 custom provider)。

---

## 0. 边界(读一遍再动手)

- **代码流 = GitHub 单向**:北京机**只 clone fork、只读**,不对 OC repo push(分区铁律)。
- **OC 核心 ≠ 调用方**:本实例端口面向公网产品调用方,**不给 OC 核心开链路、不开核心→北京防火墙洞**。
- **暴露区假设可被攻陷**:其爆炸半径必须止于本机——北京机**不持有**任何核心地址/tailnet/凭证。

---

## ✅ 实战记录(2026-06-24 首次部署,北京 VM-0-15,4G,踩过的国内网络坑)

> 结果:**12 服务全 running,pgvector healthy,`/install`=200,4G 机器占 ~1.9G**。下次重建照这节,别重踩。

1. **装 docker:`get.docker.com` 在国内反复 `Connection reset`** → 改**阿里云 apt 源**全程装,绕开 docker.com:
   ```bash
   sudo install -m 0755 -d /etc/apt/keyrings
   sudo curl -fsSL https://mirrors.aliyun.com/docker-ce/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
   sudo chmod a+r /etc/apt/keyrings/docker.asc
   echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://mirrors.aliyun.com/docker-ce/linux/ubuntu $(. /etc/os-release && echo $VERSION_CODENAME) stable" | sudo tee /etc/apt/sources.list.d/docker.list
   sudo apt-get update && sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
   ```
2. **拉镜像:单个腾讯加速器对某些镜像层恒定 `500`**(重试无效)→ `/etc/docker/daemon.json` 配**多个 fallback**(docker 按序试、一个 500 换下一个):
   ```json
   {"registry-mirrors":["https://docker.m.daocloud.io","https://docker.1ms.run","https://mirror.ccs.tencentyun.com"]}
   ```
   `sudo systemctl restart docker` 后 `docker compose up -d` 续传即过(已拉的层有缓存)。
3. **权限**:`deploy` 用户**无 passwordless sudo + 不在 docker 组**。特权 bootstrap(装 docker、写 daemon.json、`usermod -aG docker deploy`)用 **`ubuntu`** 跑;之后 deploy 免 sudo 跑 docker(**deploy 密码不需要**,SSH 密钥登录)。
4. **端口冲突**:host **已有 nginx 占 80/443**(serving idea.enjoyapier.cloud)→ Dify nginx 改映射到 **8080/8444**:`.env` 设 `EXPOSE_NGINX_PORT=8080` `EXPOSE_NGINX_SSL_PORT=8444`。公网访问将来由 host nginx 反代 `127.0.0.1:8080`(别在 Lighthouse 直开 8080)。
5. **pgvector**:`.env` 只需 `VECTOR_STORE=pgvector` —— `COMPOSE_PROFILES=${VECTOR_STORE},...` 会自动拉起 pgvector 服务(`profiles: [pgvector]`),连接走 `envs/vectorstores/pgvector.env` 默认值。
6. **nginx 启动竞速**:首次 `up` 后 nginx `Restarting`,日志 `host not found in upstream "api"`(nginx 比 api 先起、解析不到就硬崩)→ **等 `api` healthy 后 `docker compose up -d` 重建 nginx** 即好。

---

## 【北京执行机】Part 1 — 前置

```bash
# 1) 确认规格
free -h          # 期望 ~4G
nproc            # 2
df -h /          # 40G,留 ≥20G 给镜像+数据

# 2) docker + compose 插件(若未装)
docker --version && docker compose version   # 没有则装 docker-ce + compose-plugin

# 3) 可选 swap(4G 也建议留 2G 兜尖峰)
sudo fallocate -l 2G /swapfile && sudo chmod 600 /swapfile
sudo mkswap /swapfile && sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
```

## 【北京执行机】Part 2 — 拉 fork(GitHub 单向通道)

```bash
git clone https://github.com/CarterShi01/dify.git
cd dify/docker
cp .env.example .env
```

## 【北京执行机】Part 3 — 配置 `.env`(pgvector + 小机器 tuning)

> ⚠️ 变量名以**你 fork 的 `.env.example` 实际为准**核一遍(Dify 版本间有差异)。下面是当前 Dify 的规范键。

```ini
# ── 必填安全 ──
SECRET_KEY=<openssl rand -base64 42 生成,粘进来>

# ── 向量库:pgvector(功能=weaviate,footprint 更小)──
VECTOR_STORE=pgvector
# Dify compose 用 COMPOSE_PROFILES=${VECTOR_STORE} 自动拉起 pgvector 服务容器
PGVECTOR_HOST=pgvector
PGVECTOR_PORT=5432
PGVECTOR_USER=postgres
PGVECTOR_PASSWORD=<强口令>
PGVECTOR_DATABASE=dify

# ── 小机器:worker 收到 1(初期几个人够;并发卡了再放大)──
SERVER_WORKER_AMOUNT=1
CELERY_WORKER_AMOUNT=1
GUNICORN_TIMEOUT=360

# ── code 节点沙箱:保留(功能要),它本身轻 ──
# (默认 sandbox 服务即可,不关)
```

```bash
openssl rand -base64 42   # 生成 SECRET_KEY,填进 .env
```

## 【北京执行机】Part 4 — 起栈

```bash
docker compose up -d
docker compose ps          # 期望 api/worker/web/db/redis/pgvector/sandbox/nginx 全 Up
free -h                    # 看 idle 占用(预期 ~1.2–1.6G)
```
> 若某容器反复重启 → `docker compose logs <svc>` 看 OOM/配置;pgvector 没起则核对 `COMPOSE_PROFILES`/profile 机制。

## 【北京执行机】Part 5 — 初始化管理员

```bash
curl -I http://127.0.0.1/install     # 期望 200/302
```
浏览器开 `http://<北京公网IP>/install` → **设强口令管理员账号**(这是整站控制台,必须强口令)。

## 【北京执行机】Part 6 — 模型后端(claude -p)

- 装/启用你 fork 改的 **custom model provider**(调 `claude -p`)。
- 在 Dify『设置 → 模型供应商』里启用它,选好默认模型。
- ⚠️ **本实例公网开放 + 背后是 claude -p 算力 = 开放钱包** → 必须配 Part 7 的限速/配额,否则任何人能刷你算力。

## 【北京执行机】Part 7 — 公网硬化(暴露区必做)

- **反代 + TLS**:host 上 nginx/caddy 反代 Dify 的 80 → 443 + Let's Encrypt 证书(或 Dify 自带 nginx + certbot)。
- **限速 + 每消费方配额**:反代层限速;MCP/产品 endpoint 发 **API-key + 配额**,防刷算力。
- **MCP 端点 = Streamable HTTP**(将来 Codex 也能调;Codex 不支持 SSE)。
- **sandbox 默认收紧**(code 节点);**不**把任何核心地址/凭证放本机。
- **强口令**:管理员 + pgvector + 任何对外认证。

## 【北京执行机】Part 8 — idea-factory 联动(本地链路,同区)

- idea-factory(同在北京)经 **`--gen-backend dify`** 调本机 Dify,**走 `127.0.0.1`**(同机本地,不经公网)。
- Dify 里建 `idea-gen`(生成+打分)/`idea-judge`(kill-gate 幸存者)两条流 → **publish 成 MCP**(Streamable HTTP)→ 拿 endpoint。
- **`idea_core`(因子契约)留 Python**;Dify 只管 LLM 流。
- **Dify 流进 git**:UI 改完 → 导出 DSL → commit 到 `idea-factory/dify/flows/*.yml`(git 真相源);终态 deploy 脚本经 Dify API import(防漂移)。

## 【北京执行机】Part 9 — 验证

```bash
# 本机功能
curl -I http://127.0.0.1/                       # 站点活
# 公网可达(从外部设备 / 或反代后)
curl -I https://<域名>/                          # TLS + 站点
# 资源
free -h && docker stats --no-stream             # idle 占用、各容器内存
```

## 【北京执行机】Part 10 — 运维 / 何时扩

- **盯信号**:`free -h`(swap 长期高占)、`docker stats`(worker 频繁顶格)、产品响应变慢 = 扩 RAM 信号。
- **盘**:`docker image prune -f` 偶尔清;`df -h /` 别满。
- **扩容**:并发真不够 → RAM 4→8G / worker 数放大(可逆,重启生效)。不猜,看真实负载。

---

## 【CC 核心机侧】配套(不在北京做)

- OC repo:`git submodule add https://github.com/CarterShi01/dify.git vendor/dify`(authoring/版本一致;北京部署不依赖它,直接 clone fork)。
- idea-factory:`dify/flows/` 目录 + `--gen-backend dify` 后端桩(纯代码,不依赖 Dify 在线)。
- 补 ADR:固化 Dify=叶子 + no-straddle 双实例(supersede/扩 ADR-0031)。
</content>
