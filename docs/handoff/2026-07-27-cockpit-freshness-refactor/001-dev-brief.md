---
ticket: 2026-07-27-cockpit-freshness-refactor
seq: 001
side: dev            # dev = Windows 开发机
---

# 座舱数据新鲜度重构(原地读实时 / 探测类落盘)— 001 · dev → core

> ⚠️ **本文件推上去之后不再修改。** 要补充或更正,写下一条消息(见 handoff/README §2)。

## 这次改了什么(30 秒版)

按创始人定的分类框架 —— **「数据是原地更新的,还是要探测才知道的」** —— 重排了座舱的读取策略:

| | 判据 | 成员 | 处理 |
|---|---|---|---|
| **A 类** | 真相就存在文件/sqlite 里,读它是毫秒级 | kanban·boards·projects·areas·goals·team·focus·memory·notebook | **实时读,去掉 20 秒缓存** |
| **B 类** | 不主动探就不知道,读它要 subprocess/网络 | health·infra·usage | **cron 落盘,请求侧只读** |

一句话:**缓存只允许用来省"探测",绝不允许用来省"读文件"。**

完整规格见 [`docs/briefs/cockpit-freshness-realtime-vs-probe-spec-and-plan.md`](../../briefs/cockpit-freshness-realtime-vs-probe-spec-and-plan.md)。

**三个被修掉的实际问题**(不是重构,是 bug):

1. **usage 在 HTTP 请求路径上写状态**。`sweep()` 会推进 last-seen 游标,于是
   **面板和记账 cron 抢同一份增量,谁先跑谁消费掉** —— 用量账本可能因为有人打开了面板而少记。
   面板显示的也是"自上次快照构建以来"的增量,随轮询周期漂移,没有口径意义。
2. **infra 源每个快照请求跑 38 次探测**(含多次 `docker ps` + 一次 `docker exec` 钻进别的容器)。
   这是 003 只搬了 health、漏掉的同源问题。**注意:它不会再引发 fork bomb** ——
   003 的自指拒绝 + 跨进程再入保险是路径无关的,已经兜住;这是性能负担,不是安全事故。
3. **20 秒快照 TTL 是纯负债**。面板轮询 120s > TTL 20s → 缓存**一次都命中不了**(零收益),
   却带来一个一致性窗口:你刚 block 一张卡,面板 20 秒内还显示 ready。

顺带修掉两处"不会响的报警":
- `adapters/health.selftest()` 调的是 003 里**已被删掉**的函数(即它一直是坏的),
  而它**从来没被任何入口调用过**,所以没人发现。已修好并接进 `snapshot.selftest()`。
- health 与 infra_view 对同一个落盘文件**各拼各的路径**,上游一搬家就静默失效。已加断言钉住。

## 基于哪个 commit

```
one-creator@<本条 push 后的 sha>   本次重构;前置 4ae43e0(003 的 health 落盘 + 再入保险)已在核心机
oc-cockpit@(不涉及)               本次**不碰**公网仓,前端轮询维持 120s
```

## 请 core 执行

```bash
cd ~/one-creator && git pull --ff-only

# ── 1. 自检(全部应 rc=0)────────────────────────────────────────────────────
python3 infra/ops/doctor.py --selftest        ; echo "doctor rc=$?"
python3 dumper/dump.py --selftest             ; echo "dumper rc=$?"
python3 dumper/apply.py --selftest            ; echo "apply  rc=$?"
python3 brain-mcp/serve/cockpit_routes.py     ; echo "routes rc=$?"
python3 brain-mcp/serve/cockpit_routes.py --health-selftest   # 应打印 ok

# ⚠ 不要跑 `sweep.py --selftest` —— 见文末"已知风险"第 1 条。

# ── 2. 播种两份落盘(首次必须,否则面板会显示"拿不到")──────────────────────
python3 infra/ops/doctor.py --no-alert        # 写 infra/.state/health.json
docker exec oc-hermes-agent python3 /one-creator/team/team-ops/usage/sweep.py
# ↑ 写 $HERMES_HOME/projects/one-creator/usage-sweep-state.json

# 确认两份都在
python3 -c "
import json
r = json.load(open('infra/.state/health.json'))['results']
print('health 条数:', len(r))
print('含 freshness_hours 键:', 'freshness_hours' in next(iter(r.values())))
"
ls -la hermes-home/projects/one-creator/usage-sweep-state.json

# ── 3. 换 crontab 的 doctor 刷新行:*/15 → 每小时 ────────────────────────────
crontab -l | grep doctor        # 先看现状,确认原来那行长什么样
# 编辑:把 `*/15 * * * * ... doctor.py --no-alert ...` 换成 `0 * * * * ... doctor.py --no-alert ...`
# ★ 是**替换**那一行,不是新增。`0 10 * * * ... doctor.py`(每日告警)那行保持不动。
crontab -l | grep doctor        # 改完再看一遍

# ── 4. 重启座舱面(★ 需创始人点头,会短暂中断面板)────────────────────────────
docker compose up -d brain-mcp brain-mcp-orchestrator
docker compose restart brain-mcp-orchestrator

# ── 5. 验证 ────────────────────────────────────────────────────────────────
# 5a. 缓存应恒为 miss(TTL 已默认关掉)
curl -s -D- -o /dev/null http://127.0.0.1:8932/cockpit/snapshot | grep -i x-oc-cache

# 5b. 单次构建耗时(基线 < 1s;连打 5 次看中位数)
for i in 1 2 3 4 5; do
  curl -s -o /dev/null -w '%{time_total}\n' 'http://127.0.0.1:8932/cockpit/snapshot?refresh=1'
done

# 5c. 三个 B 类源都应 ok=true
curl -s http://127.0.0.1:8932/cockpit/snapshot | python3 -c "
import sys, json
s = json.load(sys.stdin)
for k in ('health', 'infra', 'usage', 'kanban'):
    v = s['sources'][k]
    print(k, 'ok=', v['ok'], (v['error'] or '')[:60])
print('infra 条目数:', sum(len(r) for r in s['infra']['buckets'].values()))
print('health 组件数:', len(s['health']['components']), s['health']['summary'])
print('cost._stale:', s['cost'].get('_stale'))
"

# 5d. 进程数应回到正常量级(和 003 之后对比)
pgrep -c -f python3 ; docker stats --no-stream oc-brain-mcp-orchestrator
```

## 怎么算成功

- 五个自检全部 `rc=0`。
- `X-OC-Cache` 恒为 **`miss`**(TTL 已默认 0;若看到 `hit`,说明环境里设了 `OC_COCKPIT_SNAPSHOT_TTL`)。
- 5b 的耗时中位数 **< 1s**。
- 5c 里 `health` / `infra` / `usage` 三个源 **`ok=True`**;`infra 条目数` = 38;`health 组件数` = 38。
- `crontab -l | grep doctor` 显示 **`0 * * * *`** 那行 + `0 10 * * *` 那行,**没有** `*/15`。
- **一致性验收(本次重构的真正目的)**:改一次 `dumper/focus.yaml` 或 complete 一张卡,
  下一次面板轮询(≤120s)必须看到新值 —— 不应再有"20 秒内还是旧的"那个窗口。

## 怎么算失败(以及失败时请额外贴什么)

- **5b 耗时 > 1s**:贴 5 次的完整耗时 + 下面这条逐源打点的输出。
  **不要用"加回缓存"来掩盖**(那会把本次的前提推翻);首要嫌疑是 `memory`/`notebook`
  (扫目录,成本随文件数增长)。
  ```bash
  python3 -c "
  import sys, time
  sys.path.insert(0, 'dumper')
  import _bootstrap
  from adapters import kanban, memory, notebook, projects, team, focus, health, infra, usage
  for n, f in [('kanban', lambda: kanban.digest()), ('memory', memory.index),
               ('notebook', notebook.index), ('projects', projects.index),
               ('team', team.roster), ('focus', focus.read),
               ('health', health.components), ('infra', infra.buckets), ('usage', usage.read)]:
      t = time.time()
      try:
          f()
          print(n, round(time.time() - t, 3), 's')
      except Exception as e:
          print(n, round(time.time() - t, 3), 's  FAILED', type(e).__name__)
  "
  ```
  > 这段我在开发机跑通过(那边缺 hermes/落盘,所以多数源报 FAILED —— 那是本机环境,
  > 不代表脚本坏)。核心机上应当全部有耗时数字。
- **某个源 `ok=false`**:贴该源的 `error` 全文。`health`/`infra` 红 → 第 2 步的 doctor 没跑成;
  `usage` 红 → 第 2 步的 `docker exec` 没跑成(贴那条命令的完整输出)。
- **自检红**:贴自检输出里 `✗` 开头的全部行(它们自带原因)。

## 已知风险 / 不可逆动作

1. **⚠ 不要在核心机跑 `python3 team/team-ops/usage/sweep.py --selftest`。**
   它会调用真的 `sweep()`,而那**会推进真实游标、消费掉一次增量**。
   这是本次之前就存在的行为(没在本次动它),但既然现在知道了就别踩。
   落盘往返的断言我已在本机用临时目录验过,不需要在生产重跑。
2. **第 4 步重启会短暂中断面板** —— 需创始人点头再做。
3. **第 3 步是替换 crontab 行,不是新增**。两行都留着的话,每 15 分钟仍会跑一次
   (虽然不会告警,但白烧 CPU,且与本次"降到每小时"的决策不符)。
4. **首次没播种落盘 → 面板的体检/基建/用量三块会显示"拿不到"。**
   这是**设计内的降级**(拿不到就说拿不到,不拿空值冒充健康),不是故障 ——
   但也正因为如此,第 2 步不能省。
5. 本次**不涉及** `oc-cockpit`,公网侧不需要发版。

## 顺带说明:两个没做的事(创始人已拍板)

- **公网 `mcp.` 网关维持连 `:8932`(座舱面全权)** —— 创始人确认"符合预期"。
  记录在 brief §9,含"什么条件下要重开这个议题"。
- **前端轮询维持 120s** —— 轮询周期与数据新鲜度是两件事;去掉 TTL 后,
  每次轮询拉到的就是实时数据。理由存档在 brief §7.1。
