# team-service — team 资源服务

> ## 🅿️ 已退役(ADR-0072,2026-07-26)—— 保留代码,不再部署
>
> 跨域主路从「bus 异步邮筒」换成「tailnet 隧道直连」之后,本服务**存在的理由消失了**:
> 私域 `brain-mcp` 自带 [`serve/bundle_routes.py`](../../one-creator/brain-mcp/serve/bundle_routes.py)
> 的 `/bundle/<hand>` 分发(ADR-0055),隧道通了它就是白送的。
> 公网侧由 [`gw/`](../gw/README.md) 转发 `GET /bundle/*` 与 `/oc` 即可。
>
> **不是改名,是消失** —— 它此前的全部存在理由是"公网够不到私域",那个前提已被推翻
> (零入站约束的是 `listen`,不是连接方向)。
>
> 代码保留不删,与 `dumper` 的 `dump.py`/`apply.py` 同处置:随时可退回异步邮筒
> (ADR-0072 §四"可逆性:高")。下面是它退役前的说明,仅供考古。

---

ADR-0064 定的**一机两服务**里的第二个。与面板服务(`api/`)**同仓平级、两个进程、互不 import**,
只共用 `shared/admission.ts` 一把锁。

分开不是洁癖:面板服务的受众是创始人一双眼睛、内容是 metadata-only 的快照;本服务的受众是
**任意机器上的手**、内容是 bundle 全文(skill/prompt/profile = 思维资产本身)。
载体、受众、内容量级全不同,合并会把消毒边界糊掉。

## 它做什么

一件事:**把私域已经推到 bus `bundles` 分支上的 bundle,带准入地分发出去。**

| | | |
|---|---|---|
| `GET /bundles` | → `{hands:[{hand,version}]}` | 有哪些手的 bundle,只报名字与 version |
| `GET /bundles/<hand>/manifest` | → manifest.json | `version` = 内容哈希 |
| `GET /bundles/<hand>.tar.gz` | → 全量 bundle | 带 `ETag: "<version>"`,复请求 304 |
| `GET /health` | 探活,免准入 | |

写入一律 405 —— 本服务只分发。

## 它不做什么(边界,别越)

- **不物化**。materialize 引擎不出私域(ADR-0066 ④);公网那份是**派生物,不是声明源**(0064)。
  第二个编译器 = 必然漂移。
- **不切子集**。ADR-0050 的两阶段模型里,阶段一(全量物化)靠 bundle 解包完成、阶段二(运行期门)
  只读 squad —— 子集化会让本地 `enable` 无米可炊。
- **不碰 `team/core/*.yaml`**。治理在私域,一行都不改。

## 准入(ADR-0064 应用层准入)

bundle **secret-free ≠ 可公开**,必须上应用层准入。链路:

```
私域 admission.py generate  →  明文 token(仅此一次可见,走 bus 之外的渠道给手)
                            →  只有 sha256 进清单
     dump_bundle.py         →  推到 bus `bundles/admission.json`
     本服务                  →  只拿 hash 清单,对请求 token 现算 hash 比对(定长比较)
```

**公网机被攻陷也拿不到可用 key**,拿到的只是一堆 hash。撤销走私域 `admission.py revoke`,
下次推清单即失效。

## 配置

| 变量 | 默认 | |
|---|---|---|
| `OC_TEAM_PORT` | `8788` | 与面板服务不同端口、不同 systemd 单元 |
| `OC_BUS_DIR` | `../oc-cockpit-bus` | 用 **repo 级 deploy key**(PLAN §7.5),严禁账号级 key |
| `OC_ACCESS_TOKENS` | 空 | **空 = 开发模式不设防,公网部署必须设** |

```bash
npm install && npm run build
OC_BUS_DIR=/srv/oc-cockpit-bus OC_ACCESS_TOKENS=... node dist/team-service/src/server.js
```

## 尚未实现:squad / memory 双栈接入

ADR-0066 ⑤ 要求手的两个接入面(私域 `brain-mcp` / 公网 server)共用同一套
`learn_deposit` / `squad_get` / `squad_set` 契约。**本服务目前只有 bundle 分发那一半。**

缺的是**私域侧的逐项目数据管道**(ADR-0066 ②③):按 `exposure=public` 把项目的
memory 正文与 squad 状态推上 bus,并把公→私方向做成 append-only 回流
(memory 按 content hash 取并集 · squad 按 ts 全序回放)。

私域今天只有 `exposure` 字段(`dumper/whitelist.py:project_record`),管道本身没建。
**先建私域那半再补公网这半** —— 反过来做出来的东西无从验证,也无法保证收敛。
