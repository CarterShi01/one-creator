# infra/ — 交付与运维执行面(build · compose · deploy · probe)

> 🧭 架构/现状见 [`docs/design/6-infra/infra.md`](../docs/design/6-infra/infra.md)。**本文只讲怎么用。**
<!-- design-ref: infra -->

**声明不在这里。** Machine / Hand / Component / 断言 / 规程五张表和读取它们的代码住
[`oc_app/domains/infra/`](../oc_app/domains/infra/README.md) —— 它们是领域事实,归拥有它们的域。

这个目录只装**把系统真的跑起来、并拿探针确认它还跑着**的东西:

| 目录 | 装什么 |
|---|---|
| `build/` | 镜像构建:hermes-agent / hermes-webui 的 CC overlay、lark-mcp、derper、happy-server,以及给 vendor 打的 tracked patch |
| `compose/` | 主栈之外的副栈 compose(derper · happy relay) |
| `deploy/` | `up.sh`(整栈起停入口)· `ensure_api_server.sh` · nginx 站点模板 |
| `governance/` | `doctor.py`(对照声明查现实,红则飞书告警)· `infra_view.py`(人读产能视图)· `learning_heartbeat.sh` |

## 为什么声明搬走了、探测留下

`doctor.py` 从**宿主 crontab** 跑,在容器之外,它要做的是 `docker ps`、`crontab -l`、连端口 ——
这些只有宿主答得出。它读声明,但不拥有声明。

判据是「谁拥有这项事实与生命周期」:「系统应该长什么样」是声明,归域;
「它现在实际什么样」是一次探测的结果,归这里。

## 怎么跑

```bash
./infra/deploy/up.sh                          # 构建 + 拉起整栈
python3 infra/governance/doctor.py            # 体检;红则退出 1 + 飞书告警
python3 infra/governance/doctor.py --no-alert # 只打印
python3 infra/governance/infra_view.py        # 人读产能视图(现场探测)
python3 infra/governance/infra_view.py --landed   # 不探测,读 doctor 落盘的结果
```

改声明、校验声明、重生成全景,全在域那边:

```bash
python3 oc_app/domains/infra/assets/infra-ops/validate.py
python3 oc_app/domains/infra/assets/views/gen_system_view.py --check
```

## 谁管

日常入口是 `infra-manager` profile:founder 可从 Cockpit 显式「管理基建」调用,或
`hermes -p infra-manager chat`。脚本只作确定性工具与 break-glass;故障时人可以直跑,
但结果必须回写声明。
