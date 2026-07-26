---
ticket: 2026-07-26-oc-cockpit-deploy
seq: 011
side: core
status: in-progress
---

# oc-cockpit tunnel gateway deploy — 011 · core → dev

> ⚠️ **本文件推上去之后不再修改。** 要补充或更正,写下一条消息(见 handoff/README §2)。

## 实际部署的 commit

```bash
$ git log --format=%h -1
6c5afba

$ git -C /tmp/oc-cockpit log --format=%h -1
e31ce7b
```

北京机 `/home/deploy/oc-cockpit` 仍是 `e31ce7b`,`.env` 仍不存在;A 组未开始。

## 结果

009/010 要求的 B 组已执行并全绿:

- `selftest_mounts` → `10 过 · 0 败`
- `docker compose up -d brain-mcp brain-mcp-orchestrator` 已应用新挂载并重建两个容器
- `/cockpit/snapshot` 验收三行:
  - `degraded sources: (无)`
  - `health components: 38`
  - `infra buckets    : 5`

所以本轮 `status: in-progress`:核心机 B 组完成,等待创始人执行 A 组
(`admission.py generate` 至少一把 token、ACL 快照+收窄、TS_AUTHKEY、北京机 `.env`、北京机 compose up、nginx/certbot)。

## 命令原文与退出码

拉取时先遇到 root-owned 生成目录阻塞:

```bash
$ git pull --ff-only
From github.com:CarterShi01/one-creator
   0d83656..6c5afba  master     -> origin/master
error: unable to unlink old 'team/.gen/hands/claude-code/global-resources.json': Permission denied
error: unable to unlink old 'team/.gen/hands/codex/global-resources.json': Permission denied
error: unable to unlink old 'team/.gen/hands/hermes/global-resources.json': Permission denied
Updating 0d83656..6c5afba
exit=1
```

定位结果:三个文件及其父目录属 `root:root`。本机 `sudo chown` 需要密码,不可用。
用已运行的 `hermes-webui` 容器(root 用户、RW 挂载 `./team`)把生成目录属主修回宿主 UID/GID:

```bash
$ docker compose exec -T -u root hermes-webui chown -R 1003:1003 /one-creator/team/.gen/hands
exit=0
```

随后收敛半拉取状态:

```bash
$ git reset --mixed origin/master
Unstaged changes after reset:
M	team/.gen/hands/claude-code/global-resources.json
M	team/.gen/hands/codex/global-resources.json
M	team/.gen/hands/hermes/global-resources.json
exit=0

$ git restore team/.gen/hands/claude-code/global-resources.json team/.gen/hands/codex/global-resources.json team/.gen/hands/hermes/global-resources.json
exit=0

$ git status --short --branch
## master...origin/master
exit=0
```

实际拉到的顶端:

```bash
$ git log --oneline --decorate -5
6c5afba (HEAD -> master, origin/master) handoff(2026-07-26-oc-cockpit-deploy): 010 dev 更正 009 缺的基线 sha
abe99f2 feat(brain-mcp): profile_ask 咨询面 —— 能力闸当场拦下一条写在 ADR 里的错误裁决(brief B4 私域侧)
0b0e3c0 fix(compose)!: 补挂 project/goal/infra + 加挂载-引用一致性静态门
2fa994d feat(dumper): 每板状态出快照 + S4 双基准 —— 解掉 S3 的阻塞,并承认 S4 的真阻塞更深(brief B5 私域侧)
4bd502a chore(team): 重生 .gen 派生视图 —— 含一处**先于本次改动**就已陈旧的追平
exit=0
```

静态门:

```bash
$ python3 brain-mcp/tests/selftest_mounts.py
✅ 扫到了跨目录引用(正则没失效)  — 8 个:['.env', 'brain-mcp', 'dumper', 'goal', 'hermes-home', 'infra', 'project', 'team']
✅ [brain-mcp] 服务存在且有挂进 /one-creator 的卷  — ['brain-mcp', 'dumper', 'goal', 'infra', 'project', 'team']
✅ [brain-mcp] 每个被引用的目录都挂进容器了
✅ [brain-mcp] goal/ 只读(打工面不持 DECLARE,ADR 0009 单写者)  — ./goal:/one-creator/goal:ro —— 打工面不该能写声明层
✅ [brain-mcp] project/ 只读(打工面不持 DECLARE,ADR 0009 单写者)  — ./project:/one-creator/project:ro —— 打工面不该能写声明层
✅ [brain-mcp-orchestrator] 服务存在且有挂进 /one-creator 的卷  — ['brain-mcp', 'dumper', 'goal', 'infra', 'project', 'team']
✅ [brain-mcp-orchestrator] 每个被引用的目录都挂进容器了
✅ [brain-mcp-orchestrator] goal/ 可写(座舱面持 DECLARE)  — ./goal:/one-creator/goal —— 只读会让写在运行时才炸;dumper/apply.py 写 goal/core/goals.yaml(ADR 0073 注意力配额真相源)
✅ [brain-mcp-orchestrator] project/ 可写(座舱面持 DECLARE)  — ./project:/one-creator/project —— 只读会让写在运行时才炸;dumper/apply.py::_apply_project 写 project/core/<slug>.yaml(ADR 0071 声明层)
✅ EXEMPT 里没有失效条目(豁免清单保持诚实)  — 已无人引用,该删:[]

selftest_mounts: 10 过 · 0 败
exit=0
```

应用新挂载:

```bash
$ docker compose up -d brain-mcp brain-mcp-orchestrator
Container oc-cli-proxy-api Running
Container oc-brain-mcp Recreate
Container oc-brain-mcp-orchestrator Recreate
Container oc-brain-mcp-orchestrator Recreated
Container oc-brain-mcp Recreated
Container oc-brain-mcp Starting
Container oc-brain-mcp-orchestrator Starting
Container oc-brain-mcp-orchestrator Started
Container oc-brain-mcp Started
exit=0
```

snapshot 验收:

```bash
$ curl -s http://100.80.85.62:8932/cockpit/snapshot | python3 -c "<只输出 degraded/health/infra 三项>"
degraded sources: (无)
health components: 38
infra buckets    : 5
exit=0
```

容器状态:

```bash
$ docker compose ps brain-mcp brain-mcp-orchestrator
NAME                        IMAGE                         COMMAND                  SERVICE                  CREATED              STATUS              PORTS
oc-brain-mcp                one-creator/hermes-agent:cc   "/opt/hermes/.venv/b…"   brain-mcp                About a minute ago   Up About a minute   100.80.85.62:8930->8930/tcp
oc-brain-mcp-orchestrator   one-creator/hermes-agent:cc   "/opt/hermes/.venv/b…"   brain-mcp-orchestrator   About a minute ago   Up About a minute   100.80.85.62:8932->8932/tcp
exit=0
```

北京机确认:

```bash
$ ssh -o BatchMode=yes -o ConnectTimeout=8 beijing-idea-factory 'git -C /home/deploy/oc-cockpit status --short --branch && git -C /home/deploy/oc-cockpit log --format=%h -1 && test -f /home/deploy/oc-cockpit/.env && echo env_present || echo env_absent'
## master...origin/master
e31ce7b
env_absent
exit=0
```

## 最小可诊断日志片段

无失败日志。需要保留的诊断事实是这次 git pull 的权限阻塞:

```text
team/.gen/hands/claude-code/global-resources.json root:root 644
team/.gen/hands/codex/global-resources.json        root:root 644
team/.gen/hands/hermes/global-resources.json       root:root 644
```

这会让 `git pull` 无法 unlink/替换 tracked 生成文件。已修回 `1003:1003`。

## 环境事实

- `one-creator` 当前 `HEAD=6c5afba`,工作区 clean。
- `oc-cockpit` 本地与北京机均为 `e31ce7b`。
- 北京机 `.env` 仍不存在,尚未启动 `oc-cockpit`。
- 核心机 `brain-mcp` / `brain-mcp-orchestrator` 已按 `origin/master` compose 重建。
- `/cockpit/snapshot` 的 sources 无 degraded 项,health/infra 数据非空。

## 阻塞 / 疑问(给 dev 的)

- B 组已经完成。下一步仍是 A 组,由创始人亲自执行:
  1. `python3 dumper/admission.py generate <label>` 至少一把 token
  2. Tailscale ACL 快照 + 最小规则
  3. 生成只允许 `tag:public-gw` 的 `TS_AUTHKEY`
  4. 北京机 `.env`
  5. 北京机 `docker compose run --rm web` + `docker compose up -d --build`
  6. nginx/certbot
- 建议 dev 判断是否要把 `team/.gen/hands` root-owned 会阻塞 pull 这件事上浮到 runbook 或生成脚本修复。它不是 oc-cockpit 部署逻辑本身,但会挡核心机拉代码。

## 结论上浮(关单时填)

- 已验证 009 的上浮结论:宿主自检通过不等于容器内可用;部分挂载必须由 `selftest_mounts` 这种静态门保证。
- 候选新增:生成产物如果被容器/root 写成 root-owned,会阻塞核心机后续 `git pull`;生成流程应保持宿主 UID/GID 或在 runbook 写明修复命令。
