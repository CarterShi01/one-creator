"""brain-mcp · reachability — 派发可达性硬门(ADR 0061 ⑨,确定性规则,不过 LLM)。

规则一句话:**远程手 + 非 t2 项目 = 拒派**(该项目无 git remote,跨机手够不着它的工作副本;
跨机介质=git 是 cc-codex 协作铁律)。同机手任何档位放行;t2 项目任何手放行。

手的机器归属(locality)三级判定,前者优先:
  1. 实例级 env `OC_HAND_LOCALITY=local|remote` —— 部署侧显式声明(如给远程手专用实例设 remote);
  2. 客户端 IP 启发(HTTP transport 时从 ctx 取 client host):loopback/docker 网段/OC_TS_IP(本机
     tailnet 自身)= local,其余 = remote;OC_LOCAL_IPS 可补白名单(逗号分隔);
  3. 取不到(stdio/内部调用/结构变化)→ 未知:默认 **fail-open 当 local**(不误伤既有本机手),
     `OC_REACH_GATE=strict` 时当 remote(收紧)。
门总开关:`OC_REACH_GATE=off|0` 关(默认开);拒派返回可读原因,绝不静默。
项目 substrate 只读 registry 声明(推导归 host 侧 ensure/doctor;容器内文件系统不可信)。
"""
import ipaddress
import os

import projects_registry as R

_DOCKER_NETS = ("172.16.0.0/12",)   # docker 默认 bridge 段(同宿主容器间调用)


def _local_hosts():
    hosts = {"127.0.0.1", "::1", "localhost"}
    ts = os.environ.get("OC_TS_IP", "").strip()
    if ts:
        hosts.add(ts)
    extra = os.environ.get("OC_LOCAL_IPS", "")
    hosts |= {h.strip() for h in extra.split(",") if h.strip()}
    return hosts


def _client_host(ctx):
    """尽力从 FastMCP Context 掏 HTTP client host;任何一层结构不在 → None(未知)。"""
    try:
        req = ctx.request_context.request          # starlette Request(HTTP transport)
        return getattr(getattr(req, "client", None), "host", None)
    except Exception:
        return None


def locality(ctx):
    forced = os.environ.get("OC_HAND_LOCALITY", "").strip().lower()
    if forced in ("local", "remote"):
        return forced
    host = _client_host(ctx)
    if host is None:
        return "remote" if os.environ.get("OC_REACH_GATE", "").lower() == "strict" else "local"
    if host in _local_hosts():
        return "local"
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_loopback or any(ip in ipaddress.ip_network(n) for n in _DOCKER_NETS):
            return "local"
    except ValueError:
        pass
    return "remote"


def substrate(slug):
    """项目底座档位:**只信 registry 声明**(+ git_remote 兜底)。None=未知。
    刻意不在此就地推导:server 跑在容器里,容器文件系统 ≠ host 真相(live 实测:t2 项目被
    容器视角误判 t0)。推导只归 host 侧(oc-init/ensure 写声明,doctor --drift 抓漂移)。"""
    rec = R.read(slug) or {}
    sub = rec.get("substrate")
    if not sub and rec.get("git_remote"):
        sub = "t2"
    return sub


def gate(slug, ctx):
    """领活前的可达性门:放行 → None;拒派 → 带可读原因的 error dict(手/看板都读得懂)。"""
    mode = os.environ.get("OC_REACH_GATE", "on").lower()
    if mode in ("off", "0", "false"):
        return None
    if locality(ctx) != "remote":
        return None
    sub = substrate(slug)
    if sub == "t2":
        return None
    if sub is None and mode != "strict":
        return None   # 未知底座 fail-open(strict 才拒)
    return {
        "error": "unreachable",
        "gate": "reachability (ADR 0061 ⑨)",
        "project": slug,
        "substrate": sub or "unknown",
        "reason": (f"拒派:远程手 × 项目 '{slug}' substrate={sub or '未知'}(非 t2)——项目无 git remote,"
                   f"跨机手够不着其工作副本(跨机介质=git)。解:①给项目配 remote 升 t2 后重跑 "
                   f"oc-init/registry 刷新;②改派本机手;③如判定有误,设 OC_HAND_LOCALITY=local 或 "
                   f"OC_LOCAL_IPS 补白名单。"),
    }
