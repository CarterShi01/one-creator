# `substrate/connectivity/derp/` —— 自建 Tailscale DERP 中继

让【中国手机/Mac】经 Tailscale 连本机(新加坡)时有一个**本机 DERP 兜底**:官方 DERP 墙内不稳,
自建的就在新加坡机、公网可达 → 直连打不通时走它中继,私域(relay / notebook / webui 全留 tailnet)
在墙内也稳。**这台机器的核心机密不上公网,DERP 只是哑加密中继 + 只服务你的节点。**

## 拓扑
```
中国 手机/Mac ──(Tailscale: 直连优先,打不通走 DERP)──> 新加坡 Ubuntu
   tailnet 节点                                          ├─ oc-derper(本 DERP,公网 8443/3478,-verify-clients)
                                                         ├─ happy relay / notebook / webui … ← 全私域(只 tailnet 可达)
                                                         └─ CC 跑这,直连 Anthropic(唯一对外面)
```
- **安全点**:① `-verify-clients` → 只为本 tailnet 节点中继,**陌生人白嫖不了**;② 只见加密 WireGuard 包;
  ③ 从源码 build 钉 1.98.4,不引第三方镜像;④ 官方 DERP 仍作 fallback(`OmitDefaultRegions:false`)。

## 部署步骤

### 1) DNS(你的域名商)
加 A 记录:`derp.enjoyapier.cloud → 43.156.82.236`(或已有 `*.enjoyapier.cloud` 泛解析则免)。

### 2) 证书:把现有 enjoyapier 证书扩到 derp 子域名(需 sudo;新加坡机无需 ICP 备案)
```bash
# 把你当前证书的所有域名都列上,末尾加 derp.（certbot 会用这份 SAN 列表替换)
sudo certbot certonly --nginx --expand \
  -d enjoyapier.cloud -d notebook.enjoyapier.cloud -d studio.enjoyapier.cloud \
  -d derp.enjoyapier.cloud
```

### 3) 防火墙:放行 DERP 公网端口(需 sudo / 云安全组)
```bash
sudo ufw allow 8443/tcp      # DERP over HTTPS
sudo ufw allow 3478/udp      # STUN(NAT 打洞)
# 腾讯云等:同时在【安全组】放行 8443/tcp + 3478/udp 入站
```

### 4) Build + 起(claude-user 在 docker 组,无需 sudo)
```bash
cd ~/workspace/one-creator
docker compose -f substrate/connectivity/derp/docker-compose.yml up -d --build
docker compose -f substrate/connectivity/derp/docker-compose.yml logs -f oc-derper   # 期望:derper 起在 :8443,STUN :3478
```

### 5) 在 Tailscale ACL 注册这个自建 DERP(admin 控制台:https://login.tailscale.com/admin/acls)
把下面合并进策略文件(顶层加 `derpMap`)。`RegionID` 必须 ≥900;`OmitDefaultRegions:false` 保留官方 DERP 兜底:
```json
"derpMap": {
  "OmitDefaultRegions": false,
  "Regions": {
    "900": {
      "RegionID":   900,
      "RegionCode": "sg-self",
      "RegionName": "Singapore Self-hosted",
      "Nodes": [
        {
          "Name":     "1",
          "RegionID": 900,
          "HostName": "derp.enjoyapier.cloud",
          "IPv4":     "43.156.82.236",
          "DERPPort": 8443,
          "STUNPort": 3478
        }
      ]
    }
  }
}
```

### 6) 验证
```bash
# 本机:netcheck 应列出 region 900,且能连
tailscale netcheck
tailscale debug derp 900        # 对自建 DERP 做连通/延迟探测
# 手机:装 Tailscale + 登录同 tailnet → 设置里看 DERP region;中国网络下延迟应明显好于官方节点
```

## 续期 / 维护
- LE 证书续期后(`certbot renew`),**重启本容器**让 derper 重读新证书:
  `docker compose -f substrate/connectivity/derp/docker-compose.yml restart oc-derper`(可挂个 deploy-hook 自动 restart)。
- `tailscaled` 重启会重建 `/var/run/tailscale/tailscaled.sock`。Compose 必须绑定整个
  `/var/run/tailscale/` 目录，不能绑定单个 socket 文件；否则容器会钉住旧 inode，
  `-verify-clients` 对所有节点报 `connect: connection refused`，依赖 DERP 的隧道会整体中断。
  发现 `tailscale netcheck` 报自建 DERP 不可达时，先核宿主与容器里的 socket inode 一致，
  再跑 `tailscale debug derp 900`。
- 升级 tailscale 时,把 Dockerfile 的 `@v1.98.4` 同步钉到新版,重新 `--build`。

## 上线前 TODO
- 监控:DERP 是公网面,建议宿主 fail2ban + 看 `oc-derper` 日志异常连接。
- 若想连 Tailscale 公司都不知道你的拓扑 → 后续上 Headscale(自托管 control plane)+ 本 DERP = 全私有化。
