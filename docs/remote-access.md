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
