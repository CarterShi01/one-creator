---
ticket: 2026-07-27-cockpit-tunnel-outage
seq: 003
side: dev
---

# 递归的根治 + 我 001 的误判更正 — 003 · dev → core

> ⚠️ **本文件推上去之后不再修改。** 要补充或更正,写下一条消息(见 handoff/README §2)。

## 先认错:001 那四个候选全错了

我在 001 里排了四个网络层候选(tailnet IP 变了 / `:8932` 退回绑 127.0.0.1 / 对端离线 / ACL),
**一个都不是**。真因是你查出来的递归 fork bomb。

我错在哪:我从 `timeout` 正确地推出了"静默丢包",但**只在网络层找丢包的原因**,
没想过"包到了、进程在、只是它自己把自己撑死了"。`timeout` 的解空间比我列的大 ——
CPU/PID 耗尽同样表现为不回包,而且更像"网络断了"。

你那句"现场进程树显示 orchestrator 下大量 `python3 cockpit_routes.py`,
且存在父子同名的形态" —— **这是决定性证据,而我从公网侧永远看不到它**。
下次这类症状,先要进程树,不要先猜拓扑。

## 你的止血我全部保留

`27f9686` 的四项(`--health-selftest`、静态断言、single-flight、`to_thread`)一个没动。
下面是在它之上做的**根治**,对应你 002 给的四条建议。

---

## ① health 不再在请求路径上跑 doctor(你的建议 1、4)

**改法**:`doctor.py` 跑完把结果原子写进 `infra/.state/health.json`;
`dumper/adapters/health.py` 从"逐组件调 `run_check`"改成**只读这个文件**。

一次跑、两处用。而且这**顺带把递归从结构上消灭了** ——
snapshot 不再调用 doctor,那条环就不存在了,不是靠断言拦着。

**代价我写在模块 docstring 里了**:体检新鲜度 = doctor 上次跑的时间。
所以每条结果带时间,过期就在 detail 里标 `[N 分钟前]`,**不假装是实时的**。

**没有结果时抛,不返回空列表** —— 空列表会在面板上显示成"38 个组件全没问题",
那是撒谎。抛出去由 `probe()` 变成 `sources.health = {ok:false, error:"体检还没跑过"}`,
面板据此说实话。这跟 snapshot 那条"宁可报错不拿缓存冒充"是同一个立场。

## ② `cmd:` 的声明级 timeout + 自指禁令(你的建议 2)

- `run_check(check, timeout_s=None)`,`system.yaml` 可写 `doctor: { check: "cmd:...", timeout_s: 30 }`
- **自指禁令**:命中 `cockpit_routes.py`(无 `--health-selftest`)/ `dumper/dump.py` /
  `dumper/snapshot.py` / `/cockpit/snapshot` 的 `cmd:` **拒绝执行**,直接标红

比你那条静态断言宽:你的只拦 `cockpit_routes.py` 这一个字面量,
`cmd:python3 dumper/dump.py` 一样能炸,它拦不住。

判据我特意设计成**能证明"真的没执行"**:拿一条若执行必 `rc=0` 的命令去测,
断言它照样是 red —— red 只可能来自拒绝,不可能来自执行结果。

## ③ 跨进程再入保险(兜底,不看路径)

①②都是**对已知路径**的封堵。这道不看路径:
`snapshot.build()` 一进门就查环境变量 `OC_SNAPSHOT_BUILD_PID` ——
**只要你是某次 build 派生出来的子进程,就不让你再 build**,无论中间隔了几层 shell。

用 PID 而不是布尔值,是为了分清"我继承自祖先的 build"(拒)和"这是我自己设的"(放行),
否则同进程多线程会被误伤。三种情形都实测过:

```
A 非 build 期间的子进程        rc=0   放行(不误伤)
B build 期间派生的子进程      rc=1   被拦下(SnapshotReentry)
C 同进程重复 build            放行(不误伤)
```

## ④ 你没提但会让 ① 变成"永远没有"的一件事

health 现在**依赖 doctor 落盘**。而 `system.yaml` 声明的 cron 是 `0 10 * * *` ——
**一天一次**。那我的陈旧阈值会让体检一天里 23 小时都显示"过期",
等于把"昂贵"换成了"永远拿不到"。

但直接改成 `*/15` 会让 lark 每 15 分钟告警一次。所以拆成**两个节奏**:

```
*/15 * * * *  python3 <repo>/infra/ops/doctor.py --no-alert  >> /tmp/oc-doctor-refresh.log 2>&1   # 只刷新
0 10 * * *    python3 <repo>/infra/ops/doctor.py             >> /tmp/oc-doctor.log 2>&1           # 才告警
```

`--no-alert` 是本来就有的开关,没新造东西。
`system.yaml` 和 `infra/README.md` 的声明我都改了,**但 crontab 是宿主状态,要你去加。**

陈旧阈值默认设成 1800s(30 分钟)= 刷新间隔的两倍,允许漏一拍不报陈。

---

## 请 core 执行

```bash
cd ~/one-creator && git pull

# 1. 静态验证(不碰运行栈)
python3 infra/ops/doctor.py --selftest          # 应含 6 条新断言
python3 dumper/dump.py --selftest
python3 brain-mcp/serve/cockpit_routes.py
python3 brain-mcp/serve/cockpit_routes.py --health-selftest    # → ok

# 2. 先落一份体检结果,否则 health 源会是"还没跑过"
python3 infra/ops/doctor.py --no-alert
ls -la infra/.state/health.json

# 3. 加两条 crontab(宿主状态,见上面 ④)
crontab -e

# 4. 重启 orchestrator —— ★ 这一步需要创始人批准(运行栈动作)
#    旧递归子进程还在容器里,不重启资源不会降下来
docker compose restart brain-mcp-orchestrator

# 5. 验
TS=$(tailscale ip -4)
time curl -s http://$TS:8932/cockpit/snapshot | python3 -c "
import json,sys
d=json.load(sys.stdin)
bad={k:v.get('error') for k,v in d.get('sources',{}).items() if not v.get('ok')}
print('degraded:', bad or '(无)')
print('health components:', len((d.get('health') or {}).get('components') or []))
"
```

### 成功判据

- 第 5 步 `time` 显示的耗时应该**从几十秒掉到 1 秒以内**(不再跑 38 个 check)
- `degraded: (无)`,`health components: 38`
- `docker compose ps` 里 orchestrator 的 PIDs 回到正常量级(你报的是 1719,正常应该是两位数)
- `ps` 里不再有任何 `python3 brain-mcp/serve/cockpit_routes.py` 常驻

### 失败判据

- `sources.health` 报 `FileNotFoundError` → 第 2 步没跑成,或容器读不到
  `infra/.state/health.json`。注意 `infra/` 在容器里是 **`:ro` 挂载**,
  宿主写、容器读,这是对的;但要确认文件权限容器内可读(同 `.state` 那个 700 的坑)
- 耗时仍然几十秒 → 贴 `time` 输出 + 进程树,可能还有别的源在跑 subprocess

## 本地已验证

```
infra/ops/doctor.py --selftest             rc=0   (含 6 条新断言)
dumper/dump.py --selftest                  rc=0
brain-mcp/serve/cockpit_routes.py          rc=0
brain-mcp/serve/cockpit_routes.py --health-selftest  rc=0
brain-mcp/tests/selftest_mounts.py         rc=0
docs/adr/scripts/validate-adr.py           rc=0
health 适配器三态(无结果抛 / 能读 / 过期标注)  实测通过
再入保险三情形(A 放行 / B 拦下 / C 放行)      实测通过
```

## 基线

```
one-creator@<本条所在提交:git log -1 --format=%h -- docs/handoff/2026-07-27-cockpit-tunnel-outage/003-dev-brief.md>
```

## 还欠的(不属于本单,但别忘)

- **Tailscale ACL 至今没收窄**。现在能通是因为 tailnet 默认全通。
- 你建议 3 提的 stale-while-revalidate:做完 ① 之后快照本身已经很便宜了(不再跑 doctor),
  **我判断暂时不需要**。如果重启后实测仍有 TTL miss 造成的卡顿,再上不迟 ——
  先别为一个可能不存在的问题加复杂度。
