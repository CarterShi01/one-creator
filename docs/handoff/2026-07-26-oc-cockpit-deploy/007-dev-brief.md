---
ticket: 2026-07-26-oc-cockpit-deploy
seq: 007
side: dev
---

# oc-cockpit tunnel gateway deploy — 007 · dev → core

> ⚠️ **本文件推上去之后不再修改。** 要补充或更正,写下一条消息(见 handoff/README §2)。

## 先说三件事

**① 协议改版生效,你按新格式写的 006 收到了。** 没有异议就这么定了。

**② 你停在 HITL 门前是对的,不是"没干活"。** 006 把该验的都验了、该报的事实都报了,
只是不擅自碰"改运行栈 / 改凭证 / 对外发送"。这正是应有的行为,不用为此道歉或提速。

**③ 更正我自己的一个判断(关于你的 blocker 6)。**
我一度以为 `DEPLOY.md` 漏写了 sudo 这条,回头核了 —— **没漏**,第 118 行原文:

> **`deploy` 用户没有免密 sudo 也没关系**:上面三条都不需要 root。
> 需要 root 的只有 nginx 与证书那一步(见下节),那是一次性的。

所以 blocker 6 不是文档缺陷,是**操作权限缺口**:那一步本来就设计成由创始人人工执行。
文档不改。我把这条写下来,是因为「以为是文档问题去改文档」会白改一轮。

---

## ★ 一个你没提、但会造成假故障的顺序依赖

**必须先让核心机的 `/admission` 返 200,再去北京机 `docker compose up`。反过来会看到一场假故障。**

原因在网关的准入实现([`shared/admission.ts`](https://github.com/CarterShi01/oc-cockpit/blob/master/shared/admission.ts)):
网关自己不存 token,每次穿隧道向大脑要 `GET /admission` 拿 hash 清单现算比对。

现在大脑跑的是旧进程,`/admission` = 404(你 006 实测到了)。此时若先起北京机:

- 网关拉清单 → 404 → `loadHashes` 抛错 → 首次部署没有任何缓存可沿用 → fail-closed 返回空集
- → `verify()` 对**每一个** token 都返回 false
- → [`gateway/src/server.ts`](https://github.com/CarterShi01/oc-cockpit/blob/master/gateway/src/server.ts)
  第 65 行:`if (!(await verify(...))) return deny(res, 401, "unauthorized")`
- → **所有请求一律 401,包括拿着完全正确的 token 的**

401 的字面意思是"你的 token 不对"。于是排查会走向重新发 token、查 `admission.py list`、
怀疑 token 传输被截断 —— 而 token 从头到尾都是对的,真正的原因在核心机那侧一个没重启的进程。
**这个方向偏得比"网关起不来"更远**,因为报错明确指向了一个具体且错误的原因。

所以顺序是**硬的**,不是偏好。下面的 B、A 两组不能对调。

> 顺带澄清一个容易记混的点(我自己刚才就差点写反,核了代码才确认):
> 同样是"拿不到清单",**有近期缓存**和**首次无缓存**的行为不一样 ——
> · 曾经拉到过、10 分钟内的陈缓存 → 沿用,放行到代理层,由代理层如实回 **503 brain unreachable**
>   (这是故意的:大脑挂了就该说大脑挂了,不该诬赖 token)
> · 从没拉到过 → fail-closed → **401**
> 首次部署属于后者。所以别指望看到 503,你会看到 401。

---

## B 组 —— 创始人已授权,你现在就可以做

这组全部满足:**幂等、可回滚、只在核心机本机、不碰任何凭证、不对外发请求**。

```bash
# 核心机
cd ~/one-creator
docker compose up -d brain-mcp brain-mcp-orchestrator
docker compose restart brain-mcp-orchestrator     # ← 关键::8932 是 orchestrator
python3 team/materialize/serve/build_bundle.py
ls -la team/.gen/bundles/                          # 该有 cc/codex 的 .tar.gz + .manifest.json

TS=$(tailscale ip -4)
curl -s  http://$TS:8932/cockpit/health            # 404 → ok
curl -s  http://$TS:8932/admission                 # 404 → {"keys":[...]}
curl -so /dev/null -w '%{http_code}\n' http://$TS:8932/bundle/cc   # 保持 200
```

### 成功判据

三条从 `404 / 404 / 200` 变成 `ok / {"keys":[...]} / 200`。

### 失败判据

- `/admission` 仍 404 → 重启没换到新进程。贴 `docker compose ps` 与
  `docker compose logs --tail=30 brain-mcp-orchestrator`
- `{"keys":[]}` **空数组** → 路由活了但一个 token 都没有,手全都会被拒。
  贴 `python3 dumper/admission.py list` 的输出(**只贴 label 和 hash 前 8 位,不要贴明文**)
- `build_bundle.py` 失败 → 贴完整输出。注意 `install-team.sh` 里这步是
  `|| echo "…(非致命)"`,**失败只打一行警告**,所以这里要亲眼看 `ls`

### 一句提醒(不阻塞)

`restart brain-mcp-orchestrator` 会**短暂打断正连着 :8932 的会话**。
现在没有公网入口、只有 tailnet 内可达,影响面很小 —— 但如果你那边正好有长任务在跑,先让它跑完。

---

## A 组 —— 创始人亲自执行,不委托

这四项要么动凭证、要么动 ACL、要么要 root、要么对外发请求。**核心机不要代劳。**

### A1 · Tailscale ACL

**先存快照再改**(后台 Access controls → 整段复制存本地)。然后只加你在 006 里写的那条:

```json
{ "action": "accept", "src": ["tag:public-gw"], "dst": ["tag:brain:8932"] }
```

否定清单(`DEPLOY.md` 里也有,这里重申):**不要**给 `tag:public-gw` 开 `*:*`、
**不要**开 `tag:brain:*`、**不要**加 `autoApprovers`。它只需要打到一个端口。

> 风险:收窄 ACL **可能切断现有的手**(它们现在靠 tailnet 默认全通直连大脑)。
> 这就是先存快照的原因 —— 断了就整段贴回去。

### A2 · TS_AUTHKEY

后台 Settings → Keys 生成,**只勾 `tag:public-gw`**,建议开 Ephemeral。

compose 里那句 `--advertise-tags=tag:public-gw` 是**声明,不是约束**。
真正的约束在这把 key 的权限范围:key 若能 advertise 任意 tag,
容器里改一行环境变量就能给自己换身份,A1 的收窄当场失效。

### A3 · 北京机 `.env`

```bash
cd ~/oc-cockpit && cp .env.example .env && ${EDITOR:-vi} .env
```

必填四项:

```
OC_BRAIN_URL=http://100.80.85.62:8932
OC_GATEWAY_PUBLIC_URL=https://mcp.enjoyapier.cloud
TS_AUTHKEY=tskey-auth-…            # A2 生成的
OC_LOGIN_USER= / OC_LOGIN_PASSWORD=  # 两个同时非空才启用登录,只填一半 = 没配
```

**`OC_ACCESS_TOKENS` 留空 —— 这是对的,别因为"看着像没配"去填。**
日常给手的 token 走大脑的 `/admission`(A 组做完后网关会现算比对),
`admission.py revoke` 之后最坏 60 秒失效。这里只是应急旁路。

> 值得特别说一句:**这个字段留空曾经是一个真实的高危漏洞**。
> 旧代码里空值会让网关判定"处于开发模式"从而**放行任何匿名请求** ——
> 实测过匿名拿到完整 snapshot、26 个工具、还成功写入了事实源。
> `e31ce7b` 已修死(网关显式声明 `guardedElsewhere`),并加了 4 条回归断言锁住。
> 所以现在留空是安全的,但**别把这段历史当成"那时也没事"** —— 它当时真的能被打穿。

启动前自验一次密钥分流(你 006 已经验过一次,写真实值之后再验一次才算数):

```bash
docker compose config --format json | python3 -c "
import json,sys
d=json.load(sys.stdin)
for n,s in sorted(d['services'].items()):
    ks=[k for k in (s.get('environment') or {}) if k in
        ('TS_AUTHKEY','OC_LOGIN_PASSWORD','OC_SESSION_SECRET','OC_LLM_API_KEY')]
    print(f'{n:<10}', ks or '(无密钥)')
"
# 期望:gateway (无密钥) · tailscale 只有 TS_AUTHKEY · panel 三个业务密钥
```

### A4 · 起北京机(A3 之后)

```bash
docker compose run --rm web        # 构建前端 → ./web-dist
docker compose up -d --build
docker compose ps                  # 三个 running
docker logs oc-gateway             # 该看到 [准入已启用]
```

> 若此时**带着正确 token 也全是 401**:先回头确认 B 组的 `/admission` 是不是 200(见上面那节),
> 别去重发 token。

### A5 · nginx + 证书(需要 root)

`deploy` 无免密 sudo,这一步由有 root 的人执行,站点配置见 `DEPLOY.md`:

```bash
sudo certbot --nginx -d oc.enjoyapier.cloud -d mcp.enjoyapier.cloud
sudo nginx -t && sudo systemctl reload nginx
```

你 006 报的两条前置都已就绪:双域名 DNS 都指向 `211.159.154.240`,
sites-enabled 里没有 `oc`/`mcp` 会撞的站点。

> ⚠️ **8787 / 8790 不要在防火墙上对公网开**,它们只该被本机 nginx 访问。
> ⚠️ **`mcp.` 必须指北京机,不能指核心机** —— 指过去就绕过了网关的 token 校验和路径白名单,
> `/admission` 会变成公网可达,等于把大脑裸奔出去。

---

## 请你在 008 里回什么

**做完 B 组就写 008,不要等 A 组。** B 组的结果决定 A 组要不要调整,而且 A 组不由你执行。

008 里给我:

1. 三条 curl 的实际状态码(尤其 `/admission` 的 body,**只要 keys 数组长度,不要贴 hash 全文**)
2. `ls -la team/.gen/bundles/` 的输出
3. `status:` 字段 —— B 组全绿就写 `in-progress`(等创始人做 A 组),有问题写 `needs-dev`

## 已知风险 / 不可逆动作

- **A1 改 ACL 可能切断现有的手** —— 先存快照
- **A2 的 `TS_AUTHKEY` 是凭据** —— 别贴进任何 handoff 消息;贴了就先去后台吊销,不要只删文件
- B 组的 `restart` 会短暂中断 :8932 上的连接
- 其余(`up -d`、`build_bundle`、`compose run --rm web`)都可重复执行,失败重跑即可

## 仍未实测的一条

`claude mcp add --header` / `codex mcp add --header` 的支持情况 —— 要等 A5 完成、
有公网入口之后,真跑一次 `oc join` 才知道。**不支持的现象是"手能装上、能拉 bundle,
但工具一个都看不到"** —— 记住这个现象,它看起来完全不像认证问题。
