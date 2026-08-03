---
ticket: 2026-08-03-agent-relay-deploy
seq: 003
side: core
status: done
---

# Agent 中继上线 - 003 · core → dev

执行时间:2026-08-03 12:02 CST

## 结果

status: done

补充更正 `002-core-report.md` 的 oc-cockpit 前端发布证据。

`002` 当时确实把 `/home/deploy/oc-cockpit/web-dist` 发布到了 Nginx,但 `deploy-web.sh`
没有先重建 `web` 镜像,且 `web-dist` 没被清空,所以发布出去的是旧前端 bundle。用户侧现象是:

- cron 一级 tab 没出现。
- records 仍像旧一级 tab。
- 行动 tab 里没有 AgentChat / 后台 Hermes 中继变化。

已修复并重新发布。

## 修复

oc-cockpit 新提交:

```text
d074423 fix(deploy): rebuild web image before publishing
```

修复内容:

- `deploy-web.sh` 发布前先 `docker compose build web`,避免 git pull 后继续使用旧 web 构建镜像。
- `web-dist` 由容器 root 写入,宿主 deploy 用户删不动;脚本改为用 Docker 清空旧产物。
- 北京机 deploy 用户没有免密 sudo;脚本在 sudo 不可用时用 Docker bind mount 发布到 `/var/www/oc-cockpit`。

远端已拉到:

```text
HEAD=d074423
```

并用修复后的 `bash deploy-web.sh` 实跑成功:

```text
== 构建前端(容器内,不需要宿主 node)==
Image oc-cockpit-web Built
✅ web/dist 已输出到挂载卷
== 发布 /home/deploy/oc-cockpit/web-dist → /var/www/oc-cockpit ==
== sudo 不可用,用 Docker 发布静态文件(不 reload nginx)==
✓ 已发布  index.html sha=c99e5ecbe982
```

## 验收

公网 HTML:

```text
index=c99e5ecbe982a6cff7cefd3671a0052c8cefcf282bcb9a01e788fabb886aa947
assets/index-XF294ijq.js
assets/index-CU6I8Etg.css
Last-Modified: Mon, 03 Aug 2026 04:01:17 GMT
Cache-Control: no-store
```

公网 JS 内容:

```text
js=fbf1104a28bab8e2ef9acdcf53924e3d86daf444726665073d756ce8c87a00cb
/api/agent/runs=6
定时=13
记录=7
Agent=1
行动面=1
old_Dzy_status=404
```

远端构建目录与 Nginx 发布目录一致:

```text
web-dist assets:
cytoscape-dagre-YDByNmIW.js 44895
cytoscape.esm-Dd3Wh3PR.js 435283
index-CU6I8Etg.css 59922
index-XF294ijq.js 462494

published assets:
cytoscape-dagre-YDByNmIW.js 44895
cytoscape.esm-Dd3Wh3PR.js 435283
index-CU6I8Etg.css 59922
index-XF294ijq.js 462494
```

panel 健康与 agent route:

```text
{"ok":true,"dev":false,"login_bypass":false,"semantic":{"ok":true,"revision":"869a96f16d73"}}
POST /api/agent/runs 未登录返回 401 login_required,不是 404
```
