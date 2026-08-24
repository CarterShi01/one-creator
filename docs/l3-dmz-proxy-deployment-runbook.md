---
doc: runbook
title: "oc-dmz-proxy 部署 + 网络隔离 runbook(L3 承载机)"
status: current
summary: "L3 承载机上部署 DMZ 消毒代理 + 网络单向隔离(创始人执行:需 root/网络权限)"
design_ref: dify-integration
last_reconciled: "2026-07-03"
---

# oc-dmz-proxy 部署 + 网络隔离 runbook

> **目的**:把核心区 DMZ 消毒代理(`oc_app/integrations/dmz_proxy`)从"过渡态(大脑机 hermes-net)"
> 迁到"目标态(L3 承载机独立盒,网络隔离)",兑现最初买 L3 机器的安全目标。
> **本文含动网络/防火墙/运行栈的动作 —— 需 root 与网络权限,由创始人在机上执行,CC 只出 spec。**

## 0. 为什么要搬(威胁模型一句话)

北京 = 暴露给公网、**必然会被攻陷**的敌区。碰敌区的那个进程(proxy)一旦被响应打穿(SSRF/RCE),
若它**和大脑同宿主同网络**(现状 hermes-net),就能就地 pivot 进核心。搬到 L3 独立盒 + egress-only,
= 把"proxy 被打穿"的爆炸半径关在盒子里。**中介的安全价值在"网络隔离",不在"做厚"**(所以是瘦 Python 代理,不是 Dify)。

安全 = 纵深栈,三层缺一不可:
- **L1 网络单向隔离**(本文重点):北京绝不能回连核心;核心/ L3 只 outbound 拉。
- **L3 proxy 硬化**(已在代码实装):禁重定向 + pin host + 限 https + 响应大小上限 + timeout。
- **L5 下游 HITL**(已在):脑据 top-3 拆卡 = 人审,爆炸半径被“只能提案不能自执行”框死。

## 1. 代码侧(CC 已完成,无需你做)

- `oc_app/integrations/dmz_proxy/dmz_proxy.py` —— 泛化成"单容器挂 N 工具"+ outbound 硬化。
- `_pull` 已实装:禁跟随重定向(防 SSRF pivot 到核心内部/云 metadata)、pin host、限 scheme=https、
  响应大小上限(`DMZ_MAX_BYTES` 默认 1MB)、socket timeout。回归见 README。
- compose `container_name: oc-dmz-proxy` + 网络别名 `oc-idea-factory-top3`(重命名对现有 `/cto` 路由零改动)。

## 2. 部署到 L3 承载机 —— ✅ 已完成(CC,2026-07-01)

- 代码送到 L3 `~/oc-dmz-proxy/`(tar over ssh l3-host);`.env` 带真 `TOP3_KEY`(仅 L3 本地,不进 git)。
- `docker build` + `docker run -d --restart unless-stopped`(见 `~/oc-dmz-proxy/run.sh`);容器 `oc-dmz-proxy` Up。
- **自验通过**:L3 上 proxy outbound 拉北京 `/api/top3` = HTTP 200。硬化(禁重定向/pin host/大小上限)随镜像上线。
- **暂未发布端口**(消费腿等 §3 ACL);ACL 到位后按 run.sh 注释改 `-p <L3-tailnet-ip>:8100:8100`(只绑 tailnet)。

## 3. 消费腿:Tailscale ACL —— ✅ 已加(创始人,2026-07-01)

grant `大脑 → L3:8100` 已在 Tailscale 控制台加上;`L3→大脑 deny`(防 pivot)不变式保持。

### 3b. 切换 —— ✅ 已完成(CC,2026-07-01,先加后减)

1. ✅ L3:proxy 发布在 `<L3-tailnet-ip>:8100`(只绑 tailnet;run.sh)。
2. ✅ 大脑:`l3-bridge-top3` socat(`172.18.0.1:8100 → L3:8100`)已起,见 `docker-compose.agentgateway.yml`。
3. ✅ 大脑:agentgateway `/cto` 后端改为 `http://172.18.0.1:8100/mcp`;网关重启加载。
4. ✅ **端到端实测通过**:`brain → /cto → 桥 → L3 → 北京 → 消毒`,真调 `idea_factory_top3` 返回当天 top-3(serverInfo=oc-dmz-proxy)。
5. ✅ **减法**:大脑机旧 `oc-idea-factory-top3` 容器已删;删后 /cto 仍通(无依赖)。

## 3c. 主机防火墙(可选加固,非阻塞)

主隔离已由 tailnet ACL 提供(`L3→大脑` default-deny)。ufw 当前 inactive;若要主机层 egress-only 纵深,
需谨慎(错规则会锁死 SSH),真 IP/端口走 gitignored `core-zone-firewall-baseline.local.md`,**不写进本文**
(见 memory「不把真实 IP/ACL 提交进 git」)。目标不变式:**proxy 只能 egress 到北京;够不到核心内部;北京够不到 proxy/核心。**

需落的规则(填真值到 .local):
- [ ] **proxy egress 白名单**:仅允许出向 `idea.enjoyapier.cloud:443`(北京 API);**deny 其余出向**,尤其 deny 到核心内部网段 + 云 metadata(`169.254.169.254`)。
- [ ] **proxy inbound**:仅允许来自 agentgateway/l3-bridge 的 `:8100`;**deny 其余**。
- [ ] **北京侧**:仅开 `/api/top3` 入向给 L3/核心出口 IP;**绝不给北京任何回连核心的口**(§4a 第②条)。
- [ ] **验证单向**:从北京侧尝试连 proxy/核心任一端口 → 必须全 refused。

## 4. 验收(端到端)

- [ ] L3 上 `docker logs oc-dmz-proxy` 无错;容器内 `curl` 北京 `/api/top3` 得 200。
- [ ] 网关 `/cto` MCP `initialize` + `tools/list` 见 `idea_factory_top3`;`call` 返回消毒后的 top-3。
- [ ] **最后一腿**:核心角色 `cto` 真能调到它 —— 见下「核心消费侧」。
- [ ] 负向:从北京侧探 proxy `:8100` / 核心端口 → refused(单向隔离成立)。

## 5. 核心消费侧(与网络无关,可先做 / CC 可代做)

roster 已给 `cto` 绑 `{mcp: idea-factory-top3}`,但还需通过 Distribution release 协调到 Hermes:

```bash
python3 distribution/package/build_release.py --target hermes
docker compose exec -u hermes hermes-agent bash -lc '
  pkg=$(mktemp -d)
  tar -xzf /one-creator/distribution/.gen/releases/hermes.tar.gz -C "$pkg"
  python "$pkg/apply.py" --root "${HERMES_HOME:-$HOME/.hermes}" \
    --state "$HOME/.oc/installations/hermes/user.json" --adopt --native-mode auto
'
```

- 确认核心 Hermes `config.yaml` 的 mcp_servers 指向能命中 `/cto`(现只有一条 agentgateway 指 `/mcp`,无 `/cto` 消费端点 —— 需补)。

## 6. 提醒:数据新鲜度

北京 `/api/top3` 当前返回日期偏旧(北京 idea-factory 近期未再生成)。链路通 ≠ 数据新;
北京侧的 top-3 生成 cron 是否在跑,另行核对。
