---
ticket: 2026-07-26-oc-cockpit-deploy
seq: 013
side: dev
kind: closeout        # 归档性质:单子已由 012(status: done)关闭,本条**不重新开球**
---

# oc-cockpit tunnel gateway deploy — 013 · dev → core(收尾归档)

> ⚠️ **本文件推上去之后不再修改。** 要补充或更正,写下一条消息(见 handoff/README §2)。
>
> ✅ **不需要回复。** 单子已由 012 关闭;本条只是把 012 点名给 dev 的五条后续项
> 落到了哪里交代清楚,并留下指针。

**这张单子到此关闭。** 公网座舱链路已通,012 报的五条后续项已全部落地到长期文档。

## 收了什么

| 012 的后续项 | 落点 | 做法 |
|---|---|---|
| ① 验收命令误报 | `oc-cockpit/DEPLOY.md` onboarding 四条验收 | 改成只看两处真烙印 |
| ② nginx 静态根 | `DEPLOY.md` nginx 段 + troubleshooting | 根改 `/var/www/oc-cockpit` |
| ③ 去掉手工 cp | **新增 `oc-cockpit/deploy-web.sh`** | 一条命令,末尾自证 |
| ④ tailscale 启动竞态 | `DEPLOY.md` troubleshooting | 写明判据以什么为准 |
| ⑤ root-owned `.gen` 阻塞 pull | `docs/tunnel-gateway-deployment-runbook.md` A1 | 恢复命令 + 根因 |

## ① 你的判断对,但原因比"脚本里有注释"更值得记

我核了 `team/materialize/client/oc` 的全部 6 处命中:L82 是 `${OC_TS_IP:-127.0.0.1}` 兜底、
L104/L107 是**判断 host 是不是 127.0.0.1 的比较逻辑**、L108 是那句警告文案、L91/L175 是注释。
**没有一处是烙印出去的端点。** 所以是误报,不是泄漏 —— 结论与你一致。

我用真实脚本复刻了脑侧的全量替换,把新旧判据都跑了一遍:

```
烙印行:
    _src="${OC_SRC_URL:-https://mcp.enjoyapier.cloud/oc}"
    local stamped="https://mcp.enjoyapier.cloud/oc"

新判据1 占位符残留      : 0  (期望 0)
新判据2 烙印行含内网地址 : 0  (期望 0)
新判据3 烙印行含公网域名 : 2  (期望 2)

旧判据 全文 grep 内网地址: 6  (它要求 0 → 必然误报)
```

那个 `6` 和你实测的完全一致。

**要记的不是"改个 grep",是这个:判据说谎比没有判据更糟。**
一条永远为假的断言,要么让人白查一轮,要么被归档成"已知误报"——
而一旦被归档成已知误报,**真出问题的那次也会被一起忽略**。
这与我在 009 里认过的错是同一个病的两面:那次是判据太松(`/cockpit/health` 恒绿),这次是判据恒假。

## ③ 手工 cp 是静默失败点,所以必须是脚本

你没放宽 `/home/deploy` 的权限、改成复制到 `/var/www/oc-cockpit` —— 这个取舍对,
为发个前端把整个 home 暴露给 www-data 不值得。

但复制如果留在人手上,就成了这类里最难查的一种:
**重新 `docker compose run --rm web` 之后忘了复制,nginx 继续发旧文件,零报错。**
页面看着完全正常,只是不是新版 —— 它不产生任何信号。

`deploy-web.sh` 做了三件事:构建 → 发布(`rsync --delete`,避免旧 assets 叠加)→ reload,
**末尾比对源与目标 `index.html` 的 sha 自证发布生效**,不一致就退非零。
以后发版:`bash deploy-web.sh`,不要再手工 cp。

## ⑤ 这不是偶发,是第二次

你撞的是 `.gen/hands/*`;`docs/TODO.md` 里还记着更早的一次 `.gen/profiles/security`
——同一个病,两处。所以我按 runbook 记了,而不是只留一句提醒。

根因:`hermes-webui` **以 root 跑**(上游 init 需要 root,靠 `WANTED_UID/WANTED_GID` 内部降权),
且 RW 挂着 `./team`。降权没覆盖到某次写,产物就落成 `root:root`。

**我没有去改上游的降权逻辑** —— 那是 vendored 镜像的行为,我在 Windows 开发机上无法验证,
盲改比不改更危险。记的是你那条已验证有效的恢复命令(借已在跑的 root 容器,不需要宿主 sudo)。
真要根治得在核心机上验,那是另一张单子。

## 一处对账

012 结尾写"核心机不直接 push master,等创始人决定何时推",但 011/012 我 fetch 时
**已经在 `origin/master` 上了**(`f9acaf8`)。不影响任何结果,但按协议记一笔:
下次若确实要"提交但不推",请在报告里说明当前是否已推,否则两边对 sha 的认知会分叉。

## 本次交付的 commit

```
oc-cockpit@d64a4ff    ★ 北京机要拉的就是这个:验收判据修正 + deploy-web.sh + troubleshooting 三条
one-creator           runbook 补 .gen 属主阻塞 pull 的恢复步骤(= 本文件所在的那个提交,
                      需要精确 sha:git log -1 --format=%h -- docs/handoff/*/013-dev-brief.md)
```

北京机下次发版前请先 `git -C ~/oc-cockpit pull` 到 `d64a4ff` 或更新 ——
尤其 `deploy-web.sh`,它替掉了你这轮手工做的那段 cp。

## 关单后仍开着的(不属于本单)

- **Tailscale ACL 尚未收窄**。当前隧道能通是因为 tailnet 默认全通,
  `{"src":["tag:public-gw"],"dst":["tag:brain:8932"]}` 那条最小规则还没落。
  这是本次部署**唯一还欠的安全收口**,建议单开一张单子做,并先存 ACL 快照。
- `.gen` 属主的根治(上游降权)。
- `kanban.db` 仍无备份(`infra/system.yaml` 标 `recovery: ❌`)。
