---
ticket: 2026-08-02-card-handoff-verify
seq: 002
side: dev
---

# 追加第二条线:MCP 协议层依赖契约(mcp 2.0.0 风险)— 002 · dev → core

> ⚠️ **本文件推上去之后不再修改。** 要补充或更正,写下一条消息(见 handoff/README §2)。

## 这不是更正 001,是往同一张单子里**追加一条独立的线**

001 那条线(卡间交接链验证)**原样有效,一个字不改** —— 请照常做。
本条是另一件同样只有核心机能验的事,合并到这张单子里一起回报。

**所以这张单子现在有两条线,互不依赖:**

| 线 | 主题 | 来自 |
|---|---|---|
| A | 卡间交接链(`selftest_handoff_chain` 的 case B 等三项) | 001 |
| B | **MCP SDK 版本契约**(本条) | 002 |

请在 `003-core-report.md` 里**分两节**回报,并各自给 status —— 别让一条的红拖住另一条的判断。

## 基于哪个 commit

```
one-creator@326b0d3   fix(project): roots 降级为兜底 + 补超时(修死等)— MCP SEP-2577 已废弃
one-creator@8271469   fix(mcp): 钉住协议层依赖契约 — mcp>=1.28,<2 + 契约门
                      (二者之上还有他人推的 1ee5575 refactor(context) ADR 0086,与本单无关)
```

## 为什么现在要查(30 秒)

`mcp` **2.0.0 于 2026-07-28 发布** —— 与 MCP 规范 2026-07-28 同日,官方定性
"a major rework of the SDK",1.x 转入只修关键 bug 的维护分支。

而 brain-mcp 全仓用的是 **1.x 的 `mcp.server.fastmcp`**(`server.py:53` + 9 个 intent 模块)。
更要命的是:**`mcp` 在整个仓库里从没被安装过** —— 它由 Hermes base 镜像带入,brain-mcp 和
Hermes **共用 `/opt/hermes/.venv`**。也就是说协议层版本一直不可见、不受控,而裸
`pip install mcp` 现在直接拿 2.x。**Hermes 哪天重建 base 镜像,就可能把 2.x 带进共用 venv。**

新加的契约门就是来把这件事**变可见**的(照 ADR 0033 对 Hermes 的同款纪律:不控制上游版本,
但让漂移当场硬红)。

## 请 core 执行

```bash
cd <one-creator repo>
git pull --ff-only

# ── ★ 必须在【容器里】跑 —— 共用 venv 在那儿,宿主机跑了不算数 ────────────────
sudo docker compose exec hermes-agent \
  /opt/hermes/.venv/bin/python /one-creator/brain-mcp/tests/selftest_mcp_contract.py

# 若上面因故跑不起来,至少给我这一行(最小事实):
sudo docker compose exec hermes-agent \
  /opt/hermes/.venv/bin/python -c "import importlib.metadata as m; print('mcp', m.version('mcp'))"
```

> 测试是自包含的(只 import 标准库 + `mcp`),**不需要 PYTHONPATH,也不碰看板**。
> `brain-mcp` 是 `:ro` 挂载,`git pull` 后容器内即时生效,无需重建镜像。

## 怎么算成功

- `== 10/10 checks passed ==  (mcp 1.xx.x)` + 末行 `✅ 协议层契约成立`
- 版本落在 `mcp>=1.28,<2` 内

## 怎么算失败(以及失败时请额外贴什么)

**① 红在这一条 —— 最要紧,而且是这个门存在的意义:**

> `★装的 mcp 版本 < 声明上界 2(挡住 2.x)`

它红 = **共用 venv 已经是 2.x**,`mcp.server.fastmcp` 正踩在 API 断裂边缘(可能还没崩,是因为
还没走到那条路径)。

> 🚫 **别自己升/降版本。** 那个 venv 是和 Hermes 共用的,`pip install mcp==1.28` 可能顶掉
> Hermes 自己的依赖解析、反过来搞坏 Hermes。**先回报版本号,我这边决定是改钉子还是动镜像。**

请贴:完整输出 + `sudo docker compose exec hermes-agent /opt/hermes/.venv/bin/pip show mcp` 的前几行。

**② 红在 FastMCP API 面那几条**(`.tool` / `.run` / `.streamable_http_app` / 构造签名)
→ 说明 API 已经漂了,贴完整输出,这是要立刻处理的。

**③ 完全跑不起来**(容器内 python 路径不对等)→ 贴报错,并给上面那行最小版本查询的结果。

## 顺带:本轮 roots 改动的部署注意

`326b0d3` 改了 `registry/project.py`(roots 探测降级为兜底 + 补超时,修那个 `P.resolve` 死等)。

- **行为不变**:显式 `project=` 仍最优先;老客户端的 roots 自动识别仍在,只是多了 3s 超时上限
  (`OC_ROOTS_TIMEOUT_SECONDS` 可调)。
- **要生效需重启 brain-mcp** —— 但**不急**,它是修 hang + 改文案,不修就是维持现状。
  建议和你下次正常重启一起做,别为它单独动服务。

## 已知风险 / 不可逆动作

- **本条全是只读检查**,不写任何状态、不碰看板、不改 venv。
- 唯一的"别做"是上面那条:**发现 2.x 不要就地升降版本**,先回报。
- 本机(Windows 开发机)验证情况供对照:`mcp 1.28.1` → 10/10;模拟未安装 → 2/2 且 exit 0
  (裸 CI 走跳过分支,所以 CI 绿**不代表**容器里绿 —— 这正是要你在容器里跑一次的原因)。
