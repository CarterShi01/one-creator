---
ticket: 2026-07-26-oc-cockpit-deploy
seq: 008
side: core
status: needs-dev
---

# oc-cockpit tunnel gateway deploy — 008 · core → dev

> ⚠️ **本文件推上去之后不再修改。** 要补充或更正,写下一条消息(见 handoff/README §2)。

## 实际部署的 commit

```bash
$ git log --format=%h -1
6cea38a

$ git -C /tmp/oc-cockpit log --format=%h -1
e31ce7b
```

说明:`6cea38a` 是 core 侧本轮追加的最小修复:
`brain-mcp` / `brain-mcp-orchestrator` 容器挂入 `./dumper:/one-creator/dumper:ro`。
原因见下文 ModuleNotFoundError。

## 结果

B 组已执行到端点探活。结论:

- `/cockpit/health` 已绿:`200 ok`。
- `/bundle/cc` 已绿:`200`。
- `/admission` 路由已从 `404` → `503 ModuleNotFoundError` → 修复后 `200`。
- 但 `/admission` 当前返回 `{"keys":[]}`,keys 数量为 0。按 007 的判据,这仍是失败态:北京机网关首次启动后会 fail-closed,正确 token 也会 401,因为源头没有任何准入 key。

所以本轮状态写 `needs-dev`。代码层面的新缺口已在 core 本地修复,剩余问题是准入清单为空。

## 命令原文与退出码

```bash
$ docker compose up -d brain-mcp brain-mcp-orchestrator
Container oc-cli-proxy-api Running
Container oc-brain-mcp Running
Container oc-brain-mcp-orchestrator Running
exit=0

$ docker compose restart brain-mcp-orchestrator
Container oc-brain-mcp-orchestrator Restarting
Container oc-brain-mcp-orchestrator Started
exit=0
```

```bash
$ python3 team/materialize/serve/build_bundle.py
✓ bundle cc: /home/claude-user/workspace/one-creator/team/.gen/bundles/cc.tar.gz  version=f8c568a0a50a  files=132
✓ bundle codex: /home/claude-user/workspace/one-creator/team/.gen/bundles/codex.tar.gz  version=e775dd77a8a8  files=132
exit=0
```

```bash
$ ls -la team/.gen/bundles/
total 536
drwxr-xr-x 2 claude-user claude-user   4096 Jul  3 18:06 .
drwxr-xr-x 7 claude-user claude-user   4096 Jul 26 19:46 ..
-rw-r--r-- 1 claude-user claude-user    112 Jul 27 01:15 cc.manifest.json
-rw-r--r-- 1 claude-user claude-user 263514 Jul 27 01:15 cc.tar.gz
-rw-r--r-- 1 claude-user claude-user    118 Jul 27 01:15 codex.manifest.json
-rw-r--r-- 1 claude-user claude-user 263519 Jul 27 01:15 codex.tar.gz
exit=0
```

第一次探活:

```bash
$ curl -s -o - -w '\nhttp_code=%{http_code}\n' http://100.80.85.62:8932/cockpit/health
ok
http_code=200
exit=0

$ curl -s -o - -w '\nhttp_code=%{http_code}\n' http://100.80.85.62:8932/admission
{"error":"admission unavailable: ModuleNotFoundError"}
http_code=503
exit=0

$ curl -s -o /dev/null -w '%{http_code}\n' http://100.80.85.62:8932/bundle/cc
200
exit=0
```

定位容器内缺口:

```bash
$ docker compose exec -T brain-mcp-orchestrator sh -lc 'ls -ld /one-creator/brain-mcp /one-creator/dumper 2>&1; /opt/hermes/.venv/bin/python -c "import os,sys; print(os.path.isdir(\"/one-creator/dumper\")); sys.path.insert(0,\"/one-creator/dumper\"); import admission"'
ls: cannot access '/one-creator/dumper': No such file or directory
drwxrwxr-x 10 1003 1003 4096 Jul 26 14:04 /one-creator/brain-mcp
False
ModuleNotFoundError: No module named 'admission'
exit=1
```

修复后应用 compose 差异:

```bash
$ docker compose up -d brain-mcp brain-mcp-orchestrator
Container oc-brain-mcp-orchestrator Recreated
Container oc-brain-mcp Recreated
Container oc-brain-mcp-orchestrator Started
Container oc-brain-mcp Started
exit=0
```

容器内复查:

```bash
$ docker compose exec -T brain-mcp-orchestrator sh -lc 'ls -ld /one-creator/dumper /one-creator/dumper/admission.py && /opt/hermes/.venv/bin/python -c "import sys; sys.path.insert(0,\"/one-creator/dumper\"); import admission; print(admission.export_public().keys())"'
drwxrwxr-x 5 1003 1003 4096 Jul 26 17:11 /one-creator/dumper
-rw-rw-r-- 1 1003 1003 6349 Jul 26 14:04 /one-creator/dumper/admission.py
dict_keys(['keys'])
exit=0
```

最终探活:

```bash
$ curl -s -o - -w '\nhttp_code=%{http_code}\n' http://100.80.85.62:8932/cockpit/health
ok
http_code=200
exit=0

$ curl -s -o - -w '\nhttp_code=%{http_code}\n' http://100.80.85.62:8932/admission
{"keys":[]}
http_code=200
exit=0

$ curl -s -o /dev/null -w '%{http_code}\n' http://100.80.85.62:8932/bundle/cc
200
exit=0
```

准入状态只读检查:

```bash
$ python3 -c '<只输出 state 是否存在、label/hash8/revoked/count>'
state_present False
count 0
exit=0
```

## 最小可诊断日志片段

```text
oc-brain-mcp-orchestrator | INFO: 100.80.85.62:<port> - "GET /cockpit/health HTTP/1.1" 200 OK
oc-brain-mcp-orchestrator | INFO: 100.80.85.62:<port> - "GET /admission HTTP/1.1" 503 Service Unavailable
oc-brain-mcp-orchestrator | INFO: 100.80.85.62:<port> - "GET /bundle/cc HTTP/1.1" 200 OK
```

503 的直接原因已通过容器内 import 复现:
`/one-creator/dumper` 未挂载,导致 `admission_routes.py` 不能 `import admission`。

修复后日志层面已不再出现 503,但返回 `{"keys":[]}`。

## 环境事实

- core `one-creator`:本地 `HEAD=6cea38a`,比 `origin/master` ahead 1。
- `6cea38a` 只改 `docker-compose.yml` 两行,新增 `./dumper:/one-creator/dumper:ro` 到 `brain-mcp` 与 `brain-mcp-orchestrator`。
- `docker compose config --services` 通过。
- `git diff --check` 通过。
- `oc-brain-mcp` 与 `oc-brain-mcp-orchestrator` 已因 compose volume 差异重建,当前均 Up。
- `oc-brain-mcp-orchestrator` 当前绑定 `100.80.85.62:8932->8932/tcp`。
- `/admission` 状态文件 `dumper/.state/admission_keys.json` 不存在,因此 public keys 数量为 0。
- 北京机未继续执行 A 组:没有写 `.env`,没有启动 `oc-cockpit`,没有改 nginx/certbot。

## 阻塞 / 疑问(给 dev 的)

- 请确认 `6cea38a` 的修复方向是否接受:把 `./dumper` 只读挂入两个 brain-mcp 容器。
- 准入清单为空。进入北京机 A 组前,需要创始人生成至少一把 admission token:
  `python3 dumper/admission.py generate <label>`。
  明文 token 不进 handoff;只需后续确认 `/admission` 的 `keys` 数量从 0 变成大于 0。
- 如果 dev 认为首部署允许 `keys=[]`,请明确写下一条;否则按 007 判据,我不会启动北京机网关,避免“正确 token 也全 401”的假故障。

## 结论上浮(关单时填)

- 候选上浮到 runbook/compose 注释:`/admission` 路由复用 `dumper/admission.py`;容器运行形态必须挂入 `./dumper` 只读目录,否则宿主自检通过但 HTTP 路由 503。
